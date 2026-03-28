"""
Load MMLU dataset from Hugging Face into PostgreSQL.

MMLU (Massive Multitask Language Understanding) is a benchmark for
measuring AI model knowledge across 57 academic subjects.
"""

import duckdb
import psycopg2
from io import StringIO

# Subject category mappings
SUBJECT_CATEGORIES = {
    # STEM
    "abstract_algebra": ("STEM", "Mathematics"),
    "anatomy": ("STEM", "Biology"),
    "astronomy": ("STEM", "Physics"),
    "college_biology": ("STEM", "Biology"),
    "college_chemistry": ("STEM", "Chemistry"),
    "college_computer_science": ("STEM", "Computer Science"),
    "college_mathematics": ("STEM", "Mathematics"),
    "college_physics": ("STEM", "Physics"),
    "computer_security": ("STEM", "Computer Science"),
    "conceptual_physics": ("STEM", "Physics"),
    "electrical_engineering": ("STEM", "Engineering"),
    "elementary_mathematics": ("STEM", "Mathematics"),
    "high_school_biology": ("STEM", "Biology"),
    "high_school_chemistry": ("STEM", "Chemistry"),
    "high_school_computer_science": ("STEM", "Computer Science"),
    "high_school_mathematics": ("STEM", "Mathematics"),
    "high_school_physics": ("STEM", "Physics"),
    "high_school_statistics": ("STEM", "Mathematics"),
    "machine_learning": ("STEM", "Computer Science"),

    # Humanities
    "formal_logic": ("Humanities", "Philosophy"),
    "high_school_european_history": ("Humanities", "History"),
    "high_school_us_history": ("Humanities", "History"),
    "high_school_world_history": ("Humanities", "History"),
    "international_law": ("Humanities", "Law"),
    "jurisprudence": ("Humanities", "Law"),
    "logical_fallacies": ("Humanities", "Philosophy"),
    "moral_disputes": ("Humanities", "Philosophy"),
    "moral_scenarios": ("Humanities", "Philosophy"),
    "philosophy": ("Humanities", "Philosophy"),
    "prehistory": ("Humanities", "History"),
    "world_religions": ("Humanities", "Religion"),

    # Social Sciences
    "econometrics": ("Social Sciences", "Economics"),
    "high_school_geography": ("Social Sciences", "Geography"),
    "high_school_government_and_politics": ("Social Sciences", "Political Science"),
    "high_school_macroeconomics": ("Social Sciences", "Economics"),
    "high_school_microeconomics": ("Social Sciences", "Economics"),
    "high_school_psychology": ("Social Sciences", "Psychology"),
    "human_sexuality": ("Social Sciences", "Psychology"),
    "professional_psychology": ("Social Sciences", "Psychology"),
    "public_relations": ("Social Sciences", "Communications"),
    "security_studies": ("Social Sciences", "Political Science"),
    "sociology": ("Social Sciences", "Sociology"),
    "us_foreign_policy": ("Social Sciences", "Political Science"),

    # Professional/Other
    "business_ethics": ("Professional", "Business"),
    "clinical_knowledge": ("Professional", "Medicine"),
    "college_medicine": ("Professional", "Medicine"),
    "global_facts": ("Professional", "General Knowledge"),
    "human_aging": ("Professional", "Medicine"),
    "management": ("Professional", "Business"),
    "marketing": ("Professional", "Business"),
    "medical_genetics": ("Professional", "Medicine"),
    "miscellaneous": ("Professional", "General Knowledge"),
    "nutrition": ("Professional", "Health"),
    "professional_accounting": ("Professional", "Business"),
    "professional_law": ("Professional", "Law"),
    "professional_medicine": ("Professional", "Medicine"),
    "virology": ("Professional", "Medicine"),
}

