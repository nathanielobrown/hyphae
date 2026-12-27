# API call fields

The fields of an `assistant` record that describe one model reply: its model, its tokens and how it was made, and the recording that proves each one.

One reply is written as several records that share a `message.id` and repeat its `usage`, so count tokens per reply and not per record. [Reading transcript records](transcript-reading.md) has the rule.

The table is generated the same way as those in [the telemetry schema](schema.md), and follows the same rule: every claim cites a recording.

## Replies, models, and tokens

<!-- aigarden:cog sh "uv run python -m tools.gen_schema api" -->
| Field | Records | Meaning | Evidence |
| --- | --- | --- | --- |
| `message.id` | `assistant` | The API reply id, and the key for merging records. One reply can span several records, one per content block; counting lines triples the API-call count | `tests/fixtures/spine/`, CC 2.1.221 — eight records for two replies |
| `message.type` | `assistant` | The API envelope's own kind: `message` on every fixture reply | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.model` | `assistant` | The model that answered. `<synthetic>` marks Claude Code's placeholder for an interrupt or a cancelled request: of about 290,000 corpus assistant records, 205 are synthetic, all reporting zero tokens and omitting `usage.inference_geo` (scanned 2026-08-07) | `tests/fixtures/spine/`, CC 2.1.201 — holds a `<synthetic>` reply |
| `message.stop_reason` | `assistant` | Why generation stopped, such as `tool_use` or `end_turn`. Null when the record was written before the reply finished | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.stop_sequence` | `assistant` | The stop sequence that ended generation. Null on every fixture reply but one, which carries an empty string, so a real sequence is unrecorded | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.stop_details` | `assistant` | More about why generation stopped, beside `stop_reason`. Null on every fixture reply, so its interior is unrecorded as well as undeclared | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.container` | `assistant` | The container a code-execution reply ran in. Recorded once, as null, so its shape is unrecorded | `tests/fixtures/spine/`, CC 2.1.201 |
| `message.context_management` | `assistant` | What context management did to the request, as an `applied_edits` list. Nothing has opened it, so its interior is undeclared | `tests/fixtures/parallel_tools/`, CC 2.1.211 |
| `message.diagnostics` | `assistant` | Why the prompt cache missed, when it did: a `cache_miss_reason` naming the cause and what it cost. Null when the cache hit. Nothing has opened it | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage` | `assistant` | Token usage for the whole reply. Every record sharing a `message.id` repeats the totals, so summing records multiplies usage by the number of chunks | `tests/fixtures/spine/`, CC 2.1.221 — five identical copies under one id |
| `message.usage.input_tokens` | `assistant` | Tokens sent that neither hit nor filled the cache | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.output_tokens` | `assistant` | Tokens the model generated. Where `stop_reason` is null the record was written before the reply finished, and holds the count so far: about 36,000 subagent replies from June to October 2026 (scanned 2026-12-22) | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.cache_read_input_tokens` | `assistant` | Tokens served from the cache | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.cache_creation_input_tokens` | `assistant` | Tokens written to the cache. It should equal the sum of the two `cache_creation` splits, but 53 of about 290,000 mycelia assistant records disagree, and cost uses the split (scanned 2026-08-07) | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.cache_creation` | `assistant` | Cache-creation tokens split by TTL. Every assistant record in the mycelia corpus has this object, so the absent shape remains unrecorded (scanned 2026-08-07) | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.cache_creation.ephemeral_5m_input_tokens` | `assistant` | Tokens written to the five-minute cache | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.cache_creation.ephemeral_1h_input_tokens` | `assistant` | Tokens written to the one-hour cache | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.output_tokens_details` | `assistant` | How the generated tokens break down. Claude Code added it late: the first recorded one is from `2.1.259` | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `message.usage.output_tokens_details.thinking_tokens` | `assistant` | How many of `output_tokens` the model spent thinking: a share of that total and not an addition to it. 3 of the 51,750 assistant records on disk with one report more than their `output_tokens` | `tests/fixtures/model_calls/`, CC 2.1.355 |
| `message.usage.server_tool_use` | `assistant` | How many server-side tool requests the reply made, by kind. Zero on every fixture reply, `server_tools/` included, so a non-zero count is unrecorded | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.service_tier` | `assistant` | The API service tier the reply was served on | `tests/fixtures/spine/`, CC 2.1.221 — `standard` wherever the fixtures leave it unredacted |
| `message.usage.speed` | `assistant` | The speed tier the reply was served at. Absent from 30 of the 108 fixture replies, across versions that carry it elsewhere, so its absence is not a version fact | `tests/fixtures/spine/`, CC 2.1.221 — `standard` wherever the fixtures leave it unredacted |
| `message.usage.inference_geo` | `assistant` | Where inference ran, or `not_available`. The one `<synthetic>` reply — Claude Code's own placeholder rather than a model answer — nulls it, along with `service_tier`, `speed` and `iterations` | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.iterations` | `assistant` | Token counts for each pass a reply took, in this object's own shape. Cost uses the totals above, and nothing has opened these, so their interior is undeclared | `tests/fixtures/spine/`, CC 2.1.221 |
| `message.usage.fallback_credit` | `assistant` | Null on all 22,231 records carrying it, so its shape is unrecorded | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `message.input_transformations` | `assistant` | What the API changed in the request before the model read it. The one kind recorded is `thinking_dropped`, naming the block and a `reason`, on 4,686 of 47,463 records | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `message.safeguard_results` | `assistant` | What the API's own safeguards said of the reply's tool calls. Three records carry it, each finding nothing | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `attributionSkill` | `assistant` | The skill loaded when the reply returned. Absent when none was loaded | `tests/fixtures/spine/`, CC 2.1.221 |
| `attributionAgent` | `assistant` | The agent the reply is attributed to, beside `attributionSkill`. Redacted in the fixtures, so no value is recorded | `tests/fixtures/spine/`, CC 2.1.221 |
| `advisorModel` | `assistant` | The model behind a server-side advisor call. Only `server_tools/` records one, which is also the only fixture holding a `server_tool_use` block | `tests/fixtures/server_tools/`, CC 2.1.201 |
| `effort` | `assistant` | The reasoning-effort setting as an opaque string, such as `"high"` | `tests/fixtures/spine/`, CC 2.1.221 |
| `requestId` | `assistant` | The API request id the reply came back on | `tests/fixtures/spine/`, CC 2.1.221 |
| `isApiErrorMessage` | `assistant` | The reply is Claude Code's own report of an API error rather than the model's. It is false on the other `<synthetic>` reply, the `No response requested.` that fills an unanswered prompt when a session is reopened | `tests/fixtures/spine/`, CC 2.1.201 — false; corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — true |
| `error` | `assistant` | What failed, when the reply is Claude Code's error report. Every one of the 222 corpus records carrying it also says `isApiErrorMessage`, and the values are `rate_limit`, `server_error`, `oauth_org_not_allowed`, `authentication_failed` and `model_not_found` | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `errorDetails` | `assistant` | More about that failure, as a free string. Six corpus records carry it, each beside an `error` | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `apiErrorStatus` | `assistant` | The HTTP status behind the failure. The 181 corpus records carrying one say 429, 403, 529, 404 or 500 | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `apiBlockIndex` | `assistant` | Which block of the reply this record holds, counting from zero within the API message. Claude Code added it late: 220 corpus records over 90 message ids, all written by `2.1.259`, running 0 to 5 | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 — only `2.1.259` writes it |
| `attributionMcpServer` | `assistant` | The MCP server the reply is attributed to, beside `attributionSkill`. Always written with `attributionMcpTool`: 4,732 corpus records in 27 sessions carry both and none carries one alone | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `attributionMcpTool` | `assistant` | The tool on that server, beside `attributionMcpServer` | corpus scan: the canonical store, 705,431 records in 630 sessions, scanned 2026-09-04 |
| `madeBy` | `assistant` | What wrote the reply: `model`, or `other` on the 5 that are Claude Code's own error reports | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `requestedModel` | `assistant` | The model the request asked for. It equals `message.model` on all 20,394 records carrying it, so nothing reads it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `perTurnEffort` | `assistant` | The effort set for this turn alone. Every non-null value equals `effort`, so nothing reads it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `promptCacheRequested` | `assistant` | The cache lifetime the request asked for, `1h` or `5m`. What was written is in `message.usage.cache_creation` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `thinkingDurationMs` | `assistant` | How long the model spent on this record's `thinking` block, in milliseconds. Written on that block's record alone, so a reply's thinking time is the sum over its records | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `thinkingDisplay` | `assistant` | How the thinking text was returned, beside `thinkingDurationMs`. Every value is `summarized`, so the `thinking` text is a summary and not the reasoning itself | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `toolInputStreamMs` | `assistant` | How long the model spent writing this record's `tool_use` arguments, in milliseconds | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `wireToolInputs` | `assistant` | The arguments as the model wrote them, by call id. The block's own `input` is what ran: 12,484 Bash commands lost a leading `cd <cwd> &&` between the two, and 13,334 of 38,595 calls differ somehow. Read this before claiming what a model typed | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `wireIngestContext` | `assistant` | The working directory each call's arguments were read against, by call id | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `requestRef` | `assistant` | The `id` of the `api-request` the reply answers, repeated on each of the reply's records. `requestId` is the API's own | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `requestSessionId` | `assistant` | A session id on 154 records of 2 sessions. What it adds to `sessionId` is unestablished | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `serverClassifierRequest` | `assistant` | The uuid of a request to the permission classifier. `serverClassifierContext.request` on a `user` record repeats it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `staysIfReplyIsCut` | `assistant` | Recorded only as true, on 143 records. What it changes is unestablished | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `apiError` | `assistant` | The cause behind `error`, more finely: `usage_limit_reached` or `consent_unanswered` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `apiErrorType` | `assistant` | The API's own name for the failure, such as `rate_limit_error` | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `apiErrorParams` | `assistant` | What the API sent with the failure, as a `rate_limit_info`. Nothing has opened it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `quotaLimits` | `assistant` | The account's limits when the failure came: which window ran out and when it resets. Nothing has opened it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `failedResponseHadNoToolCall` | `assistant` | The failed reply had asked for no tool. Recorded only as true, on the 7 error reports | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `id` | `api-request` | The request's uuid. `requestRef` on each of the reply's `assistant` records repeats it | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `querySource` | `api-request` | What sent it: `repl_main_thread`, `sdk`, or `agent:` and the agent type | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `params` | `api-request` | The request without its messages: the model, the betas, `max_tokens` and the thinking and effort settings | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `shapeHash` | `api-request` | The `api-request-shape` it is built on: the system prompt and tools | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `base` | `api-request` | The earlier request whose messages it extends. Absent on 555 of 9,491, each a thread starting over | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `keep` | `api-request` | How many messages it takes from `base`. 0 when it has none | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `tail` | `api-request` | The messages it adds after those, each the hash of an `api-request-blob` | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `cacheControl` | `api-request` | Where the prompt cache was told to break, as a `path` into the body and a `value` | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `thread` | `api-request` | `create`, or `continue` and the reply id it follows. Absent from 881 of 9,491 | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `echoWireToolInputs` | `api-request` | The request asked for each tool's arguments as the model wrote them, which `wireToolInputs` holds | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `requestDigest` | `api-request` | A hash of the whole body | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `account` | `api-request` | The account it was billed to, on 896 of 9,491. Identifying, so nothing should read it | corpus scan: every session on disk, 320,368 records in 243 sessions, scanned 2026-12-22 |
| `totalCostUSD` | `cost-state` | The session's cost in dollars | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `hasUnknownModelCost` | `cost-state` | A model answered that Claude Code had no price for, so `totalCostUSD` is short. True on 6 of 377 | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `modelUsage` | `cost-state` | The same total by model: its tokens of each kind and its `costUSD` | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `totalAPIDuration` | `cost-state` | Milliseconds spent waiting on the API, retries included. Requests that overlapped each count in full | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `totalAPIDurationWithoutRetries` | `cost-state` | The same without the attempts that failed | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `totalToolDuration` | `cost-state` | Milliseconds spent running tools | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `totalDuration` | `cost-state` | Milliseconds the session was open | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `startTime` | `cost-state` | When the session began, in milliseconds since the epoch | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `totalLinesAdded` | `cost-state` | Lines the session's edits added | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
| `totalLinesRemoved` | `cost-state` | Lines the session's edits removed | `tests/extract/fixtures/interrupted/`, CC 2.1.346 |
<!-- aigarden:end -->
