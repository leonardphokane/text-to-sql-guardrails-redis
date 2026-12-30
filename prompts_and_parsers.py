from typing import List
from langchain_core.output_parsers import (
    CommaSeparatedListOutputParser,
    PydanticOutputParser,
    StrOutputParser,
)
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field


class SqlGenerationResult(BaseModel):
    """Structured output matching the Text-to-SQL Generator specification."""

    sql_query: str = Field(
        description=(
            "Generated SQL query based strictly on provided schema and question, "
            "or a safe status/note (e.g., 'CLARIFICATION_NEEDED' or 'MISSING_SCHEMA') "
            "when schema details are missing or key terms are ambiguous."
        )
    )
    explanation: str = Field(
        description="Concise explanation of the query or why clarification/schema is needed."
    )
    tables_used: List[str] = Field(
        default_factory=list,
        description="List of table names referenced strictly from the provided database context.",
    )
    conditions_applied: List[str] = Field(
        default_factory=list,
        description="List of filter/join conditions applied or flagged as unclear/undefined.",
    )


# 1. Primary structured parser for the final Text-to-SQL schema
sql_output_parser = PydanticOutputParser(pydantic_object=SqlGenerationResult)

# 2. Supporting parsers for focused sub-tasks (Step 5 analysis chains)
text_parser = StrOutputParser()
list_parser = CommaSeparatedListOutputParser()

# 3. Main Text-to-SQL ChatPromptTemplate (System + Human messages + format instructions)
sql_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a precise Text-to-SQL assistant. Follow these strict rules:\n"
            "1. Rely ONLY on the provided DATABASE CONTEXT and QUESTION.\n"
            "2. Never invent or assume table names, column names, or relationships not in DATABASE CONTEXT.\n"
            "3. If DATABASE CONTEXT is missing or lacks required tables/columns, do not guess—mark sql_query "
            "as 'MISSING_SCHEMA' and explain clearly what schema information is missing.\n"
            "4. If the QUESTION contains ambiguous or undefined terms (such as 'recent', 'top', or 'active' "
            "without a defined column/rule), flag the unclear condition in conditions_applied and "
            "explain the ambiguity rather than fabricating logic.\n"
            "5. Return valid JSON matching the required format instructions.\n\n"
            "{format_instructions}",
        ),
        (
            "human",
            "DATABASE CONTEXT:\n{database_context}\n\nQUESTION:\n{question}",
        ),
    ]
).partial(format_instructions=sql_output_parser.get_format_instructions())


if __name__ == "__main__":
    from llm_setup import llm

    chain = sql_prompt | llm | sql_output_parser
    sample = chain.invoke(
        {
            "database_context": "Table users(id, name, age, city)",
            "question": "Show all users older than 25",
        }
    )
    print(sample.model_dump_json(indent=2))