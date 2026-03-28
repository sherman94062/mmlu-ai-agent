"""
MMLU AI Agent - Streamlit UI

A conversational agent for exploring the MMLU (Massive Multitask Language Understanding)
benchmark dataset through natural language queries.
"""

import streamlit as st
import psycopg2
import time
import json
from pathlib import Path
import sys

# Add agent module to path
sys.path.insert(0, str(Path(__file__).parent))

from agent.introspection import introspect_project, format_context_for_llm
from agent.query_generator import generate_query, generate_query_simple

# Connection string
CONNECTION_STRING = "postgresql://arthursherman@localhost:5432/tpch"

# Page config
st.set_page_config(
    page_title="MMLU AI Agent",
    page_icon="🧠",
    layout="wide"
)


def get_db_connection():
    """Get PostgreSQL connection."""
    return psycopg2.connect(CONNECTION_STRING)


def execute_query(query: str) -> tuple:
    """Execute a query and return results with timing."""
    conn = get_db_connection()
    cur = conn.cursor()

    start_time = time.time()
    try:
        cur.execute(query)
        columns = [desc[0] for desc in cur.description] if cur.description else []
        rows = cur.fetchall()
        elapsed = time.time() - start_time
        return {"columns": columns, "rows": rows, "elapsed": elapsed, "error": None}
    except Exception as e:
        elapsed = time.time() - start_time
        return {"columns": [], "rows": [], "elapsed": elapsed, "error": str(e)}
    finally:
        cur.close()
        conn.close()


def load_context():
    """Load dbt project context."""
    try:
        return introspect_project(".")
    except FileNotFoundError:
        return None


def render_query_tab(context: dict):
    """Render the main query interface."""
    st.markdown("### Ask questions about the MMLU benchmark dataset")

    # Connection info
    st.sidebar.markdown("---")
    st.sidebar.markdown("**Connection**")
    st.sidebar.code(CONNECTION_STRING, language=None)

    # Dataset info
    st.sidebar.markdown("**Dataset**")
    st.sidebar.markdown("""
    - 14,042 questions
    - 57 subjects
    - 4 categories
    """)

    # Example questions
    st.sidebar.markdown("**Example Questions**")
    examples = [
        "How many questions are in each category?",
        "What is the answer distribution?",
        "Show me STEM breakdown",
        "Which are the hardest subjects?",
        "What question types exist?",
        "Give me sample machine learning questions",
    ]
    for ex in examples:
        if st.sidebar.button(ex, key=f"ex_{ex[:20]}"):
            st.session_state.current_question = ex

    # Query input
    question = st.text_input(
        "Your question:",
        value=st.session_state.get("current_question", ""),
        placeholder="e.g., How many questions are in each category?"
    )

    col1, col2 = st.columns([1, 1])
    with col1:
        use_llm = st.checkbox("Use LLM (Claude)", value=False,
                              help="Use Claude to generate SQL. Requires ANTHROPIC_API_KEY.")
    with col2:
        if st.button("Ask", type="primary"):
            if question:
                with st.spinner("Generating query..."):
                    if use_llm:
                        try:
                            result = generate_query(question, context)
                        except Exception as e:
                            st.error(f"LLM error: {e}")
                            result = generate_query_simple(question, context)
                    else:
                        result = generate_query_simple(question, context)

                    st.session_state.last_result = result

    # Display results
    if "last_result" in st.session_state:
        result = st.session_state.last_result

        if result.get("error"):
            st.warning(f"⚠️ {result['error']}")
        elif not result.get("query"):
            st.warning("No query generated. Try rephrasing your question.")
        else:
            # Show generated SQL
            st.markdown("**Generated SQL:**")
            st.code(result["query"], language="sql")

            # Metadata
            col1, col2, col3 = st.columns(3)
            with col1:
                st.markdown(f"**Confidence:** {result.get('confidence', 'N/A')}")
            with col2:
                tables = result.get("tables_referenced", [])
                st.markdown(f"**Tables:** {', '.join(tables) if tables else 'N/A'}")
            with col3:
                metrics = result.get("metrics_used", [])
                st.markdown(f"**Metrics:** {', '.join(metrics) if metrics else 'N/A'}")

            # Explanation
            if result.get("explanation"):
                st.markdown(f"**Explanation:** {result['explanation']}")

            # Execute and show results
            st.markdown("---")
            st.markdown("**Results:**")

            query_result = execute_query(result["query"])

            if query_result["error"]:
                st.error(f"Query error: {query_result['error']}")
            else:
                st.markdown(f"*Query executed in {query_result['elapsed']*1000:.1f}ms*")

                if query_result["rows"]:
                    import pandas as pd
                    df = pd.DataFrame(query_result["rows"], columns=query_result["columns"])
                    st.dataframe(df, use_container_width=True)

                    # Visualization for certain query types
                    if len(df.columns) >= 2 and len(df) > 1:
                        numeric_cols = df.select_dtypes(include=['number']).columns
                        if len(numeric_cols) > 0:
                            st.bar_chart(df.set_index(df.columns[0])[numeric_cols[0]])
                else:
                    st.info("Query returned no results")


