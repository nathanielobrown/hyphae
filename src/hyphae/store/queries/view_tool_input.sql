-- What one tool call was asked, whole. A per-value query: the unit *is* the value, so the
-- column is selected untruncated and exactly one row comes back. The tool's page shows the
-- head and links here for the rest.
SELECT
    t.input AS value,
    -- The tool, which says how some of its arguments were written: a `Bash` command is shell.
    t.name AS tool_name,
    -- And the arguments apart, through the macro the pane's own preview came through. The
    -- input's length stands for every bound: nothing inside a value is longer than the value.
    tool_arguments(t.input, length(t.input), length(t.input), length(t.input)) AS arguments
FROM live_tool_calls t
WHERE t.session_id = $session_id AND t.source = $source AND t.id = $tool_call_id;
