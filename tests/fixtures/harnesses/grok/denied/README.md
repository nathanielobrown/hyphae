# `denied/`: a turn whose tools a policy refused

Session `fb244197-1510-459e-b9fb-109c59f18bef`, one turn, all ten steps. Redacted as
`../README.md` says. Started by a program (`grok -p`) with every tool denied.

- Four tools were refused and each files it differently: `Read` and `Glob` under `error`, `Shell`
  under `rejected`, `Write` under `writePermissionDenied`
- `Execute` ran and its script failed. It says so under `success`, with `isError` false
- Tool call ids hold a newline
