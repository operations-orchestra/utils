## graphify

This project has a knowledge graph of its **code only** at graphify-out/, with god nodes, community structure, and cross-file relationships. Docs, data and config files (`*.md`, `*.yaml`, `*.yml`, `*.toml`, `*.json`, `*.html`, `*.txt`, `*.pdf`) are kept out by `.graphifyignore`: read those directly.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- Build the graph only with `graphify update .`, never with `/graphify .` (the LLM build, which extracts docs). With no graph yet, `graphify update .` builds it from scratch.
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.

## dev-log: a dated graph report with every session record

`dev-log/` is its own repository (operations-orchestra/dev-log on GitHub): one folder per member, one session record per file, `dev-log/<member>/YYYY-MM-DD-topic.md`.

Every time a session record is written or updated there:
1. Rebuild the graph from this directory (`operations-orchestra/`): `graphify update .` (code only, no LLM cost), whether or not docs changed. Pass `--force` if files were moved or deleted, so the graph may shrink.
2. Copy `graphify-out/GRAPH_REPORT.md` to `dev-log/<member>/YYYY-MM-DD-graph-report.md`, with the same date as the session record. If that file already exists, overwrite it with the new report.
3. Link it from the session record's "Links and evidence" section: `- graph → [YYYY-MM-DD-graph-report.md](YYYY-MM-DD-graph-report.md)`.
4. Before committing, check that the report names nothing from uncommitted or private material. `.graphifyignore` in this directory keeps `example-device/planning/`, the reports themselves and every non-code file out of the graph. Add any other private folder there.

Commit only the report. Never commit `graph.html`, `graph.json`, `cache/` or the other files in `graphify-out/` to any repository: they are regenerated on every build.

## Personal data: hard rules

- **The shift list never leaves its machine.** The shift list (roster of real names, nicknames, logins, e-mails and their roles) is itself the key from name to role. It is never committed to any repository and never sent anywhere. Only a synthetic `shiftlist.example.yaml` is tracked; the real file is read from `$ORCHESTRA_SHIFTLIST` or a git-ignored path.
- **The on-call list never leaves its machine either.** The on-call list (who is on call as an expert, by directory id, with their on-call roles) is a key from name to role like the shift list, and gets the same rule: never committed to any repository and never sent anywhere. Only the synthetic `oncall.example/` folder is tracked; the real files are read from `$ORCHESTRA_ONCALL` or a git-ignored `oncall/` folder.
- **Raw text never reaches a hosted model.** Anything not yet anonymized (record text, authors, fields) goes only to a model running on the same machine or on a server inside the experiment's network. Never to a hosted API (Claude, OpenAI, an external gateway), whatever profile is configured. The anonymizer must refuse an LLM endpoint that is not local or private.
