with source as (
    select * from {{ source('mmlu', 'subjects') }}
),

renamed as (
    select
        subject,
        category,
        subcategory,
        question_count,

        -- Difficulty proxy based on subject
        case
            when subject like 'college_%' or subject like 'professional_%' then 'advanced'
            when subject like 'high_school_%' then 'intermediate'
            when subject like 'elementary_%' then 'basic'
            else 'varied'
        end as difficulty_level,

        -- Educational level
        case
            when subject like 'elementary_%' then 'K-8'
            when subject like 'high_school_%' then 'High School'
            when subject like 'college_%' then 'College'
            when subject like 'professional_%' then 'Professional'
            else 'General'
        end as education_level

    from source
)

select * from renamed