def render_schema_tab(context: dict):
    """Render the schema visualization tab."""
    st.markdown("### MMLU Data Model")

    # Graphviz diagram
    dot = """
    digraph G {
        rankdir=TB;
        node [shape=box, style="rounded,filled", fontname="Helvetica"];
        edge [color="#666666"];

        // Raw tables (yellow)
        subgraph cluster_raw {
            label="Raw Data (mmlu schema)";
            style=filled;
            fillcolor="#FFF3CD";
            questions_raw [label="questions\\n14,042 rows", fillcolor="#FFE69C"];
            subjects_raw [label="subjects\\n57 rows", fillcolor="#FFE69C"];
            categories_raw [label="categories\\n4 rows", fillcolor="#FFE69C"];
        }

        // Staging views (blue)
        subgraph cluster_staging {
            label="Staging (dbt views)";
            style=filled;
            fillcolor="#D1ECF1";
            stg_questions [label="stg_questions\\n+ question_type\\n+ question_length", fillcolor="#9ECFDA"];
            stg_subjects [label="stg_subjects\\n+ difficulty_level\\n+ education_level", fillcolor="#9ECFDA"];
        }

        // Mart tables (green)
        subgraph cluster_marts {
            label="Analytics (dbt tables)";
            style=filled;
            fillcolor="#D4EDDA";
            dim_subjects [label="dim_subjects\\n57 rows", fillcolor="#A3D9A5"];
            fct_questions [label="fct_questions\\n14,042 rows", fillcolor="#A3D9A5"];
            subject_summary [label="subject_summary\\n57 rows", fillcolor="#A3D9A5"];
        }

        // Edges
        questions_raw -> stg_questions;
        subjects_raw -> stg_subjects;
        stg_subjects -> dim_subjects;
        stg_questions -> fct_questions;
        dim_subjects -> fct_questions;
        fct_questions -> subject_summary;
    }
    """
    st.graphviz_chart(dot)

    # Table details
    st.markdown("---")
    st.markdown("### Table Details")

    tab1, tab2, tab3 = st.tabs(["fct_questions", "dim_subjects", "subject_summary"])

    with tab1:
        st.markdown("""
        **Fact table with all 14K benchmark questions**

        | Column | Description |
        |--------|-------------|
        | question_id | Unique identifier |
        | question_text | The question |
        | subject | Academic subject |
        | category | STEM / Humanities / Social Sciences / Professional |
        | choice_a, b, c, d | Answer choices |
        | correct_answer | A, B, C, or D |
        | question_type | selection, definition, reasoning, etc. |
        | difficulty_level | basic, intermediate, advanced, varied |
        | question_complexity | short, medium, long |
        """)

    with tab2:
        st.markdown("""
        **Dimension table with 57 academic subjects**

        | Column | Description |
        |--------|-------------|
        | subject | Subject identifier |
        | category | Broad category |
        | subcategory | Discipline (Math, Physics, etc.) |
        | difficulty_level | Estimated difficulty |
        | education_level | K-8, High School, College, Professional |
        | question_count | Questions in this subject |
        """)

    with tab3:
        st.markdown("""
        **Pre-aggregated subject statistics**

        | Column | Description |
        |--------|-------------|
        | subject | Subject identifier |
        | total_questions | Question count |
        | selection_questions | "Which..." questions |
        | definition_questions | "What is..." questions |
        | answer_a_count, b, c, d | Answer distribution |
        | avg_question_length | Average length in chars |
        """)


def render_metrics_tab(context: dict):
    """Render the metrics exploration tab."""
    st.markdown("### MMLU Metrics & Dimensions")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("#### Dimensions")
        st.markdown("""
        | Dimension | Type | Description |
        |-----------|------|-------------|
        | subject | categorical | 57 academic subjects |
        | category | categorical | STEM, Humanities, Social Sciences, Professional |
        | subcategory | categorical | Discipline within category |
        | difficulty_level | categorical | basic, intermediate, advanced, varied |
        | education_level | categorical | K-8, High School, College, Professional |
        | question_type | categorical | selection, definition, reasoning, etc. |
        | question_complexity | categorical | short, medium, long |
        | correct_answer | categorical | A, B, C, or D |
        """)

    with col2:
        st.markdown("#### Metrics")
        st.markdown("""
        | Metric | Formula | Description |
        |--------|---------|-------------|
        | total_questions | COUNT(*) | Number of questions |
        | average_question_length | AVG(length) | Avg chars per question |
        | questions_per_subject | total / 57 | Avg questions per subject |
        """)

    st.markdown("---")
    st.markdown("### Live Statistics")

    # Fetch some live stats
    stats_query = """
    SELECT
        category,
        COUNT(*) as questions,
        COUNT(DISTINCT subject) as subjects,
        ROUND(AVG(question_length), 0) as avg_length
    FROM mmlu_dbt.fct_questions
    GROUP BY category
    ORDER BY questions DESC
    """
    result = execute_query(stats_query)

    if not result["error"] and result["rows"]:
        import pandas as pd
        df = pd.DataFrame(result["rows"], columns=result["columns"])
        st.dataframe(df, use_container_width=True)


