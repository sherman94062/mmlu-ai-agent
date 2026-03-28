# MMLU AI Agent

A conversational agent for exploring the **MMLU (Massive Multitask Language Understanding)** benchmark dataset through natural language queries.

## What is MMLU?

MMLU is a benchmark for evaluating AI language models across **57 academic subjects** spanning:
- **STEM** (19 subjects): Mathematics, Physics, Computer Science, Biology, Chemistry, Engineering
- **Humanities** (12 subjects): Philosophy, History, Law, Religion
- **Social Sciences** (12 subjects): Psychology, Economics, Political Science, Sociology
- **Professional** (14 subjects): Medicine, Law, Accounting, Business

The dataset contains **14,042 multiple-choice questions** with 4 answer choices each.

## Architecture

```
Hugging Face → load_mmlu.py → PostgreSQL → dbt → Streamlit UI
  (source)       (ETL)         (raw)      (transforms)  (agent)
```

### Data Pipeline

1. **Source**: MMLU dataset from Hugging Face (`cais/mmlu`)
2. **ETL**: Python script downloads via DuckDB and loads to PostgreSQL
3. **Raw Tables**: `mmlu.questions`, `mmlu.subjects`, `mmlu.categories`
4. **dbt Models**:
   - Staging: `stg_questions`, `stg_subjects` (views)
   - Marts: `fct_questions`, `dim_subjects`, `subject_summary` (tables)
5. **Agent**: Natural language → SQL → Results

## Setup

### Prerequisites

- Python 3.10+
- PostgreSQL
- dbt-core, dbt-postgres

### Installation

```bash
# Clone the repo
git clone https://github.com/sherman94062/mmlu-ai-agent.git
cd mmlu-ai-agent

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure dbt profile (~/.dbt/profiles.yml)
# Add mmlu_agent profile pointing to your PostgreSQL

# Load MMLU data
python load_mmlu.py

# Build dbt models
dbt build

# Run the app
streamlit run app.py
```

## Usage

### Example Questions

- "How many questions are in each category?"
- "What is the answer distribution?"
- "Show me STEM breakdown"
- "Which are the hardest subjects?"
- "Give me sample machine learning questions"

### Tabs

- **Query**: Ask natural language questions about the dataset
- **Schema**: Visual diagram of the data model
- **Pipeline**: See how data flows through the system
- **Metrics**: Explore available metrics and live statistics

## Project Structure

```
mmlu-ai-agent/
├── agent/
│   ├── introspection.py   # Read dbt artifacts
│   ├── query_generator.py # NL → SQL
│   ├── executor.py        # Run queries
│   └── lineage.py         # Data lineage
├── models/
│   ├── staging/
│   │   ├── _sources.yml
│   │   ├── stg_questions.sql
│   │   └── stg_subjects.sql
│   ├── marts/
│   │   ├── dim_subjects.sql
│   │   └── fct_questions.sql
│   └── semantic/
│       ├── _models.yml
│       ├── subject_summary.sql
│       └── metricflow_time_spine.sql
├── app.py                 # Streamlit UI
├── load_mmlu.py           # Data loader
├── dbt_project.yml
└── README.md
```

## Key Insights from MMLU

- **Largest category**: Professional (4,641 questions)
- **Largest subject**: Professional Law (1,534 questions)
- **Answer distribution**: Roughly even (25% each for A, B, C, D)
- **Question types**: Selection ("Which..."), Definition ("What is..."), Reasoning ("Why...")

## License

MIT
