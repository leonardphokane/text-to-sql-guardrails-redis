import json
from typing import Any, Dict, Tuple

import gradio as gr

from app import TEST_SCENARIOS, QueryAuditTicket, run_guarded_query
from observability import flush_langfuse, get_langfuse_callbacks


def handle_query(
    question: str,
    database_context: str,
    use_cache: bool,
) -> Tuple[str, str, str, str, str, str]:
    callbacks = get_langfuse_callbacks()
    try:
        outcome: Dict[str, Any] = run_guarded_query(
            question=question,
            database_context=database_context,
            callbacks=callbacks,
            use_cache=use_cache,
        )
    finally:
        flush_langfuse()

    ticket: QueryAuditTicket = outcome["ticket"]
    sql_res = ticket.sql_result

    sql_display = sql_res.sql_query or "None"
    status_display = (
        f"**Status:** `{ticket.ticket_status}` | **Priority:** `{ticket.priority}` | "
        f"**Team:** `{ticket.assigned_team}` | **Human Review:** `{ticket.human_review_required}`"
    )
    guardrail_display = outcome["guardrail_status"]
    cache_display = (
        f"**Cache Hit:** `{outcome['cache_hit']}`"
        + (f"\n**Key:** `{outcome['cache_key']}`" if outcome.get("cache_key") else "")
    )
    details_display = (
        f"**Tables Used:** `{', '.join(sql_res.tables_used) if sql_res.tables_used else 'None'}`\n\n"
        f"**Conditions Applied:** `{', '.join(sql_res.conditions_applied) if sql_res.conditions_applied else 'None'}`\n\n"
        f"**Explanation:** {sql_res.explanation}"
    )
    raw_json = json.dumps(
        {
            "cache_hit": outcome["cache_hit"],
            "guardrail_status": outcome["guardrail_status"],
            "ticket": ticket.model_dump(),
        },
        indent=2,
    )
    return (
        sql_display,
        status_display,
        guardrail_display,
        cache_display,
        details_display,
        raw_json,
    )


EXAMPLE_ROWS = [
    [s["question"], s["database_context"], True] for s in TEST_SCENARIOS
]

with gr.Blocks(title="Text-to-SQL Generator") as demo:
    gr.Markdown(
        "# Text-to-SQL Generator\n"
        "Powered by Gemini (`gemini-3.5-flash-lite`), LangChain, Redis caching, Guardrails, and Langfuse observability."
    )

    with gr.Row():
        with gr.Column(scale=1):
            question_input = gr.Textbox(
                label="Natural Language Question",
                placeholder="e.g., Show all users older than 25",
                lines=3,
            )
            schema_input = gr.Textbox(
                label="Database Schema Context",
                placeholder="e.g., Table users(id, name, age, city)",
                lines=4,
            )
            use_cache_input = gr.Checkbox(
                label="Use Redis Cache",
                value=True,
            )
            submit_btn = gr.Button("Generate SQL & Audit Ticket", variant="primary")

            gr.Examples(
                examples=EXAMPLE_ROWS,
                inputs=[question_input, schema_input, use_cache_input],
                label="Sample Test Scenarios",
            )

        with gr.Column(scale=1):
            sql_output = gr.Code(label="Generated SQL / Guardrail Sentinel", language="sql")
            status_output = gr.Markdown(label="Audit Ticket Summary")
            guardrail_output = gr.Textbox(label="Guardrail Status", interactive=False)
            cache_output = gr.Markdown(label="Cache Status")
            details_output = gr.Markdown(label="Query Breakdown & Explanation")
            json_output = gr.Code(label="Full Ticket JSON", language="json")

    submit_btn.click(
        fn=handle_query,
        inputs=[question_input, schema_input, use_cache_input],
        outputs=[
            sql_output,
            status_output,
            guardrail_output,
            cache_output,
            details_output,
            json_output,
        ],
    )


if __name__ == "__main__":
    demo.launch()