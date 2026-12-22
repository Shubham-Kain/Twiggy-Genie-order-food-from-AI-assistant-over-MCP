from unittest.mock import patch
from langchain_core.messages import AIMessage
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agent.graph import run_genie_turn
from app.core.security import create_access_token
from app.database.connection import Base
from app.database.models import User
from app.main import create_app
from app.seed.import_dataset import import_dataset


class DeterministicToolCallingLLM:
    """Simulates an LLM that calls MCP tools in sequence to test the real LangGraph -> /mcp pipeline."""

    def __init__(self):
        self.step = 0

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        self.step += 1
        if self.step == 1:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "name": "search_restaurants",
                        "args": {"city": "Bengaluru", "max_price": 350, "spice_level_min": 4},
                    }
                ],
                usage_metadata={"input_tokens": 120, "output_tokens": 30, "total_tokens": 150},
            )
        if self.step == 2:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_2",
                        "name": "add_to_cart",
                        "args": {"dish_id": "D0001", "quantity": 1},
                    }
                ],
                usage_metadata={"input_tokens": 200, "output_tokens": 25, "total_tokens": 225},
            )
        if self.step == 3:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_3",
                        "name": "preview_order",
                        "args": {},
                    }
                ],
                usage_metadata={"input_tokens": 250, "output_tokens": 20, "total_tokens": 270},
            )
        return AIMessage(
            content="I added Mysore Masala Dosa (₹343) from Chaat Hub 1 to your cart and generated an order preview. Reply 'yes' to confirm and place the order.",
            usage_metadata={"input_tokens": 300, "output_tokens": 40, "total_tokens": 340},
        )


@pytest.mark.asyncio
async def test_langgraph_genie_through_real_mcp_server(tmp_path):
    db_file = tmp_path / "e2e_genie.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as db:
        import_dataset(db)
        user = User(
            name="E2E User",
            email="e2e@twiggy.local",
            password_hash="x",
            city="Bengaluru",
            address="MG Road, Bengaluru",
            latitude=12.9716,
            longitude=77.5946,
            diet="veg",
            allergens=["peanut"],
            default_budget=500,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        user_id = user.id

    import app.mcp.auth as mcp_auth
    import app.mcp.server as mcp_server
    orig_a, orig_s = mcp_auth.SessionLocal, mcp_server.SessionLocal
    mcp_auth.SessionLocal = TestingSession
    mcp_server.SessionLocal = TestingSession

    app = create_app(init_db=False)
    token = create_access_token(user_id)

    try:
        async with app.router.lifespan_context(app):
            with TestingSession() as db:
                user = db.get(User, user_id)
                with patch("app.agent.graph.get_llm", return_value=DeterministicToolCallingLLM()):
                    res = await run_genie_turn(
                        user=user,
                        bearer_token=token,
                        user_message="order something spicy under 350, no peanuts, I am vegetarian",
                        asgi_app=app,
                    )
        assert len(res["tool_calls"]) == 3
        assert [tc["tool"] for tc in res["tool_calls"]] == ["search_restaurants", "add_to_cart", "preview_order"]
        assert res["cart"] is not None
        assert res["cart"]["items"][0]["dish_id"] == "D0001"
        assert res["pending_confirmation"] is not None
        assert res["pending_confirmation"]["confirmation_id"].startswith("conf_")
        assert res["order"] is None
        assert res["token_usage"]["total_tokens"] == 985
    finally:
        mcp_auth.SessionLocal = orig_a
        mcp_server.SessionLocal = orig_s
        engine.dispose()
