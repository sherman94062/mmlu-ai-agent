{{ config(materialized='table') }}

with subjects as (
    select * from {{ ref('stg_subjects') }}
),

-- Calculate subject statistics
subject_stats as (
    select
        s.subject,
        s.category,
        s.subcategory,
        s.question_count,
        s.difficulty_level,
        s.education_level,

        -- Relative size within category
        round(
            s.question_count::numeric /
            sum(s.question_count) over (partition by s.category) * 100,
            2
        ) as pct_of_category,

        -- Rank within category by question count
        row_number() over (
            partition by s.category
            order by s.question_count desc
        ) as rank_in_category

    from subjects s
)

select
    subject,
    category,
    subcategory,
    question_count,
    difficulty_level,
    education_level,
    pct_of_category,
    rank_in_category,

    -- Size classification
    case
        when question_count >= 500 then 'large'
        when question_count >= 200 then 'medium'
        else 'small'
    end as subject_size

from subject_stats
