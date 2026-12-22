import json
from unittest.mock import patch
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.security import create_access_token
from app.database.connection import Base
from app.database.models import User
from app.database.session import get_db
from app.main import create_app
from app.seed.import_dataset import import_dataset


class MultiTurnMockLLM:
    """Simulates a 3-turn conversation: add -> make it two -> yes (confirm)."""

    def __init__(self):
        self.turn = 0

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        last_user = ""
        for m in reversed(messages):
            if m.type == "human":
                last_user = m.content.lower()
                break

        has_tool_result = messages[-1].type == "tool"
        if not has_tool_result:
            self.turn += 1
            if "yes" in last_user:
                # Extract confirmation_id from system prompt
                sys_msg = messages[0].content
                conf_id = ""
                for part in sys_msg.split():
                    if part.startswith("confirmation_id="):
                        conf_id = part.split("=", 1)[1].rstrip(",")
                        break
                return AIMessage(
                    content="",
                    tool_calls=[{"id": f"c_{self.turn}", "name": "place_order", "args": {"confirmation_id": conf_id}}],
                )
            if "two" in last_user:
                return AIMessage(
                    content="",
                    tool_calls=[{"id": f"c_{self.turn}", "name": "update_cart_item", "args": {"item_id": "D0001", "quantity": 2}}],
                )
            return AIMessage(
                content="",
                tool_calls=[{"id": f"c_{self.turn}", "name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}],
            )

        # Second step inside turn: preview after add/update, or reply after place_order
        last_tool = messages[-1]
        if "ORD-" in str(last_tool.content):
            return AIMessage(content="Your order has been placed!")
        if "confirmation_id" in str(last_tool.content):
            return AIMessage(content="Cart updated and preview ready. Reply 'yes' to confirm.")
        return AIMessage(
            content="",
            tool_calls=[{"id": f"p_{self.turn}", "name": "preview_order", "args": {}}],
        )


def test_multiturn_streaming_live_cart_and_all_8_mcp_tools(tmp_path):
    db_file = tmp_path / "multiturn.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as db:
        import_dataset(db)

    def override_get_db():
        with TestingSession() as db:
            yield db

    import app.api.chat as chat_api
    import app.mcp.auth as mcp_auth
    import app.mcp.server as mcp_server
    orig_a, orig_s, orig_c = mcp_auth.SessionLocal, mcp_server.SessionLocal, chat_api.SessionLocal
    mcp_auth.SessionLocal = TestingSession
    mcp_server.SessionLocal = TestingSession
    chat_api.SessionLocal = TestingSession

    app = create_app(init_db=False)
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 1000},
            ).json()["token"]
            headers = {"Authorization": f"Bearer {tok}"}

            llm = MultiTurnMockLLM()
            with patch("app.agent.graph.get_llm", return_value=llm):
                # Turn 1: SSE stream add D0001 + preview
                r1 = client.post("/api/chat/stream", json={"message": "order Mysore Masala Dosa"}, headers=headers)
                assert r1.status_code == 200
                body1 = r1.text
                assert '"event": "tool_start"' in body1
                assert '"event": "tool_end"' in body1
                assert '"event": "cart_updated"' in body1
                assert '"event": "approval_requested"' in body1
                # Extract thread_id
                tid = None
                for line in body1.splitlines():
                    if line.startswith("data: ") and '"thread"' in line:
                        tid = json.loads(line[6:])["thread_id"]
                        break
                assert tid is not None

                # Turn 2: "make it two" -> live cart updates to qty=2
                r2 = client.post("/api/chat/message", json={"thread_id": tid, "message": "make it two"}, headers=headers)
                assert r2.status_code == 200
                assert r2.json()["cart"]["items"][0]["quantity"] == 2
                assert r2.json()["pending_confirmation"]["total"] == 686

                # Turn 3: "yes" -> places order
                r3 = client.post("/api/chat/message", json={"thread_id": tid, "message": "yes"}, headers=headers)
                assert r3.status_code == 200
                assert r3.json()["order"] is not None
                order_id = r3.json()["order"]["id"]
                assert order_id.startswith("ORD-")

            # Verify MCP track_order & cancel_order over /mcp JSON-RPC
            mcp_headers = {
                "Authorization": f"Bearer {tok}",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            }
            track_resp = client.post(
                "/mcp",
                headers=mcp_headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {"name": "track_order", "arguments": {"order_id": order_id}},
                },
            )
            assert track_resp.status_code == 200
            assert order_id in track_resp.text

            cancel_resp = client.post(
                "/mcp",
                headers=mcp_headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {"name": "cancel_order", "arguments": {"order_id": order_id}},
                },
            )
            assert cancel_resp.status_code == 200
            assert "CANCELLED" in cancel_resp.text

            # Verify DELETE /api/chat/conversations/{tid}
            del_conv = client.delete(f"/api/chat/conversations/{tid}", headers=headers)
            assert del_conv.status_code == 200
            assert del_conv.json()["deleted"] is True
            assert client.get(f"/api/chat/conversations/{tid}", headers=headers).status_code == 404
    finally:
        mcp_auth.SessionLocal = orig_a
        mcp_server.SessionLocal = orig_s
        chat_api.SessionLocal = orig_c
        engine.dispose()
