"""Read-only connectors that pull live data into a skill's INPUT.

Every connector only reads. Writes are blocked in code, not by convention:
HTTP connectors issue GET requests only (Linear uses a GraphQL POST, but any
query containing a mutation is refused), and IMAP opens the mailbox read-only
and fetches with BODY.PEEK so messages are not even marked as read.

Secrets never live in the config file. The config names an environment
variable (for example token_env = "TODOIST_API_TOKEN") and the value is read
from the environment at fetch time.
"""
from __future__ import annotations

import datetime as dt
import email
import email.policy
import imaplib
import json
import os
import re
import shlex
import subprocess
import tomllib
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

DEFAULT_MAX_ITEMS = 50
DEFAULT_MAX_CHARS = 1500


class ConnectorError(Exception):
    pass


FetchFn = Callable[[dict], str]
REGISTRY: dict[str, tuple[FetchFn, str]] = {}


def connector(kind: str, summary: str):
    def wrap(fn: FetchFn) -> FetchFn:
        REGISTRY[kind] = (fn, summary)
        return fn

    return wrap


# --- config ----------------------------------------------------------------

def config_path(home: Path) -> Path:
    return home / "connectors.toml"


def load_config(home: Path) -> dict:
    path = config_path(home)
    if not path.is_file():
        return {"sources": {}}
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise ConnectorError(f"{path}: {e}") from e
    data.setdefault("sources", {})
    return data


def fetch_source(name: str, cfg: dict) -> str:
    sources = cfg.get("sources", {})
    if name not in sources:
        known = ", ".join(sorted(sources)) or "none configured"
        raise ConnectorError(f"Unknown source '{name}' (configured: {known}). See `cos connectors list`.")
    opts = dict(sources[name])
    kind = opts.get("type")
    if kind not in REGISTRY:
        raise ConnectorError(f"Source '{name}' has unknown type '{kind}'. Types: {', '.join(sorted(REGISTRY))}")
    return REGISTRY[kind][0](opts).strip() or "(no items)"


# --- helpers ---------------------------------------------------------------

def _secret(opts: dict, key: str, default_env: str) -> str:
    env = opts.get(key, default_env)
    value = os.environ.get(env, "")
    if not value:
        raise ConnectorError(f"Environment variable {env} is not set.")
    return value


def _clip(text: str, opts: dict) -> str:
    limit = int(opts.get("max_chars", DEFAULT_MAX_CHARS))
    text = " ".join(text.split()) if opts.get("collapse", True) else text
    return text if len(text) <= limit else text[:limit] + " [...]"


def _max_items(opts: dict) -> int:
    return int(opts.get("max_items", DEFAULT_MAX_ITEMS))


def _http_json(url: str, headers: dict, data: dict | None = None, timeout: int = 30):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json", **headers})
    if body is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise ConnectorError(f"HTTP {e.code} from {urllib.parse.urlsplit(url).netloc}") from e
    except urllib.error.URLError as e:
        raise ConnectorError(f"Cannot reach {urllib.parse.urlsplit(url).netloc}: {e.reason}") from e


def _name_ok(name: str, opts: dict) -> bool:
    """Allowlist (`projects`) wins; otherwise apply `exclude_projects`. Case-insensitive."""
    name = (name or "").lower()
    allow = [p.lower() for p in opts.get("projects", [])]
    deny = [p.lower() for p in opts.get("exclude_projects", [])]
    if allow:
        return name in allow
    return not any(d in name for d in deny)


# --- file / cmd ------------------------------------------------------------

@connector("file", "Read a local file (CRM export, notes, CSV).")
def fetch_file(opts: dict) -> str:
    path = Path(str(opts.get("path", ""))).expanduser()
    if not path.is_file():
        raise ConnectorError(f"File not found: {path}")
    return path.read_text()


