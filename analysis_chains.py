from langchain_core.output_parsers import CommaSeparatedListOutputParser, StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableParallel, RunnablePassthrough
from llm_setup import llm

str_parser = StrOutputParser()
csv_parser = CommaSeparatedListOutputParser()

# 1. Schema Coverage Chain: detects missing or insufficient schema context
schema_check_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You inspect a Text-to-SQL request for schema readiness. "
            "Reply with ONLY 'CLEAR' if DATABASE CONTEXT is present and provides relevant tables/columns "
            "for the QUESTION, or 'MISSING_SCHEMA' if DATABASE CONTEXT is empty/missing or lacks required schema details. "
            "Never assume schema details not shown.",
        ),
        ("human", "DATABASE CONTEXT:\n{database_context}\n\nQUESTION:\n{question}"),
    ]
)
schema_chain = schema_check_prompt | llm | str_parser

# 2. Ambiguity Chain: flags undefined/ambiguous terms like 'recent' or 'top'
ambiguity_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You inspect a Text-to-SQL QUESTION for ambiguous or undefined terms (such as 'recent', 'latest', "
            "'top', 'popular', 'soon', or subjective thresholds) given the DATABASE CONTEXT. "
            "Reply with 'AMBIGUOUS: <concise reason>' if any term is undefined/ambiguous, "
            "or 'CLEAR' if the request conditions are clear.",
        ),
        ("human", "DATABASE CONTEXT:\n{database_context}\n\nQUESTION:\n{question}"),
    ]
)
ambiguity_chain = ambiguity_prompt | llm | str_parser

# 3. Target Tables Chain: extracts relevant table names as a comma-separated list
tables_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "List ONLY the table names from DATABASE CONTEXT relevant to the QUESTION as a comma-separated list "
            "(e.g. users, orders). If no schema or matching tables exist, return 'none'.\n{format_instructions}",
        ),
        ("human", "DATABASE CONTEXT:\n{database_context}\n\nQUESTION:\n{question}"),
    ]
).partial(format_instructions=csv_parser.get_format_instructions())
tables_chain = tables_prompt | llm | csv_parser

# 4. Condition Hints Chain: extracts requested filter/join conditions from the question
conditions_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Extract the filter, sorting, or join conditions implied by the QUESTION in a concise 1-line summary. "
            "If any condition is ambiguous or missing schema support, note that briefly. Reply with 'none' if there are no conditions.",
        ),
        ("human", "DATABASE CONTEXT:\n{database_context}\n\nQUESTION:\n{question}"),
    ]
)
conditions_chain = conditions_prompt | llm | str_parser

# Step 6: Run all independent analysis chains in parallel while keeping original inputs
parallel_analysis = RunnableParallel(
    {
        "input": RunnablePassthrough(),
        "schema_status": schema_chain,
        "ambiguity_status": ambiguity_chain,
        "candidate_tables": tables_chain,
        "condition_hints": conditions_chain,
    }
)


if __name__ == "__main__":
    test_cases = [
        {
            "database_context": "Table users(id, name, age, city)",
            "question": "Show all users older than 25",
        },
        {
            "database_context": "Table users(id, name, age, city)",
            "question": "Show recent users",
        },
        {
            "database_context": "Not provided",
            "question": "Show all orders from last week",
        },
    ]

    for case in test_cases:
        result = parallel_analysis.invoke(case)
        print("=== CASE:", case["question"], "===")
        print("Schema status   :", result["schema_status"])
        print("Ambiguity status:", result["ambiguity_status"])
        print("Candidate tables:", result["candidate_tables"])
        print("Condition hints :", result["condition_hints"])
        print()