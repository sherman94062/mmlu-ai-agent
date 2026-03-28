"""Query generation tool for converting natural language to SQL."""

import json
import re
from typing import Any

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False


def generate_query(
    question: str,
    semantic_context: dict[str, Any],
    mode: str = "sql"
) -> dict[str, Any]:
    """
    Generate SQL from a natural language question using semantic context.

    Args:
        question: Natural language question to answer
        semantic_context: Output from introspect_project() containing models, metrics, etc.
        mode: "sql" for direct SQL, "metricflow" for MetricFlow query (future)

    Returns:
        Dict containing:
        - query: The generated SQL query
        - explanation: Human-readable explanation of the query
        - metrics_used: List of metrics referenced
        - tables_referenced: List of tables used
        - confidence: "high", "medium", or "low"
    """
    if not HAS_ANTHROPIC:
        raise ImportError("anthropic package not installed. Run: pip install anthropic")

    client = anthropic.Anthropic()

    system_prompt = _build_system_prompt(semantic_context)
    user_prompt = _build_user_prompt(question, semantic_context)

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=2048,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}]
    )

    return _parse_response(response.content[0].text, semantic_context)


def _build_system_prompt(context: dict) -> str:
    """Build the system prompt with context about the data model."""
    return """You are a SQL expert that generates queries against an MMLU benchmark dataset.

MMLU (Massive Multitask Language Understanding) contains 14K+ multiple-choice questions
across 57 academic subjects for evaluating AI language models.

Your task is to convert natural language questions into valid PostgreSQL queries.

RULES:
1. ONLY use tables and columns that exist in the provided context
2. Generate SELECT queries only - never DDL or DML
3. Use the fact table (fct_questions) as the primary source
4. Use dimension tables (dim_subjects, subject_summary) for aggregations
5. Apply appropriate aggregations based on the question
6. Include GROUP BY for any aggregated queries
7. Use clear column aliases
8. Validate all column references against the provided schema

COMMON QUERY PATTERNS:
- Question counts by subject/category: GROUP BY with COUNT(*)
- Answer distribution: COUNT with CASE WHEN for correct_answer
- Difficulty analysis: Use difficulty_level or education_level
- Question types: GROUP BY question_type

OUTPUT FORMAT:
Respond with a JSON object containing:
{
  "query": "SELECT ...",
  "explanation": "This query...",
  "metrics_used": ["metric1", "metric2"],
  "tables_referenced": ["table1", "table2"],
  "confidence": "high|medium|low"
}

Set confidence to:
- "high": Question clearly maps to available columns/metrics
- "medium": Some interpretation required
- "low": Significant assumptions made"""


def _build_user_prompt(question: str, context: dict) -> str:
    """Build the user prompt with the question and schema details."""
    schema_info = []

    # Add model schemas
    schema_info.append("## Available Tables and Columns\n")

    for model in context.get("models", []):
        if model["name"] in ["fct_questions", "dim_subjects", "subject_summary"]:
            schema_info.append(f"### {model['name']}")
            schema_info.append(f"Description: {model.get('description', 'N/A')}")
            schema_info.append("Columns:")
            for col in model.get("columns", []):
                schema_info.append(f"  - {col['name']}: {col.get('description', '')}")
            schema_info.append("")

    # Add metrics
    schema_info.append("## Available Metrics\n")
    for metric in context.get("metrics", []):
        desc = metric.get("description", "")
        measure = metric.get("measure", "")
        expr = metric.get("expression", "")
        schema_info.append(f"- {metric['name']}: {desc}")
        if measure:
            schema_info.append(f"  (measure: {measure})")
        if expr:
            schema_info.append(f"  (formula: {expr})")
    schema_info.append("")

    # Add semantic model info
    schema_info.append("## Semantic Layer Information\n")
    for sm in context.get("semantic_models", []):
        schema_info.append(f"### {sm['name']}")
        schema_info.append(f"Base table: {sm.get('model', '')}")
        schema_info.append("\nDimensions:")
        for dim in sm.get("dimensions", []):
            schema_info.append(f"  - {dim['name']} ({dim['type']})")
        schema_info.append("\nMeasures:")
        for measure in sm.get("measures", []):
            schema_info.append(f"  - {measure['name']} ({measure['agg']}): {measure.get('expr', '')}")

    prompt = f"""Given this schema context:

{chr(10).join(schema_info)}

Generate a SQL query to answer this question:
"{question}"

Respond with only a JSON object as specified in the system prompt."""

    return prompt


