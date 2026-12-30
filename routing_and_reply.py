from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableBranch, RunnableLambda
from analysis_chains import parallel_analysis
from llm_setup import llm
from prompts_and_parsers import SqlGenerationResult, sql_output_parser


def _flatten_analysis_input(payload: dict) -> dict:
    """Flatten parallel_analysis output so downstream prompts can access all fields cleanly."""
    original = payload["input"]
    return {
        "database_context": original["database_context"],
        "question": original["question"],
        "schema_status": payload["schema_status"],
        "ambiguity_status": payload["ambiguity_status"],
        "candidate_tables": ", ".join(payload["candidate_tables"]),
        "condition_hints": payload["condition_hints"],
    }


def _is_missing_schema(payload: dict) -> bool:
    schema_ok = payload["schema_status"].strip().startswith("CLEAR")
    ambiguous = "AMBIGUOUS" in payload["ambiguity_status"].upper()
    return (not schema_ok) and (not ambiguous)


def _is_ambiguous_only(payload: dict) -> bool:
    schema_ok = payload["schema_status"].strip().startswith("CLEAR")
    ambiguous = "AMBIGUOUS" in payload["ambiguity_status"].upper()
    return schema_ok and ambiguous


def _is_clear_and_unambiguous(payload: dict) -> bool:
    schema_ok = payload["schema_status"].strip().startswith("CLEAR")
    ambiguous = "AMBIGUOUS" in payload["ambiguity_status"].upper()
    return schema_ok and (not ambiguous)


# Step 7: Response / Action Chains (each produces a valid SqlGenerationResult)
clear_sql_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Generate a safe, accurate SQL query strictly from the provided DATABASE CONTEXT and QUESTION.\n"
            "Do NOT invent tables or columns outside DATABASE CONTEXT.\n"
            "Populate sql_query, explanation, tables_used, and conditions_applied.\n\n{format_instructions}",
        ),
        (
            "human",
            "DATABASE CONTEXT:\n{database_context}\n\nQUESTION:\n{question}\n"
            "Candidate tables: {candidate_tables}\nCondition hints: {condition_hints}",
        ),
    ]
).partial(format_instructions=sql_output_parser.get_format_instructions())
clear_sql_chain = clear_sql_prompt | llm | sql_output_parser

missing_schema_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "The database schema is missing or insufficient for the request.\n"
            "Do NOT invent table or column names. Set sql_query to 'MISSING_SCHEMA'.\n"
            "Explain clearly in 'explanation' what schema details are needed, list only any confirmed "
            "tables in 'tables_used' (or [] if none), and note any attempted conditions in 'conditions_applied'.\n\n"
            "{format_instructions}",
        ),
        (
            "human",
            "DATABASE CONTEXT:\n{database_context}\n\nQUESTION:\n{question}\n"
            "Schema analysis: {schema_status}\nCondition hints: {condition_hints}",
        ),
    ]
).partial(format_instructions=sql_output_parser.get_format_instructions())
missing_schema_chain = missing_schema_prompt | llm | sql_output_parser

ambiguous_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "The schema is available, but the user's question contains ambiguous or undefined criteria.\n"
            "Do NOT guess undefined thresholds or rules. Set sql_query to 'CLARIFICATION_NEEDED'.\n"
            "Explain the ambiguity in 'explanation', list relevant schema tables in 'tables_used', "
            "and list each unclear/ambiguous condition in 'conditions_applied' (e.g., 'recent (undefined)').\n\n"
            "{format_instructions}",
        ),
        (
            "human",
            "DATABASE CONTEXT:\n{database_context}\n\nQUESTION:\n{question}\n"
            "Ambiguity analysis: {ambiguity_status}\nCondition hints: {condition_hints}",
        ),
    ]
).partial(format_instructions=sql_output_parser.get_format_instructions())
ambiguous_chain = ambiguous_prompt | llm | sql_output_parser

combined_issues_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "The request has BOTH schema gaps/missing context AND ambiguous or undefined terms.\n"
            "Do NOT guess schema columns or undefined criteria. Set sql_query to 'MISSING_SCHEMA_AND_AMBIGUOUS'.\n"
            "Explain both the missing schema details and the ambiguous phrasing clearly in 'explanation', "
            "keep 'tables_used' strictly grounded (or [] if none), and list ambiguous/unclear items in 'conditions_applied'.\n\n"
            "{format_instructions}",
        ),
        (
            "human",
            "DATABASE CONTEXT:\n{database_context}\n\nQUESTION:\n{question}\n"
            "Schema analysis: {schema_status}\nAmbiguity analysis: {ambiguity_status}\n"
            "Condition hints: {condition_hints}",
        ),
    ]
).partial(format_instructions=sql_output_parser.get_format_instructions())
combined_issues_chain = combined_issues_prompt | llm | sql_output_parser

# Step 8: Conditional Routing via RunnableBranch
sql_branch = RunnableBranch(
    (_is_clear_and_unambiguous, clear_sql_chain),
    (_is_missing_schema, missing_schema_chain),
    (_is_ambiguous_only, ambiguous_chain),
    combined_issues_chain,  # Default when both schema issues and ambiguity exist
)

routed_sql_chain = (
    parallel_analysis
    | RunnableLambda(_flatten_analysis_input)
    | sql_branch
)


if __name__ == "__main__":
    cases = [
        {
            "database_context": "Table users(id, name, age, city)",
            "question": "Show all users older than 25",
        },
        {
            "database_context": "Table users(id, name, age, city)",
            "question": "Show recent users",
        },
        {
            "database_context": "Table users(id, name, age, city)",
            "question": "Show active users",
        },
        {
            "database_context": "Not provided",
            "question": "Show all orders from last week",
        },
    ]

    for c in cases:
        out: SqlGenerationResult = routed_sql_chain.invoke(c)
        print("===", c["question"], "===")
        print(out.model_dump_json(indent=2))
        print()