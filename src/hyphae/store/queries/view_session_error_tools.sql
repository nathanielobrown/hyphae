-- How many times each tool failed in one session, the busiest first: the breakdown above the
-- viewer's errors page (`view/pages/errors/`), whose every entry narrows `view_session_errors`.
-- Counted over the whole session and every thread, never over the rows the page shows: the list
-- stops at a cap, and a count that stopped with it would name the wrong tool as the busiest.
SELECT
    cut(t.name, $nav_chars) AS name,
    count(*) AS failures,
    -- How many tools failed in all, counted before the LIMIT bites.
    count(*) OVER () AS matched_rows
FROM live_tool_calls t
WHERE t.session_id = $session_id
  AND t.is_error
-- By the whole name, so two tools that share the head of one stay two.
GROUP BY t.name
ORDER BY failures DESC, t.name
LIMIT $error_tools;