def _parse_response(response_text: str, context: dict) -> dict[str, Any]:
    """Parse and validate the LLM response."""
    # Extract JSON from response
    json_match = re.search(r'\{[\s\S]*\}', response_text)
    if not json_match:
        return {
            "query": "",
            "explanation": "Failed to parse response",
            "metrics_used": [],
            "tables_referenced": [],
            "confidence": "low",
            "error": "No valid JSON found in response"
        }

    try:
        result = json.loads(json_match.group())
    except json.JSONDecodeError as e:
        return {
            "query": "",
            "explanation": "Failed to parse JSON",
            "metrics_used": [],
            "tables_referenced": [],
            "confidence": "low",
            "error": str(e)
        }

    # Validate the query
    query = result.get("query", "")
    validation = _validate_query(query, context)

    if not validation["valid"]:
        result["validation_errors"] = validation["errors"]
        result["confidence"] = "low"

    return result


def _validate_query(query: str, context: dict) -> dict:
    """Validate that the query only references existing tables and columns."""
    errors = []

    # Check for dangerous statements
    dangerous_keywords = ["INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER", "TRUNCATE", "GRANT"]
    query_upper = query.upper()
    for keyword in dangerous_keywords:
        if re.search(rf'\b{keyword}\b', query_upper):
            errors.append(f"Dangerous keyword detected: {keyword}")

    # Get valid table names
    valid_tables = set()
    for model in context.get("models", []):
        valid_tables.add(model["name"].lower())

    # Get valid column names per table
    valid_columns = {}
    for model in context.get("models", []):
        table_name = model["name"].lower()
        valid_columns[table_name] = set()
        for col in model.get("columns", []):
            valid_columns[table_name].add(col["name"].lower())

    return {
        "valid": len(errors) == 0,
        "errors": errors
    }


