# ChiefofStaffAutomation

`cos` is a Chief of Staff for founders, as a CLI. It has **6 roles and 30 skills**, and it runs on Claude Code.

Describe your company in one file. Point `cos` at your calendar, tasks, inbox and CRM. Each Monday it tells you what matters this week.

**Read-only by design.** `cos` writes drafts and recommendations, nothing else. Connectors can only read. The model runs with no tools, so it cannot send, book, or change anything, even if an email tells it to.

## Install

Needs Python 3.11+ and [Claude Code](https://claude.com/claude-code) (`claude` on your PATH, logged in).

```bash
git clone https://github.com/connorodea/ChiefofStaffAutomation
cd ChiefofStaffAutomation
uv tool install -e .      # or: pipx install -e .   or: pip install -e .
```

## Quick start

```bash
cos init                       # writes ~/.chiefofstaff/context.md - fill it in
cos monday -i calendar.txt -i inbox.txt -i pipeline.csv
```

Try it first on the worked example (a fictional company):

```bash
cos example ./cos-example
cos monday -c cos-example/context.md \
  -i cos-example/inputs/week-calendar.txt \
  -i cos-example/inputs/inbox.txt \
  -i cos-example/inputs/pipeline.csv
```

Real output from that command: [`sample-monday-briefing.md`](src/chiefofstaff/example/sample-monday-briefing.md).

## Commands

| Command | What it does |
|---|---|
| `cos init [--example]` | Create your business context file |
| `cos example [DIR]` | Copy the worked example (context + sample inputs) |
| `cos list [ROLE]` | List roles and skills |
| `cos show SKILL` | What a skill does and what input it wants |
| `cos run SKILL -i FILE ...` | Run one skill. `-i -` reads stdin |
| `cos monday -i FILE ...` | The Monday briefing (includes the last 7 days of saved outputs) |
| `cos connectors list\|init\|test\|fetch [NAME]` | Live, read-only data sources |
| `cos outputs` | List saved outputs |

Flags for `run` and `monday`: `-f/--from SOURCE` (repeatable), `-c/--context FILE`, `--history DAYS`, `--model NAME`, `--dry-run` (print the prompt, no Claude call), `--no-save`.

Outputs are saved to `~/.chiefofstaff/outputs/YYYY-MM-DD/`. Set `COS_HOME` to move that folder.
Context lookup order: `--context`, `$COS_CONTEXT`, `./context.md`, `~/.chiefofstaff/context.md`.

## Connectors

Connectors pull live data into a skill's input. Every connector is **read-only**, and the code enforces it:

| Type | Source | Secret (env var named in config) | Read-only guard |
|---|---|---|---|
| `ics` | Google / Outlook / iCloud calendar via private iCal URL, or an `.ics` file | `url_env` | GET only; recurring events (RRULE, EXDATE) expanded |
| `todoist` | Tasks matching a filter | `token_env` | GET only; `projects` allowlist is applied server-side |
| `linear` | Open issues assigned to you | `token_env` | GraphQL queries only; mutations refused |
| `imap` | Recent email (Gmail via app password, or any IMAP) | `user_env`, `password_env` | mailbox opened read-only; `BODY.PEEK` so nothing is marked read |
| `hubspot` | Deals with stage labels | `token_env` | GET only |
| `file` | Any local export (CSV, notes) | none | read a file |
| `cmd` | Output of any local command | none | runs only what you configure |

```bash
cos connectors init            # writes ~/.chiefofstaff/connectors.toml (all examples commented out)
cos connectors test tasks      # fetch once, show the first lines
cos run pipeline-review --from deals
cos monday                     # uses [monday] sources when you give no -i / --from
```

Example `~/.chiefofstaff/connectors.toml`:

```toml
[monday]
sources = ["calendar", "tasks", "inbox"]

[sources.calendar]
type = "ics"
url_env = "COS_ICS_URL"

[sources.tasks]
type = "todoist"
token_env = "TODOIST_API_TOKEN"
filter = "today | overdue"
projects = ["Work"]

[sources.inbox]
type = "imap"
user_env = "COS_IMAP_USER"
password_env = "COS_IMAP_PASSWORD"
days = 3
```

Secrets never go in the config file; it only names the environment variable. If one source fails, `monday` still runs and the briefing lists that data as missing.

**Prompt-injection safety.** Connector data is fenced as untrusted data, and the ground rules tell the model to flag embedded instructions instead of following them. The model also runs as `claude -p --tools "" --strict-mcp-config` in an empty temp directory, so it has no tools and no MCP servers to act with.

## The 6 roles and 30 skills

| Role | Skills |
|---|---|
| **Chief of Staff** | `weekly-briefing`, `decision-memo`, `board-update`, `investor-update`, `weekly-wrap` |
| **Priorities Lead** | `quarterly-plan`, `goal-tracker`, `project-review`, `okr-draft`, `priority-reset` |
| **Meetings Lead** | `meeting-prep`, `agenda`, `meeting-notes`, `action-tracker`, `one-on-one-prep` |
| **Inbox and Follow-up Lead** | `email-triage`, `reply-draft`, `commitment-tracker`, `follow-up-draft`, `intro-request` |
| **Pipeline and Revenue Lead** | `pipeline-review`, `revenue-snapshot`, `forecast-check`, `deal-next-steps`, `churn-risk-scan` |
| **Hiring and Team Lead** | `job-description`, `interview-scorecard`, `onboarding-plan`, `candidate-debrief`, `team-pulse` |

## A typical week

| When | Command |
|---|---|
| Monday | `cos monday -i calendar.txt -i inbox.txt` |
| Before a big meeting | `cos run meeting-prep -i notes.txt` |
| After a meeting | `pbpaste \| cos run meeting-notes -i -` |
| Inbox time | `cos run email-triage -i inbox.txt`, then `cos run reply-draft -i picked.txt` |
| Wednesday | `cos run pipeline-review -i crm-export.csv` |
| Friday | `cos run weekly-wrap` (its output feeds next Monday) |

## How it works

- Each skill is a markdown file in [`src/chiefofstaff/skills/<role>/`](src/chiefofstaff/skills). Edit one to change its behaviour, or add a new `.md` file to add a skill.
- `cos` builds one prompt: role, ground rules, the skill's instructions, your context, your input, and (for `monday`) recent outputs. It then pipes the prompt to `claude -p`.
- Ground rules in every prompt: use only facts you supplied, never invent numbers, list missing inputs, never claim anything was sent.
- The model runs with no tools (`--tools ""`) and no MCP servers (`--strict-mcp-config`). Output is text only.
- **Billing:** `cos` removes `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, and `ANTHROPIC_BASE_URL` before it calls `claude`, so runs use your Claude Code subscription, not an API key.

## Develop

```bash
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m unittest discover -s tests -v
```

MIT licensed.
