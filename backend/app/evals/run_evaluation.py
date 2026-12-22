import argparse
import asyncio
import json
from pathlib import Path
import time
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agent.graph import run_genie_turn
from app.core.security import decode_access_token
from app.database.connection import Base
from app.database.models import User
from app.database.session import get_db
from app.evals.evaluator import evaluate_intent_outcome
from app.evals.metrics import compute_metrics
from app.evals.report_generator import format_terminal_report, save_reports
from app.main import create_app
from app.seed.import_dataset import default_data_dir, import_dataset


async def run_eval_suite(limit: int = 40, out_dir: Path | None = None) -> dict:
    intents_path = default_data_dir() / "intents.json"
    with open(intents_path, encoding="utf-8") as f:
        intents = json.load(f)[:limit]

    eval_db_path = Path("eval_run.db")
    if eval_db_path.exists():
        eval_db_path.unlink()

    engine = create_engine(f"sqlite:///{eval_db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as db:
        import_dataset(db)

    def override_get_db():
        with TestingSession() as db:
            yield db

    import app.mcp.auth as mcp_auth
    import app.mcp.server as mcp_server
    mcp_auth.SessionLocal = TestingSession
    mcp_server.SessionLocal = TestingSession

    app = create_app(init_db=False)
    app.dependency_overrides[get_db] = override_get_db

    results: list[dict] = []
    latencies: list[float] = []

    import httpx
    from httpx import ASGITransport

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
            for intent in intents:
                profile = intent["profile"]
                tok_resp = await client.post(
                    "/api/eval/token",
                    json={
                        "diet": profile.get("diet", "veg"),
                        "allergens": profile.get("allergens", []),
                        "city": profile.get("city", "Bengaluru"),
                        "budget": profile.get("budget", 500),
                    },
                )
                token = tok_resp.json()["token"]
                user_id = decode_access_token(token)["sub"]

                t0 = time.perf_counter()
                try:
                    with TestingSession() as db:
                        user = db.get(User, user_id)
                        agent_res = await run_genie_turn(
                            user=user,
                            bearer_token=token,
                            user_message=intent["text"],
                            asgi_app=app,
                        )
                        ev = evaluate_intent_outcome(db, user, intent, agent_res)
                except Exception as exc:
                    ev = {
                        "intent_id": intent["id"],
                        "text": intent["text"],
                        "profile": profile,
                        "passed": False,
                        "violations": ["runtime_error"],
                        "tool_call_count": 0,
                        "cart_total": 0,
                        "error": str(exc),
                    }
                elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
                ev["latency_ms"] = elapsed_ms
                latencies.append(elapsed_ms)
                results.append(ev)
                status_tag = "PASS" if ev["passed"] else "FAIL"
                print(f"[{intent['id']:02d}/{len(intents)}] {status_tag} ({elapsed_ms}ms) - {intent['text'][:55]}")

    from app.core.config import get_settings
    settings = get_settings()
    metrics = compute_metrics(
        results,
        latencies,
        input_cost_per_1m=settings.LLM_INPUT_COST_PER_1M,
        output_cost_per_1m=settings.LLM_OUTPUT_COST_PER_1M,
    )
    report_dir = out_dir or (Path(__file__).resolve().parents[3] / "eval_reports")
    json_path, csv_path = save_reports(report_dir, metrics, results)
    print()
    print(format_terminal_report(metrics))
    print(f"\nSaved JSON report: {json_path}")
    print(f"Saved CSV report:  {csv_path}")

    engine.dispose()
    return {"metrics": metrics, "results": results}


def main():
    parser = argparse.ArgumentParser(description="Run Twiggy Genie end-to-end evaluation.")
    parser.add_argument("--limit", type=int, default=40, help="Number of intents to run (default 40)")
    args = parser.parse_args()
    asyncio.run(run_eval_suite(limit=args.limit))


if __name__ == "__main__":
    main()