@connector("cmd", "Run a local command and use its output (e.g. a calendar CLI).")
def fetch_cmd(opts: dict) -> str:
    command = opts.get("command")
    if not command:
        raise ConnectorError("cmd source needs `command`.")
    argv = command if isinstance(command, list) else shlex.split(command)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=int(opts.get("timeout", 60)))
    except FileNotFoundError as e:
        raise ConnectorError(f"Command not found: {argv[0]}") from e
    except subprocess.TimeoutExpired as e:
        raise ConnectorError(f"Command timed out: {argv[0]}") from e
    if proc.returncode != 0:
        raise ConnectorError(f"`{argv[0]}` exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    return proc.stdout


# --- Todoist ---------------------------------------------------------------

TODOIST_API = "https://api.todoist.com/api/v1"


def _todoist_pages(path: str, token: str, params: dict | None = None):
    params = dict(params or {})
    while True:
        url = f"{TODOIST_API}/{path}?{urllib.parse.urlencode(params)}"
        page = _http_json(url, {"Authorization": f"Bearer {token}"})
        yield from page.get("results", [])
        cursor = page.get("next_cursor")
        if not cursor:
            return
        params["cursor"] = cursor


@connector("todoist", "Todoist tasks matching a filter (default: today | overdue).")
def fetch_todoist(opts: dict) -> str:
    token = _secret(opts, "token_env", "TODOIST_API_TOKEN")
    query = opts.get("filter", "today | overdue")
    allow = opts.get("projects", [])
    if allow:
        # Scope on the server, so tasks from other projects are never downloaded.
        scope = " | ".join("#" + re.sub(r"([&|!()#@,])", r"\\\1", p) for p in allow)
        query = f"({query}) & ({scope})"
        projects: dict = {}
    else:
        projects = {p["id"]: p["name"] for p in _todoist_pages("projects", token)}
    lines = []
    for t in _todoist_pages("tasks/filter", token, {"query": query}):
        pid = t.get("project_id")
        if pid not in projects:
            url = f"{TODOIST_API}/projects/{urllib.parse.quote(str(pid))}"
            projects[pid] = _http_json(url, {"Authorization": f"Bearer {token}"}).get("name", "?")
        project = projects[pid]
        if not _name_ok(project, opts):
            continue
        due = (t.get("due") or {}).get("date", "no date")
        prio = f"p{5 - int(t.get('priority', 1))}"
        lines.append(f"- [{prio}] {_clip(t.get('content', ''), opts)} | due {due} | {project}")
        if len(lines) >= _max_items(opts):
            break
    return f"Todoist filter: {query}\n" + "\n".join(lines)


# --- Linear ----------------------------------------------------------------

LINEAR_API = "https://api.linear.app/graphql"
LINEAR_QUERY = """
query($first: Int!) {
  viewer {
    assignedIssues(first: $first, orderBy: updatedAt,
                   filter: { state: { type: { nin: ["completed", "canceled"] } } }) {
      nodes { identifier title priorityLabel dueDate url
              state { name } team { key } project { name } }
    }
  }
}"""


def linear_query(token: str, query: str, variables: dict) -> dict:
    if "mutation" in query.lower():
        raise ConnectorError("Linear connector is read-only; mutations are refused.")
    data = _http_json(LINEAR_API, {"Authorization": token}, {"query": query, "variables": variables})
    if data.get("errors"):
        raise ConnectorError(f"Linear: {data['errors'][0].get('message', 'error')}")
    return data["data"]


@connector("linear", "Open Linear issues assigned to you.")
def fetch_linear(opts: dict) -> str:
    token = _secret(opts, "token_env", "LINEAR_API_KEY")
    data = linear_query(token, LINEAR_QUERY, {"first": min(_max_items(opts), 100)})
    teams = {t.lower() for t in opts.get("teams", [])}
    lines = []
    for i in data["viewer"]["assignedIssues"]["nodes"]:
        team = (i.get("team") or {}).get("key", "")
        if teams and team.lower() not in teams:
            continue
        project = (i.get("project") or {}).get("name", "")
        if not _name_ok(project, opts):
            continue
        lines.append(
            f"- {i['identifier']} [{i['state']['name']}, {i.get('priorityLabel') or 'No priority'}] "
            f"{_clip(i['title'], opts)} | due {i.get('dueDate') or 'no date'} | {project or team}"
        )
    return "Linear issues assigned to me (open)\n" + "\n".join(lines)


# --- HubSpot ---------------------------------------------------------------

HUBSPOT_API = "https://api.hubapi.com"
HUBSPOT_PROPS = "dealname,amount,dealstage,closedate,hs_lastmodifieddate,hs_next_step,pipeline"


@connector("hubspot", "HubSpot deals as a pipeline table.")
def fetch_hubspot(opts: dict) -> str:
    token = _secret(opts, "token_env", "HUBSPOT_TOKEN")
    headers = {"Authorization": f"Bearer {token}"}
    stages = {}
    for pipe in _http_json(f"{HUBSPOT_API}/crm/v3/pipelines/deals", headers).get("results", []):
        for s in pipe.get("stages", []):
            stages[s["id"]] = s["label"]
    rows, after = [], None
    while len(rows) < _max_items(opts):
        params = {"limit": 100, "properties": HUBSPOT_PROPS, "archived": "false"}
        if after:
            params["after"] = after
        page = _http_json(f"{HUBSPOT_API}/crm/v3/objects/deals?{urllib.parse.urlencode(params)}", headers)
        for d in page.get("results", []):
            p = d.get("properties", {})
            rows.append([
                p.get("dealname") or "", stages.get(p.get("dealstage"), p.get("dealstage") or ""),
                p.get("amount") or "", (p.get("closedate") or "")[:10],
                (p.get("hs_lastmodifieddate") or "")[:10], p.get("hs_next_step") or "",
            ])
        after = (page.get("paging") or {}).get("next", {}).get("after")
        if not after:
            break
    rows = rows[: _max_items(opts)]
    out = ["deal,stage,amount,close_date,last_modified,next_step"]
    out += [",".join(f'"{c}"' if "," in str(c) else str(c) for c in r) for r in rows]
    return "\n".join(out)


# --- IMAP (Gmail with an app password, or any IMAP server) ------------------

def _plain_body(msg: email.message.EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    text = part.get_content()
    if part.get_content_type() == "text/html":

        text = re.sub(r"<[^>]+>", " ", text)
    return text


@connector("imap", "Recent emails over IMAP, read-only (Gmail: use an app password).")
def fetch_imap(opts: dict) -> str:
    host = opts.get("host", "imap.gmail.com")
    user = _secret(opts, "user_env", "COS_IMAP_USER")
    password = _secret(opts, "password_env", "COS_IMAP_PASSWORD")
    days = int(opts.get("days", 3))
    since = (dt.date.today() - dt.timedelta(days=days)).strftime("%d-%b-%Y")
    criteria = opts.get("search", f"SINCE {since}")
    try:
        conn = imaplib.IMAP4_SSL(host, int(opts.get("port", 993)))
    except OSError as e:
        raise ConnectorError(f"Cannot connect to {host}: {e}") from e
    try:
        conn.login(user, password)
        conn.select(opts.get("mailbox", "INBOX"), readonly=True)
        _, data = conn.search(None, *criteria.split())
        ids = data[0].split()[-_max_items(opts):][::-1]
        out = []
        for msg_id in ids:
            _, parts = conn.fetch(msg_id, "(BODY.PEEK[])")
            raw = next((p[1] for p in parts if isinstance(p, tuple)), b"")
            msg = email.message_from_bytes(raw, policy=email.policy.default)
            out.append(
                f"From: {msg.get('From', '')}\nDate: {msg.get('Date', '')}\nSubject: {msg.get('Subject', '')}\n"
                f"{_clip(_plain_body(msg), opts)}"
            )
        return f"{len(out)} emails ({criteria})\n\n" + "\n\n---\n\n".join(out)
    except imaplib.IMAP4.error as e:
        raise ConnectorError(f"IMAP error: {e}") from e
    finally:
        try:
            conn.logout()
        except Exception:
            pass


# --- ICS calendar ------------------------------------------------------------

def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _parse_dt(value: str) -> tuple[dt.datetime, bool]:
    """Return (naive local datetime, all_day). TZID is ignored; UTC 'Z' is converted to local."""
    value = value.strip()
    if len(value) == 8:
        return dt.datetime.strptime(value, "%Y%m%d"), True
    if value.endswith("Z"):
        utc = dt.datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
        return utc.astimezone().replace(tzinfo=None), False
    return dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S"), False


def _parse_events(text: str) -> list[dict]:
    events, cur = [], None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {"exdates": set()}
        elif line == "END:VEVENT" and cur is not None:
            if "start" in cur:
                events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            head, value = line.split(":", 1)
            key = head.split(";", 1)[0].upper()
            if key == "DTSTART":
                cur["start"], cur["all_day"] = _parse_dt(value)
            elif key == "DTEND":
                cur["end"], _ = _parse_dt(value)
            elif key == "SUMMARY":
                cur["summary"] = value.replace("\\,", ",").replace("\\n", " ")
            elif key == "LOCATION":
                cur["location"] = value.replace("\\,", ",")
            elif key == "RRULE":
                cur["rrule"] = dict(p.split("=", 1) for p in value.split(";") if "=" in p)
            elif key == "EXDATE":
                for v in value.split(","):
                    cur["exdates"].add(_parse_dt(v)[0])
    return events


_WEEKDAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def _occurrences(ev: dict, window_start: dt.datetime, window_end: dt.datetime):
    """Expand one event into start times inside [window_start, window_end).

    Supports FREQ=DAILY/WEEKLY/MONTHLY/YEARLY with INTERVAL, COUNT, UNTIL and
    weekly BYDAY. Without this, every recurring meeting would be dropped,
    because its DTSTART is usually long before the window.
    """
    start: dt.datetime = ev["start"]
    rule = ev.get("rrule")
    if not rule:
        if window_start <= start < window_end:
            yield start
        return
    freq = rule.get("FREQ", "")
    interval = int(rule.get("INTERVAL", 1))
    count = int(rule["COUNT"]) if "COUNT" in rule else None
    until = _parse_dt(rule["UNTIL"])[0] if "UNTIL" in rule else None
    byday = [_WEEKDAYS.index(d[-2:]) for d in rule.get("BYDAY", "").split(",") if d[-2:] in _WEEKDAYS]

    def candidates():
        if freq == "DAILY":
            k = 0
            while True:
                yield start + dt.timedelta(days=k * interval)
                k += 1
        elif freq == "WEEKLY":
            days = sorted(byday) or [start.weekday()]
            week0 = start - dt.timedelta(days=start.weekday())
            k = 0
            while True:
                week = week0 + dt.timedelta(weeks=k * interval)
                for d in days:
                    occ = week + dt.timedelta(days=d)
                    if occ >= start:
                        yield occ
                k += 1
        elif freq in ("MONTHLY", "YEARLY"):
            step = interval if freq == "MONTHLY" else 12 * interval
            k = 0
            while True:
                m = start.month - 1 + k * step
                y, m = start.year + m // 12, m % 12 + 1
                try:
                    yield start.replace(year=y, month=m)
                except ValueError:  # e.g. 31st in a short month: skipped, per RFC 5545
                    pass
                k += 1

    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        if window_start <= start < window_end:
            yield start
        return
    n = 0
    for occ in candidates():
        if (until and occ > until) or occ >= window_end:
            return
        n += 1
        if count is not None and n > count:
            return
        if occ >= window_start and occ not in ev["exdates"]:
            yield occ


def events_in_window(text: str, start: dt.datetime, days: int) -> list[tuple[dt.datetime, dict]]:
    end = start + dt.timedelta(days=days)
    found = []
    for ev in _parse_events(text):
        for occ in _occurrences(ev, start, end):
            found.append((occ, ev))
    found.sort(key=lambda x: x[0])
    return found


@connector("ics", "Calendar events from an .ics file or private iCal URL (recurring events expanded).")
def fetch_ics(opts: dict) -> str:
    if "path" in opts:
        path = Path(opts["path"]).expanduser()
        if not path.is_file():
            raise ConnectorError(f"ICS file not found: {path}")
        text = path.read_text()
    else:
        # The private iCal URL is a secret (anyone with it can read the calendar).
        url = _secret(opts, "url_env", "COS_ICS_URL")
        req = urllib.request.Request(url, headers={"User-Agent": "chiefofstaff"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                text = resp.read().decode("utf-8", "replace")
        except (urllib.error.URLError, ValueError) as e:
            raise ConnectorError("Cannot fetch the ICS URL.") from e
    start_opt = opts.get("start")
    start = (dt.datetime.fromisoformat(str(start_opt)) if start_opt
             else dt.datetime.combine(dt.date.today(), dt.time()))
    days = int(opts.get("days", 7))
    lines = []
    for occ, ev in events_in_window(text, start, days)[: _max_items(opts)]:
        when = f"{occ:%a %d %b} all day" if ev.get("all_day") else f"{occ:%a %d %b %H:%M}"
        if not ev.get("all_day") and ev.get("end"):
            when += f"-{(occ + (ev['end'] - ev['start'])):%H:%M}"
        loc = f" @ {ev['location']}" if ev.get("location") else ""
        lines.append(f"- {when}  {ev.get('summary', '(no title)')}{loc}")
    return f"Calendar {start:%d %b} + {days} days\n" + "\n".join(lines)


EXAMPLE_CONFIG = '''\
# cos connectors config. Secrets are NEVER stored here: name the environment
# variable that holds them (token_env, url_env, user_env, password_env).
# All connectors are read-only.

# Sources `cos monday` pulls when you give no -i / --from.
[monday]
sources = []          # e.g. ["calendar", "tasks", "issues", "inbox", "deals"]

# [sources.calendar]
# type = "ics"
# url_env = "COS_ICS_URL"       # Google Calendar > Settings > "Secret address in iCal format"
# days = 7

# [sources.tasks]
# type = "todoist"
# token_env = "TODOIST_API_TOKEN"
# filter = "today | overdue"
# projects = ["Work"]           # allowlist; or exclude_projects = ["Personal"]

# [sources.issues]
# type = "linear"
# token_env = "LINEAR_API_KEY"
# teams = ["ENG"]

# [sources.inbox]
# type = "imap"
# host = "imap.gmail.com"
# user_env = "COS_IMAP_USER"
# password_env = "COS_IMAP_PASSWORD"   # Gmail: an app password, not your login password
# days = 3

# [sources.deals]
# type = "hubspot"
# token_env = "HUBSPOT_TOKEN"   # private app with crm.objects.deals.read

# [sources.crm_export]
# type = "file"
# path = "~/Downloads/deals.csv"

# [sources.agenda]
# type = "cmd"
# command = "icalBuddy -n eventsToday+7"
'''
