-- What each model was paid, the dearest first: the breakdown under the cost a session's, a run's
-- or a turn's page heads with, so it sums what they do.
-- `$source` NULL is every thread of the session, and `$turn_id` NULL every turn of the thread. A
-- compaction's summary belongs to its thread and to no turn, so only a whole thread counts one.
WITH spent AS (
    -- NULL where a harness billed a summary without naming what wrote it.
    SELECT cut(c.model, $nav_chars) AS paid, c.cost_usd, 1 AS api_calls
    FROM live_api_calls c
    WHERE c.session_id = $session_id
      AND ($source IS NULL OR c.source = $source)
      AND ($turn_id IS NULL OR c.turn_id = $turn_id)
      -- Claude Code's own placeholder reply, which no model wrote.
      AND NOT c.synthetic
    UNION ALL
    SELECT cut(k.model, $nav_chars), k.cost_usd, 0
    FROM live_compactions k
    WHERE k.session_id = $session_id
      AND ($source IS NULL OR k.source = $source)
      AND $turn_id IS NULL
      -- NULL where nobody recorded the request, which is spending nobody can count.
      AND k.input_tokens IS NOT NULL
)
SELECT
    s.paid AS model,
    sum(s.api_calls)::INTEGER AS api_calls,
    -- NULL where our price table priced none of the model's requests.
    round(sum(s.cost_usd), 4) AS cost_usd,
    (count(*) FILTER (s.cost_usd IS NULL))::INTEGER AS unpriced_api_calls,
    -- How many models were paid in all, counted before the LIMIT bites.
    count(*) OVER () AS matched_rows
FROM spent s
GROUP BY s.paid
ORDER BY cost_usd DESC NULLS LAST, api_calls DESC, s.paid
LIMIT $breakdown_rows;
