select s.swap_id
from {{ ref('stg_swaps') }} as s
left join {{ ref('mart_swaps') }} as m using (swap_id)
where m.swap_id is null
   or m.swap_grade >= m.grade
   or m.swap_score >= m.score
   or m.swap_category <> m.category
