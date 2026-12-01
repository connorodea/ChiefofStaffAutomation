# ChiefofStaffAutomation

`cos` is a Chief of Staff for founders, as a CLI. It has **6 roles and 30 skills**, and it runs on Claude Code.

Write your business context once. Run the Monday briefing. See what needs your attention this week.

**You stay in control.** `cos` only writes drafts and recommendations. It never sends an email, books a meeting, or changes anything. You make every decision and send every message yourself.

## Install

Needs Python 3.10+ and [Claude Code](https://claude.com/claude-code) (`claude` on your PATH, logged in).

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
| `cos outputs` | List saved outputs |

Flags for `run` and `monday`: `-c/--context FILE`, `--history DAYS`, `--model NAME`, `--dry-run` (print the prompt, no Claude call), `--no-save`.

Outputs are saved to `~/.chiefofstaff/outputs/YYYY-MM-DD/`. Set `COS_HOME` to move that folder.
Context lookup order: `--context`, `$COS_CONTEXT`, `./context.md`, `~/.chiefofstaff/context.md`.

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
- **Billing:** `cos` removes `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, and `ANTHROPIC_BASE_URL` before it calls `claude`, so runs use your Claude Code subscription, not an API key.

## Develop

```bash
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m unittest discover -s tests -v
```

MIT licensed.
