-- The dearest api calls of one thread, or of one turn of it: what the breakdown on a run's or a
-- turn's page ranks (`view/pages/node/breakdown.py`).
-- `$turn_id` NULL is the whole thread rather than its unattributed calls, which is where this
-- parts from `view_nav_tree_calls`: a ranking is about everything the headline above it counts.
-- The columns are that query's, so a call is titled here as it is in the NavTree.
WITH ranked AS (
    SELECT
        c.id,
        -- How many calls cost anything, counted before the LIMIT bites.
        count(*) OVER () AS matched_rows
    FROM live_api_calls c
    WHERE c.session_id = $session_id
      AND c.source = $source
      AND ($turn_id IS NULL OR c.turn_id = $turn_id)
      -- A call that cost nothing and one no price table answers for have no place in a ranking.
      AND c.cost_usd > 0
    ORDER BY c.cost_usd DESC, c."index"
    LIMIT $breakdown_rows
)
SELECT
    r.id AS api_call_id,
    cut(c.text, $nav_chars) AS text,
    cut(c.model, $nav_chars) AS model,
    (
        SELECT {
            'first': min_by({
                'name': t.name,
                'fields': tool_fields(t.input, s.project_dir, ad.agent_type, $nav_chars)
            }, t."index"),
            'names': list(t.name ORDER BY t."index")
        }
        FROM live_tool_calls t
        LEFT JOIN sessions s ON s.id = t.session_id
        LEFT JOIN live_agent_runs ad
            ON ad.session_id = t.session_id AND ad.id = tool_asked(t.input, 'to', $nav_chars)
        WHERE t.session_id = c.session_id AND t.source = c.source AND t.api_call_id = c.id
    ) AS tools,
    round(c.cost_usd, 4) AS cost_usd,
    0 AS unpriced_api_calls,
    r.matched_rows
FROM ranked r
JOIN live_api_calls c ON c.session_id = $session_id AND c.source = $source AND c.id = r.id
ORDER BY c.cost_usd DESC, c."index";
