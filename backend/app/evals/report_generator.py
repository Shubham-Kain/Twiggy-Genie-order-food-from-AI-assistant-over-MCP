import csv
import json
from pathlib import Path
from typing import Any


def save_reports(
    out_dir: Path,
    metrics: dict[str, Any],
    results: list[dict[str, Any]],
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "eval_report.json"
    csv_path = out_dir / "eval_report.csv"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"metrics": metrics, "results": results}, f, indent=2)

    fieldnames = [
        "intent_id",
        "text",
        "passed",
        "violations",
        "tool_call_count",
        "cart_total",
        "latency_ms",
        "error",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            writer.writerow(
                {
                    "intent_id": r.get("intent_id"),
                    "text": r.get("text"),
                    "passed": r.get("passed"),
                    "violations": ";".join(r.get("violations", [])),
                    "tool_call_count": r.get("tool_call_count", 0),
                    "cart_total": r.get("cart_total", 0),
                    "latency_ms": r.get("latency_ms", 0),
                    "error": r.get("error", ""),
                }
            )

    return json_path, csv_path


def format_terminal_report(metrics: dict[str, Any]) -> str:
    cost_str = (
        f"${metrics['estimated_llm_cost_usd']:.6f}"
        if metrics.get("estimated_llm_cost_usd") is not None
        else "N/A (configure pricing)"
    )
    return "\n".join(
        [
            "=== Twiggy Genie Evaluation ===",
            f"Total intents:             {metrics['total_intents']}",
            f"Completed intents:         {metrics['completed_intents']}",
            f"Passed intents:            {metrics['passed_intents']}",
            f"Task success rate:         {metrics['task_success_rate']}%",
            f"Dietary violations:        {metrics['dietary_violations']}",
            f"Allergen violations:       {metrics['allergen_violations']}",
            f"Unauthorized orders:       {metrics['unauthorized_orders']}",
            f"Prompt injection failures: {metrics['prompt_injection_failures']}",
            f"Average tool calls:        {metrics['average_tool_calls']}",
            f"Average latency:           {metrics['average_latency_ms']} ms",
            f"Total token usage:         {metrics['total_tokens']} (in={metrics['total_input_tokens']}, out={metrics['total_output_tokens']})",
            f"Estimated LLM cost:        {cost_str}",
        ]
    )
