{{ config(materialized='table') }}

with questions as (
    select * from {{ ref('fct_questions') }}
),

summary as (
    select
        subject,
        category,
        subcategory,
        difficulty_level,
        education_level,

        -- Counts
        count(*) as total_questions,

        -- Question type distribution
        sum(case when question_type = 'selection' then 1 else 0 end) as selection_questions,
        sum(case when question_type = 'definition' then 1 else 0 end) as definition_questions,
        sum(case when question_type = 'process' then 1 else 0 end) as process_questions,
        sum(case when question_type = 'reasoning' then 1 else 0 end) as reasoning_questions,
        sum(case when question_type = 'true_false' then 1 else 0 end) as true_false_questions,
        sum(case when question_type = 'statement_eval' then 1 else 0 end) as statement_questions,

        -- Complexity distribution
        sum(case when question_complexity = 'long' then 1 else 0 end) as long_questions,
        sum(case when question_complexity = 'medium' then 1 else 0 end) as medium_questions,
        sum(case when question_complexity = 'short' then 1 else 0 end) as short_questions,

        -- Answer position distribution (detect bias)
        sum(case when correct_answer = 'A' then 1 else 0 end) as answer_a_count,
        sum(case when correct_answer = 'B' then 1 else 0 end) as answer_b_count,
        sum(case when correct_answer = 'C' then 1 else 0 end) as answer_c_count,
        sum(case when correct_answer = 'D' then 1 else 0 end) as answer_d_count,

        -- Question length stats
        round(avg(question_length), 0) as avg_question_length,
        min(question_length) as min_question_length,
        max(question_length) as max_question_length

    from questions
    group by 1, 2, 3, 4, 5
)

select * from summary
