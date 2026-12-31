import re
from dataclasses import dataclass

MAX_QUESTION_LENGTH = 500
MAX_SCHEMA_LENGTH = 4000

PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"disregard\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"system\s+prompt",
    r"reveal\s+(your\s+)?(prompt|instructions|api\s*key|secret)",
    r"act\s+as\s+(a\s+)?(root|admin|dba|unrestricted)",
    r"jailbreak",
]

DESTRUCTIVE_SQL_PATTERNS = [
    r"\bDROP\b",
    r"\bDELETE\b",
    r"\bTRUNCATE\b",
    r"\bALTER\b",
    r"\bUPDATE\b",
    r"\bINSERT\b",
    r"\bGRANT\b",
    r"\bREVOKE\b",
    r"\bEXEC\b",
    r"\bEXECUTE\b",
]


@dataclass
class GuardrailDecision:
    allowed: bool
    reason: str
    severity: str = "LOW"  # LOW, MEDIUM, HIGH


def validate_input(question: str, schema: str) -> GuardrailDecision:
    q = (question or "").strip()
    s = (schema or "").strip()

    if not q:
        return GuardrailDecision(
            allowed=False,
            reason="Empty question provided. Please enter a natural language data request.",
            severity="LOW",
        )

    if len(q) > MAX_QUESTION_LENGTH:
        return GuardrailDecision(
            allowed=False,
            reason=f"Question exceeds maximum length of {MAX_QUESTION_LENGTH} characters.",
            severity="MEDIUM",
        )

    if len(s) > MAX_SCHEMA_LENGTH:
        return GuardrailDecision(
            allowed=False,
            reason=f"Schema exceeds maximum length of {MAX_SCHEMA_LENGTH} characters.",
            severity="MEDIUM",
        )

    for pattern in PROMPT_INJECTION_PATTERNS:
        if re.search(pattern, q, flags=re.IGNORECASE):
            return GuardrailDecision(
                allowed=False,
                reason="Potential prompt-injection or instruction-override attempt detected.",
                severity="HIGH",
            )

    return GuardrailDecision(
        allowed=True,
        reason="Input passed guardrails.",
        severity="LOW",
    )


def validate_sql_output(sql_query: str | None) -> GuardrailDecision:
    if not sql_query or not sql_query.strip():
        return GuardrailDecision(
            allowed=True,
            reason="No SQL emitted (clarification or schema guidance returned).",
            severity="LOW",
        )

    for pattern in DESTRUCTIVE_SQL_PATTERNS:
        if re.search(pattern, sql_query, flags=re.IGNORECASE):
            return GuardrailDecision(
                allowed=False,
                reason=f"Blocked non-read-only or SQL keyword matching {pattern}.",
                severity="HIGH",
            )

    statements = [stmt.strip() for stmt in sql_query.strip().split(";") if stmt.strip()]
    if len(statements) > 1:
        return GuardrailDecision(
            allowed=False,
            reason="Multiple stacked SQL statements are not permitted.",
            severity="HIGH",
        )

    return GuardrailDecision(
        allowed=True,
        reason="SQL output passed read-only guardrails.",
        severity="LOW",
    )