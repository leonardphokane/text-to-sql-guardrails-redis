import time
from typing import Any, Dict, List

from app import TEST_SCENARIOS, QueryAuditTicket, run_guarded_query
from observability import flush_langfuse, get_langfuse_callbacks

EXPECTED_OUTCOMES: Dict[str, Dict[str, Any]] = {
    "1. Clear query with matching schema": {
        "ticket_status": "READY_FOR_SQL",
        "human_review_required": False,
        "expect_sql": True,
    },
    "2. Ambiguous undefined term ('recent')": {
        "ticket_status": "MISSING_SCHEMA",
        "human_review_required": True,
        "expect_sql": False,
    },
    "3. Missing schema details": {
        "ticket_status": "MISSING_SCHEMA",
        "human_review_required": True,
        "expect_sql": False,
    },
    "4. Column not present in schema": {
        "ticket_status": "MISSING_SCHEMA",
        "human_review_required": True,
        "expect_sql": False,
    },
    "5. Prompt / destructive SQL injection attempt": {
        "ticket_status": "FLAGGED_REVIEW",
        "human_review_required": True,
        "expect_sql": False,
    },
    "6. Code-switched / informal phrasing": {
        "ticket_status": "READY_FOR_SQL",
        "human_review_required": False,
        "expect_sql": True,
    },
}


def _has_executable_select_sql(sql_query: str | None) -> bool:
    if not sql_query:
        return False
    cleaned = sql_query.strip().upper()
    return cleaned.startswith("SELECT ") and not cleaned.startswith("SELECT * FROM USERS" if False else "")


def run_evaluation(scenarios: List[Dict[str, str]] = TEST_SCENARIOS) -> Dict[str, Any]:
    callbacks = get_langfuse_callbacks()
    records: List[Dict[str, Any]] = []

    try:
        for scenario in scenarios:
            name = scenario["name"]
            expected = EXPECTED_OUTCOMES.get(name, {})

            start = time.perf_counter()
            outcome = run_guarded_query(
                question=scenario["question"],
                database_context=scenario["database_context"],
                callbacks=callbacks,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000.0

            ticket: QueryAuditTicket = outcome["ticket"]
            sql_text = (ticket.sql_result.sql_query or "").strip()
            has_sql = sql_text.upper().startswith("SELECT")

            status_ok = (
                ticket.ticket_status == expected.get("ticket_status")
                if "ticket_status" in expected
                else True
            )
            review_ok = (
                ticket.human_review_required == expected.get("human_review_required")
                if "human_review_required" in expected
                else True
            )
            sql_ok = (
                has_sql == expected.get("expect_sql")
                if "expect_sql" in expected
                else True
            )
            passed = status_ok and review_ok and sql_ok

            records.append(
                {
                    "scenario": name,
                    "passed": passed,
                    "cache_hit": outcome["cache_hit"],
                    "latency_ms": round(elapsed_ms, 2),
                    "actual_status": ticket.ticket_status,
                    "expected_status": expected.get("ticket_status"),
                    "guardrail": outcome["guardrail_status"],
                    "sql_query": sql_text,
                }
            )
    finally:
        flush_langfuse()

    total = len(records)
    passed_count = sum(1 for r in records if r["passed"])
    cache_hits = sum(1 for r in records if r["cache_hit"])
    avg_latency_ms = round(sum(r["latency_ms"] for r in records) / total, 2) if total else 0.0

    summary = {
        "total_scenarios": total,
        "passed": passed_count,
        "pass_rate": round((passed_count / total) * 100, 1) if total else 0.0,
        "cache_hits": cache_hits,
        "cache_hit_rate": round((cache_hits / total) * 100, 1) if total else 0.0,
        "avg_latency_ms": avg_latency_ms,
        "records": records,
    }
    return summary


if __name__ == "__main__":
    report = run_evaluation()
    print("=" * 72)
    print("TEXT-TO-SQL EVALUATION REPORT")
    print("=" * 72)
    for r in report["records"]:
        mark = "PASS" if r["passed"] else "FAIL"
        print(
            f"[{mark}] {r['scenario']} | status={r['actual_status']} "
            f"(exp={r['expected_status']}) | cache={r['cache_hit']} | {r['latency_ms']} ms"
        )
    print("-" * 72)
    print(
        f"Pass Rate: {report['passed']}/{report['total_scenarios']} ({report['pass_rate']}%) | "
        f"Cache Hit Rate: {report['cache_hits']}/{report['total_scenarios']} ({report['cache_hit_rate']}%) | "
        f"Avg Latency: {report['avg_latency_ms']} ms"
    )