def render_pipeline_tab(context: dict):
    """Render the dbt pipeline explanation tab."""
    st.markdown("### Full Data Pipeline: From Hugging Face to Analytics")

    st.markdown("""
    ```
    ┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐
    │  Hugging Face   │      │  load_mmlu.py   │      │  dbt build      │      │  Streamlit UI   │
    │  (MMLU dataset) │  →   │  (Python ETL)   │  →   │  (transforms)   │  →   │  (this app)     │
    │  14K questions  │      │  → PostgreSQL   │      │  → analytics    │      │  → insights     │
    └─────────────────┘      └─────────────────┘      └─────────────────┘      └─────────────────┘
    ```
    """)

    st.markdown("---")

    # Step 1: Data Source
    st.markdown("## Step 1: Data Source (Hugging Face)")
    col1, col2 = st.columns([1, 1])

    with col1:
        st.markdown("""
        **MMLU Dataset:**
        - Published by: CAIS (Center for AI Safety)
        - Format: Parquet files
        - URL: `hf://datasets/cais/mmlu/all/test-*.parquet`

        **Structure:**
        - question (text)
        - subject (57 categories)
        - choices (array of 4 options)
        - answer (0-3 index)
        """)

    with col2:
        st.markdown("**Subject Categories:**")
        st.markdown("""
        | Category | Subjects | Questions |
        |----------|----------|-----------|
        | Professional | 14 | 4,641 |
        | Humanities | 12 | 3,171 |
        | STEM | 19 | 3,153 |
        | Social Sciences | 12 | 3,077 |
        """)

    st.markdown("---")

    # Step 2: Load Script
    st.markdown("## Step 2: ETL Script (load_mmlu.py)")
    col1, col2 = st.columns([1, 1])

    with col1:
        st.markdown("""
        **What it does:**
        1. Connects to Hugging Face via DuckDB
        2. Downloads MMLU test set
        3. Enriches with category mappings
        4. Creates PostgreSQL tables in `mmlu` schema
        5. Bulk loads data via COPY

        **Tables created:**
        - `mmlu.questions` (14,042 rows)
        - `mmlu.subjects` (57 rows)
        - `mmlu.categories` (4 rows)
        """)

    with col2:
        st.markdown("**Source File: `load_mmlu.py`**")
        load_path = Path("load_mmlu.py")
        if load_path.exists():
            code = load_path.read_text()
            # Show first 60 lines
            lines = code.split('\n')[:60]
            st.code('\n'.join(lines) + '\n...', language="python")

    st.markdown("---")

    # Step 3: dbt Models
    st.markdown("## Step 3: dbt Transformations")

    st.markdown("""
    **Staging Models (Views):**
    - `stg_questions` - Adds question_type, question_length
    - `stg_subjects` - Adds difficulty_level, education_level

    **Mart Models (Tables):**
    - `dim_subjects` - Subject dimension with rankings
    - `fct_questions` - Enriched fact table
    - `subject_summary` - Pre-aggregated stats
    """)

    # Show a sample model
    with st.expander("View: stg_questions.sql"):
        stg_path = Path("models/staging/stg_questions.sql")
        if stg_path.exists():
            st.code(stg_path.read_text(), language="sql")

    with st.expander("View: fct_questions.sql"):
        fct_path = Path("models/marts/fct_questions.sql")
        if fct_path.exists():
            st.code(fct_path.read_text(), language="sql")


def main():
    st.title("🧠 MMLU AI Agent")
    st.markdown("*Explore AI benchmark data through natural language*")

    # Load context
    context = load_context()
    if context is None:
        st.error("dbt artifacts not found. Run `dbt build` first.")
        return

    # Tabs
    tab1, tab2, tab3, tab4 = st.tabs(["Query", "Schema", "Pipeline", "Metrics"])

    with tab1:
        render_query_tab(context)

    with tab2:
        render_schema_tab(context)

    with tab3:
        render_pipeline_tab(context)

    with tab4:
        render_metrics_tab(context)


if __name__ == "__main__":
    main()
