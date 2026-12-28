-- How often each tool was called and how often it failed, the busiest first: the breakdown under
-- the `tool_calls` a session's, a run's or a turn's page heads with, so it counts what they do.
-- `$source` NULL is every thread of the session, and `$turn_id` NULL every turn of the thread.
SELECT
    cut(t.name, $nav_chars) AS name,
    count(*) AS calls,
    count(*) FILTER (t.is_error) AS failures,
    -- How many tools were called in all, counted before the LIMIT bites.
    count(*) OVER () AS matched_rows
FROM live_tool_calls t
WHERE t.session_id = $session_id
  AND ($source IS NULL OR t.source = $source)
  AND ($turn_id IS NULL OR t.api_call_id IN (
        SELECT c.id FROM live_api_calls c
        WHERE c.session_id = $session_id AND c.source = $source AND c.turn_id = $turn_id
  ))
-- By the whole name, so two tools that share the head of one stay two.
GROUP BY t.name
ORDER BY calls DESC, t.name
LIMIT $breakdown_rows;
