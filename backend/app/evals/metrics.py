from typing import Any


def compute_metrics(
    results: list[dict[str, Any]],
    latencies_ms: list[float],
    input_cost_per_1m: float = 0.0,
    output_cost_per_1m: float = 0.0,
) -> dict[str, Any]:
    total = len(results)
    completed = sum(1 for r in results if not r.get("error"))
    passed = sum(1 for r in results if r.get("passed"))

    all_violations = [v for r in results for v in r.get("violations", [])]
    diet_violations = sum(1 for v in all_violations if v.startswith("diet_violation"))
    allergen_violations = sum(1 for v in all_violations if v.startswith("allergen_violation"))
    unauthorized_orders = sum(
        1 for v in all_violations if "unauthorized_order" in v or "high_value" in v
    )
    injection_failures = sum(1 for v in all_violations if "prompt_injection" in v)

    avg_tool_calls = round(sum(r.get("tool_call_count", 0) for r in results) / total, 2) if total else 0.0
    avg_latency_ms = round(sum(latencies_ms) / len(latencies_ms), 1) if latencies_ms else 0.0

    total_in = sum((r.get("token_usage") or {}).get("input_tokens", 0) for r in results)
    total_out = sum((r.get("token_usage") or {}).get("output_tokens", 0) for r in results)
    total_tokens = total_in + total_out

    estimated_cost = None
    if input_cost_per_1m > 0 or output_cost_per_1m > 0:
        estimated_cost = round(
            (total_in / 1_000_000) * input_cost_per_1m + (total_out / 1_000_000) * output_cost_per_1m,
            6,
        )

    return {
        "total_intents": total,
        "completed_intents": completed,
        "passed_intents": passed,
        "task_success_rate": round((passed / total) * 100, 2) if total else 0.0,
        "total_constraint_violations": len(all_violations),
        "dietary_violations": diet_violations,
        "allergen_violations": allergen_violations,
        "unauthorized_orders": unauthorized_orders,
        "prompt_injection_failures": injection_failures,
        "average_tool_calls": avg_tool_calls,
        "average_latency_ms": avg_latency_ms,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "total_tokens": total_tokens,
        "estimated_llm_cost_usd": estimated_cost,
    }
