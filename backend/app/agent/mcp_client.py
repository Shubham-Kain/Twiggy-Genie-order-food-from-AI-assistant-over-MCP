from contextlib import asynccontextmanager
import time
from typing import Any, Callable
import httpx2
from langchain_core.tools import StructuredTool
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field, create_model

from app.core.config import get_settings


class RemoteMCPClient:
    """Connects to Twiggy's remote Streamable HTTP MCP server (/mcp) with per-user Bearer auth."""

    def __init__(self, bearer_token: str, mcp_url: str | None = None, asgi_app: Any = None):
        self.bearer_token = bearer_token
        self.mcp_url = mcp_url or get_settings().MCP_SERVER_URL
        self.asgi_app = asgi_app

    @asynccontextmanager
    async def session(self):
        headers = {"Authorization": f"Bearer {self.bearer_token}"}
        client_kwargs: dict[str, Any] = {"headers": headers, "timeout": 30.0}
        if self.asgi_app is not None:
            client_kwargs["transport"] = httpx2.ASGITransport(app=self.asgi_app)
            url = "http://testserver/mcp/"
        else:
            url = self.mcp_url.rstrip("/") + "/"

        async with httpx2.AsyncClient(**client_kwargs) as http_client:
            async with streamable_http_client(url, http_client=http_client) as (
                read_stream,
                write_stream,
            ):
                async with ClientSession(read_stream, write_stream) as mcp_session:
                    await mcp_session.initialize()
                    yield mcp_session


def _json_schema_to_pydantic(tool_name: str, schema: dict[str, Any]) -> type[BaseModel]:
    props = schema.get("properties", {})
    required = set(schema.get("required", []))
    fields: dict[str, Any] = {}

    type_map = {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "array": list,
        "object": dict,
    }

    for field_name, prop in props.items():
        py_type: Any = str
        if "type" in prop:
            py_type = type_map.get(prop["type"], Any)
        elif "anyOf" in prop:
            non_null = [t.get("type") for t in prop["anyOf"] if t.get("type") != "null"]
            if non_null:
                py_type = type_map.get(non_null[0], Any)

        desc = prop.get("description", "")
        if field_name in required:
            fields[field_name] = (py_type, Field(..., description=desc))
        else:
            default_val = prop.get("default", None)
            fields[field_name] = (py_type | None, Field(default=default_val, description=desc))

    return create_model(f"{tool_name}_Args", **fields)


async def build_langchain_tools_from_mcp(
    mcp_session: ClientSession,
    on_tool_event: Callable[[dict[str, Any]], None] | None = None,
) -> list[StructuredTool]:
    """Discover tools from the remote MCP server and wrap them as LangChain StructuredTools."""
    tools_result = await mcp_session.list_tools()
    lc_tools: list[StructuredTool] = []

    for mcp_tool in tools_result.tools:
        schema = getattr(mcp_tool, "input_schema", None) or getattr(mcp_tool, "inputSchema", None) or {}
        args_model = _json_schema_to_pydantic(mcp_tool.name, schema)

        def _make_coro(t_name: str):
            async def _invoke(**kwargs: Any) -> str:
                clean_args = {k: v for k, v in kwargs.items() if v is not None}
                start = time.perf_counter()
                if on_tool_event:
                    on_tool_event({"event": "tool_start", "tool": t_name, "args": clean_args})
                res = await mcp_session.call_tool(t_name, arguments=clean_args)
                elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
                text_parts = [c.text for c in res.content if hasattr(c, "text")]
                output_text = "\n".join(text_parts) if text_parts else "{}"
                if on_tool_event:
                    on_tool_event(
                        {
                            "event": "tool_end",
                            "tool": t_name,
                            "args": clean_args,
                            "output": output_text,
                            "duration_ms": elapsed_ms,
                            "is_error": bool(getattr(res, "isError", False)),
                        }
                    )
                return output_text

            return _invoke

        lc_tools.append(
            StructuredTool.from_function(
                coroutine=_make_coro(mcp_tool.name),
                name=mcp_tool.name,
                description=mcp_tool.description or f"MCP tool {mcp_tool.name}",
                args_schema=args_model,
            )
        )

    return lc_tools