def main():
    print("=== Loading MMLU into PostgreSQL ===\n")

    # Connect to DuckDB and load MMLU from Hugging Face
    print("Connecting to Hugging Face via DuckDB...")
    duck = duckdb.connect()
    duck.execute("INSTALL httpfs; LOAD httpfs;")
    duck.execute("SET enable_http_metadata_cache=true;")

    print("Fetching MMLU test set...")
    df = duck.execute("""
        SELECT
            question,
            subject,
            choices,
            answer
        FROM read_parquet('hf://datasets/cais/mmlu/all/test-*.parquet')
    """).df()

    print(f"  Loaded {len(df):,} questions")

    # Add row IDs and expand choices
    df['question_id'] = range(1, len(df) + 1)
    df['choice_a'] = df['choices'].apply(lambda x: x[0] if len(x) > 0 else None)
    df['choice_b'] = df['choices'].apply(lambda x: x[1] if len(x) > 1 else None)
    df['choice_c'] = df['choices'].apply(lambda x: x[2] if len(x) > 2 else None)
    df['choice_d'] = df['choices'].apply(lambda x: x[3] if len(x) > 3 else None)
    df['correct_answer'] = df['answer'].apply(lambda x: chr(65 + x))  # 0->A, 1->B, etc.

    # Add category info
    df['category'] = df['subject'].apply(
        lambda x: SUBJECT_CATEGORIES.get(x, ("Other", "Other"))[0]
    )
    df['subcategory'] = df['subject'].apply(
        lambda x: SUBJECT_CATEGORIES.get(x, ("Other", "Other"))[1]
    )

    # Reorder columns
    df = df[['question_id', 'question', 'subject', 'category', 'subcategory',
             'choice_a', 'choice_b', 'choice_c', 'choice_d', 'correct_answer']]

    # Connect to PostgreSQL
    print("\nConnecting to PostgreSQL...")
    pg = psycopg2.connect("postgresql://arthursherman@localhost:5432/tpch")
    pg.autocommit = True
    cur = pg.cursor()

    # Create mmlu schema
    print("Creating mmlu schema...")
    cur.execute("CREATE SCHEMA IF NOT EXISTS mmlu;")

    # Create questions table
    print("Creating questions table...")
    cur.execute("DROP TABLE IF EXISTS mmlu.questions CASCADE;")
    cur.execute("""
        CREATE TABLE mmlu.questions (
            question_id INTEGER PRIMARY KEY,
            question TEXT NOT NULL,
            subject TEXT NOT NULL,
            category TEXT NOT NULL,
            subcategory TEXT NOT NULL,
            choice_a TEXT,
            choice_b TEXT,
            choice_c TEXT,
            choice_d TEXT,
            correct_answer CHAR(1) NOT NULL
        );
    """)

    # Clean text fields (replace tabs/newlines with spaces)
    for col in ['question', 'choice_a', 'choice_b', 'choice_c', 'choice_d']:
        df[col] = df[col].apply(lambda x: x.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ') if isinstance(x, str) else x)

    # Load data using COPY
    print("Loading data...")
    buf = StringIO()
    df.to_csv(buf, index=False, header=False, sep='\t', na_rep='\\N')
    buf.seek(0)
    cur.execute("SET search_path TO mmlu;")
    cur.copy_from(buf, 'questions', sep='\t', null='\\N')

    print(f"  {len(df):,} questions loaded")

    # Create subjects dimension table
    print("\nCreating subjects dimension table...")
    cur.execute("DROP TABLE IF EXISTS mmlu.subjects CASCADE;")
    cur.execute("""
        CREATE TABLE mmlu.subjects (
            subject TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            subcategory TEXT NOT NULL,
            question_count INTEGER NOT NULL
        );
    """)

    subject_counts = df.groupby(['subject', 'category', 'subcategory']).size().reset_index(name='count')
    buf = StringIO()
    subject_counts.to_csv(buf, index=False, header=False, sep='\t')
    buf.seek(0)
    cur.copy_from(buf, 'subjects', sep='\t')

    print(f"  {len(subject_counts)} subjects loaded")

    # Create categories dimension table
    print("Creating categories dimension table...")
    cur.execute("DROP TABLE IF EXISTS mmlu.categories CASCADE;")
    cur.execute("""
        CREATE TABLE mmlu.categories (
            category TEXT PRIMARY KEY,
            subject_count INTEGER NOT NULL,
            question_count INTEGER NOT NULL
        );
    """)

    cat_stats = df.groupby('category').agg(
        subject_count=('subject', 'nunique'),
        question_count=('question_id', 'count')
    ).reset_index()
    buf = StringIO()
    cat_stats.to_csv(buf, index=False, header=False, sep='\t')
    buf.seek(0)
    cur.copy_from(buf, 'categories', sep='\t')

    print(f"  {len(cat_stats)} categories loaded")

    # Summary
    print("\n=== Summary ===")
    cur.execute("SELECT COUNT(*) FROM mmlu.questions")
    print(f"Total questions: {cur.fetchone()[0]:,}")
    cur.execute("SELECT COUNT(*) FROM mmlu.subjects")
    print(f"Total subjects: {cur.fetchone()[0]}")
    cur.execute("SELECT COUNT(*) FROM mmlu.categories")
    print(f"Total categories: {cur.fetchone()[0]}")

    print("\nQuestions by category:")
    cur.execute("""
        SELECT category, COUNT(*) as cnt
        FROM mmlu.questions
        GROUP BY category
        ORDER BY cnt DESC
    """)
    for row in cur.fetchall():
        print(f"  {row[0]}: {row[1]:,}")

    cur.close()
    pg.close()
    print("\nDone!")

if __name__ == "__main__":
    main()
