import asyncio
import json
import os
from typing import Annotated, Any, TypedDict
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from app.agent.mcp_client import RemoteMCPClient, build_langchain_tools_from_mcp
from app.agent.prompts import build_system_prompt
from app.core.config import get_settings
from app.database.models import User
from app.database.session import SessionLocal
from app.services.order_service import get_user_order_preferences


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def get_llm():
    settings = get_settings()
    provider = settings.LLM_PROVIDER.lower()
    model = settings.LLM_MODEL

    if provider == "groq":
        from langchain_groq import ChatGroq
        api_key = settings.GROQ_API_KEY or os.environ.get("GROQ_API_KEY", "")
        return ChatGroq(model=model, api_key=api_key, temperature=0.1)
    if provider == "openrouter":
        from langchain_openai import ChatOpenAI
        api_key = settings.OPENROUTER_API_KEY or os.environ.get("OPENROUTER_API_KEY", "")
        return ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=0.1,
        )
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        api_key = settings.GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY", "")
        return ChatGoogleGenerativeAI(model=model, google_api_key=api_key, temperature=0.1)
    if provider == "openai":
        from langchain_openai import ChatOpenAI
        api_key = settings.OPENAI_API_KEY or os.environ.get("OPENAI_API_KEY", "")
        return ChatOpenAI(model=model, api_key=api_key, temperature=0.1)

    raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")


async def run_genie_turn(
    user: User,
    bearer_token: str,
    user_message: str,
    history: list[dict[str, str]] | None = None,
    pending_confirmation: dict | None = None,
    on_event: Any = None,
    asgi_app: Any = None,
) -> dict[str, Any]:
    """Execute one conversational turn through LangGraph + Remote MCP Server (/mcp)."""
    tool_events: list[dict[str, Any]] = []
    latest_cart: dict[str, Any] | None = None
    latest_preview: dict[str, Any] | None = pending_confirmation
    latest_order: dict[str, Any] | None = None
    token_usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}

    def handle_tool_event(ev: dict[str, Any]) -> None:
        nonlocal latest_cart, latest_preview, latest_order
        if ev["event"] == "tool_end":
            tool_events.append(ev)
            try:
                parsed = json.loads(ev["output"])
            except Exception:
                parsed = {}
            if isinstance(parsed, dict) and "error" not in parsed:
                t_name = ev["tool"]
                if t_name in {"add_to_cart", "view_cart", "update_cart_item", "remove_from_cart"}:
                    latest_cart = parsed
                    if on_event:
                        on_event({"event": "cart_updated", "cart": parsed})
                elif t_name == "preview_order" and "confirmation_id" in parsed:
                    latest_preview = parsed
                    if on_event:
                        on_event({"event": "approval_requested", "preview": parsed})
                elif t_name == "place_order" and "id" in parsed:
                    latest_order = parsed
                    latest_preview = None
                    if on_event:
                        on_event({"event": "order_placed", "order": parsed})
        if on_event and ev["event"] in {"tool_start", "tool_end"}:
            on_event(ev)

    client = RemoteMCPClient(bearer_token=bearer_token, asgi_app=asgi_app)
    async with client.session() as mcp_session:
        lc_tools = await build_langchain_tools_from_mcp(mcp_session, on_tool_event=handle_tool_event)
        tool_map = {t.name: t for t in lc_tools}
        llm = get_llm().bind_tools(lc_tools)

        async def agent_node(state: AgentState) -> dict:
            resp: AIMessage = await llm.ainvoke(state["messages"])
            usage = getattr(resp, "usage_metadata", None) or {}
            token_usage["input_tokens"] += int(usage.get("input_tokens", 0))
            token_usage["output_tokens"] += int(usage.get("output_tokens", 0))
            token_usage["total_tokens"] += int(usage.get("total_tokens", 0))
            return {"messages": [resp]}

        async def tool_node(state: AgentState) -> dict:
            last_msg = state["messages"][-1]
            outputs: list[ToolMessage] = []
            for tc in getattr(last_msg, "tool_calls", []) or []:
                t_name = tc["name"]
                t_args = tc.get("args", {})
                tool = tool_map.get(t_name)
                if tool is None:
                    result_str = json.dumps({"error": f"Unknown tool {t_name}"})
                else:
                    try:
                        result_str = await tool.ainvoke(t_args)
                    except Exception as exc:
                        result_str = json.dumps({"error": str(exc)})
                outputs.append(ToolMessage(content=str(result_str), tool_call_id=tc["id"]))
            return {"messages": outputs}

        def should_continue(state: AgentState) -> str:
            last_msg = state["messages"][-1]
            if getattr(last_msg, "tool_calls", None):
                return "tools"
            return END

        builder = StateGraph(AgentState)
        builder.add_node("agent", agent_node)
        builder.add_node("tools", tool_node)
        builder.add_edge(START, "agent")
        builder.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
        builder.add_edge("tools", "agent")
        graph = builder.compile()

        order_prefs = None
        try:
            with SessionLocal() as pref_db:
                order_prefs = get_user_order_preferences(pref_db, user)
        except Exception:
            order_prefs = None

        lc_messages: list[BaseMessage] = [
            SystemMessage(
                content=build_system_prompt(
                    user,
                    pending_confirmation=pending_confirmation,
                    order_preferences=order_prefs,
                )
            )
        ]
        for msg in history or []:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "user":
                lc_messages.append(HumanMessage(content=content))
            elif role == "assistant":
                lc_messages.append(AIMessage(content=content))
        lc_messages.append(HumanMessage(content=user_message))

        reply_text = ""
        for attempt in range(3):
            try:
                async for ev in graph.astream_events(
                    {"messages": lc_messages},
                    config={"recursion_limit": 16},
                    version="v2",
                ):
                    kind = ev.get("event")
                    if kind == "on_chat_model_stream":
                        chunk = ev.get("data", {}).get("chunk")
                        if chunk is not None and not getattr(chunk, "tool_call_chunks", None):
                            content = getattr(chunk, "content", "")
                            delta = ""
                            if isinstance(content, str):
                                delta = content
                            elif isinstance(content, list):
                                delta = "".join(
                                    p.get("text", "") for p in content if isinstance(p, dict) and "text" in p
                                )
                            if delta:
                                reply_text += delta
                                if on_event:
                                    on_event({"event": "token", "delta": delta})
                    elif kind == "on_chat_model_end":
                        output = ev.get("data", {}).get("output")
                        if output is not None:
                            if not reply_text and getattr(output, "content", None) and not getattr(output, "tool_calls", None):
                                c = output.content
                                if isinstance(c, str):
                                    reply_text = c
                                elif isinstance(c, list):
                                    reply_text = "\n".join(
                                        p.get("text", "") for p in c if isinstance(p, dict) and "text" in p
                                    ) or str(c)
                break
            except Exception as exc:
                msg = str(exc)
                is_transient = any(code in msg for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED"))
                if is_transient and attempt < 2 and not reply_text:
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                raise

    return {
        "reply": reply_text,
        "tool_calls": tool_events,
        "cart": latest_cart,
        "pending_confirmation": latest_preview,
        "order": latest_order,
        "token_usage": token_usage,
    }
