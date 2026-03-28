{{ config(materialized='table') }}

with questions as (
    select * from {{ ref('stg_questions') }}
),

subjects as (
    select * from {{ ref('dim_subjects') }}
),

enriched as (
    select
        q.question_id,
        q.question_text,
        q.subject,
        q.category,
        q.subcategory,
        q.choice_a,
        q.choice_b,
        q.choice_c,
        q.choice_d,
        q.correct_answer,
        q.question_length,
        q.question_type,

        -- Subject dimensions
        s.difficulty_level,
        s.education_level,
        s.subject_size,
        s.rank_in_category as subject_rank_in_category,

        -- Answer position analysis (is correct answer typically A, B, C, or D?)
        case q.correct_answer
            when 'A' then 1
            when 'B' then 2
            when 'C' then 3
            when 'D' then 4
        end as correct_answer_position,

        -- Complexity indicators
        case
            when q.question_length > 500 then 'long'
            when q.question_length > 200 then 'medium'
            else 'short'
        end as question_complexity,

        -- For aggregation convenience
        1 as question_count,

        -- Synthetic date for MetricFlow (static dataset)
        '2024-01-01'::date as metric_date

    from questions q
    left join subjects s on q.subject = s.subject
)

select * from enriched