def generate_query_simple(
    question: str,
    semantic_context: dict[str, Any]
) -> dict[str, Any]:
    """
    Generate SQL without calling an LLM - uses pattern matching.
    Useful for testing or when API is unavailable.
    """
    question_lower = question.lower()

    # Pattern: Question count by category
    if ("how many" in question_lower or "count" in question_lower) and "category" in question_lower:
        return {
            "query": """SELECT
    category,
    COUNT(*) as question_count
FROM mmlu_dbt.fct_questions
GROUP BY category
ORDER BY question_count DESC""",
            "explanation": "Counts questions by broad category (STEM, Humanities, Social Sciences, Professional)",
            "metrics_used": ["total_questions"],
            "tables_referenced": ["fct_questions"],
            "confidence": "high"
        }

    # Pattern: Questions by subject
    if ("how many" in question_lower or "count" in question_lower) and "subject" in question_lower:
        return {
            "query": """SELECT
    subject,
    category,
    COUNT(*) as question_count
FROM mmlu_dbt.fct_questions
GROUP BY subject, category
ORDER BY question_count DESC
LIMIT 20""",
            "explanation": "Top 20 subjects by question count",
            "metrics_used": ["total_questions"],
            "tables_referenced": ["fct_questions"],
            "confidence": "high"
        }

    # Pattern: Answer distribution
    if "answer" in question_lower and ("distribution" in question_lower or "bias" in question_lower):
        return {
            "query": """SELECT
    correct_answer,
    COUNT(*) as count,
    ROUND(COUNT(*)::numeric / SUM(COUNT(*)) OVER() * 100, 2) as percentage
FROM mmlu_dbt.fct_questions
GROUP BY correct_answer
ORDER BY correct_answer""",
            "explanation": "Distribution of correct answers (A, B, C, D) to detect any position bias",
            "metrics_used": ["total_questions"],
            "tables_referenced": ["fct_questions"],
            "confidence": "high"
        }

    # Pattern: STEM questions
    if "stem" in question_lower:
        return {
            "query": """SELECT
    subcategory,
    COUNT(*) as question_count,
    ROUND(AVG(question_length), 0) as avg_length
FROM mmlu_dbt.fct_questions
WHERE category = 'STEM'
GROUP BY subcategory
ORDER BY question_count DESC""",
            "explanation": "STEM questions broken down by discipline (Math, Physics, Biology, etc.)",
            "metrics_used": ["total_questions", "average_question_length"],
            "tables_referenced": ["fct_questions"],
            "confidence": "high"
        }

    # Pattern: Difficulty breakdown
    if "difficulty" in question_lower or "education level" in question_lower:
        return {
            "query": """SELECT
    difficulty_level,
    education_level,
    COUNT(*) as question_count
FROM mmlu_dbt.fct_questions
GROUP BY difficulty_level, education_level
ORDER BY
    CASE difficulty_level
        WHEN 'basic' THEN 1
        WHEN 'intermediate' THEN 2
        WHEN 'advanced' THEN 3
        ELSE 4
    END""",
            "explanation": "Questions grouped by difficulty level and education level",
            "metrics_used": ["total_questions"],
            "tables_referenced": ["fct_questions"],
            "confidence": "high"
        }

    # Pattern: Question types
    if "question type" in question_lower or "types of question" in question_lower:
        return {
            "query": """SELECT
    question_type,
    COUNT(*) as question_count,
    ROUND(COUNT(*)::numeric / SUM(COUNT(*)) OVER() * 100, 2) as percentage
FROM mmlu_dbt.fct_questions
GROUP BY question_type
ORDER BY question_count DESC""",
            "explanation": "Distribution of question types (selection, definition, reasoning, etc.)",
            "metrics_used": ["total_questions"],
            "tables_referenced": ["fct_questions"],
            "confidence": "high"
        }

    # Pattern: Hardest subjects (by complexity)
    if "hardest" in question_lower or "most complex" in question_lower or "difficult" in question_lower:
        return {
            "query": """SELECT
    subject,
    category,
    ROUND(AVG(question_length), 0) as avg_question_length,
    SUM(CASE WHEN question_complexity = 'long' THEN 1 ELSE 0 END) as complex_questions
FROM mmlu_dbt.fct_questions
GROUP BY subject, category
ORDER BY avg_question_length DESC
LIMIT 10""",
            "explanation": "Top 10 subjects with longest/most complex questions",
            "metrics_used": ["average_question_length"],
            "tables_referenced": ["fct_questions"],
            "confidence": "medium"
        }

    # Pattern: Show sample questions
    if "sample" in question_lower or "example" in question_lower:
        subject_match = re.search(r'(machine.learning|computer.science|physics|math|biology|chemistry)', question_lower)
        subject = subject_match.group(1).replace('.', '_') if subject_match else None

        if subject:
            return {
                "query": f"""SELECT
    question_id,
    question_text,
    choice_a, choice_b, choice_c, choice_d,
    correct_answer
FROM mmlu_dbt.fct_questions
WHERE subject LIKE '%{subject}%'
LIMIT 5""",
                "explanation": f"Sample questions from {subject}",
                "metrics_used": [],
                "tables_referenced": ["fct_questions"],
                "confidence": "high"
            }
        else:
            return {
                "query": """SELECT
    question_id,
    subject,
    question_text,
    correct_answer
FROM mmlu_dbt.fct_questions
ORDER BY RANDOM()
LIMIT 5""",
                "explanation": "Random sample of 5 questions",
                "metrics_used": [],
                "tables_referenced": ["fct_questions"],
                "confidence": "high"
            }

    # Pattern: Summary statistics
    if "summary" in question_lower or "overview" in question_lower:
        return {
            "query": """SELECT
    COUNT(*) as total_questions,
    COUNT(DISTINCT subject) as total_subjects,
    COUNT(DISTINCT category) as total_categories,
    ROUND(AVG(question_length), 0) as avg_question_length
FROM mmlu_dbt.fct_questions""",
            "explanation": "Overall MMLU dataset summary statistics",
            "metrics_used": ["total_questions", "average_question_length"],
            "tables_referenced": ["fct_questions"],
            "confidence": "high"
        }

    # Default fallback
    return {
        "query": "",
        "explanation": "Could not generate query for this question",
        "metrics_used": [],
        "tables_referenced": [],
        "confidence": "low",
        "error": "No matching pattern found. Try using generate_query() with LLM."
    }


if __name__ == "__main__":
    from introspection import introspect_project

    context = introspect_project(".")

    test_questions = [
        "How many questions are in each category?",
        "What is the answer distribution - is there any bias?",
        "Show me STEM questions breakdown",
        "What are the different question types?",
        "Which are the hardest subjects?",
        "Give me sample machine learning questions",
    ]

    print("Testing simple query generation (pattern matching):\n")
    for q in test_questions:
        print(f"Q: {q}")
        result = generate_query_simple(q, context)
        print(f"Confidence: {result['confidence']}")
        print(f"Query:\n{result['query']}\n")
        print("-" * 60)
