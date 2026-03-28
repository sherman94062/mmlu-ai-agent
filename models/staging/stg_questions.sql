with source as (
    select * from {{ source('mmlu', 'questions') }}
),

renamed as (
    select
        question_id,
        question as question_text,
        subject,
        category,
        subcategory,
        choice_a,
        choice_b,
        choice_c,
        choice_d,
        correct_answer,

        -- Derived fields
        length(question) as question_length,
        case
            when question like '%which%' or question like '%Which%' then 'selection'
            when question like '%what%' or question like '%What%' then 'definition'
            when question like '%how%' or question like '%How%' then 'process'
            when question like '%why%' or question like '%Why%' then 'reasoning'
            when question like '%when%' or question like '%When%' then 'temporal'
            when question like '%where%' or question like '%Where%' then 'location'
            when question like '%True%' or question like '%False%' then 'true_false'
            when question like '%Statement%' then 'statement_eval'
            else 'other'
        end as question_type

    from source
)

select * from renamed
