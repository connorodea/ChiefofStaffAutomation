"""`cos` - a Chief of Staff CLI for founders. Drafts only; you decide and send."""
from __future__ import annotations

import argparse
import shutil
import sys
from importlib import resources
from pathlib import Path

from . import __version__
from .engine import (
    CosError,
    build_prompt,
    cos_home,
    read_inputs,
    recent_outputs,
    resolve_context,
    run_claude,
    save_output,
)
from .skills import find_skill, load_roles, load_skills

BRIEFING = "chief-of-staff/weekly-briefing"


def _pkg_path(*parts: str) -> Path:
    return Path(str(resources.files("chiefofstaff").joinpath(*parts)))


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.path).expanduser() if args.path else cos_home() / "context.md"
    if target.exists() and not args.force:
        print(f"Context already exists: {target}\nUse --force to overwrite.")
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    source = _pkg_path("example", "context.md") if args.example else _pkg_path("templates", "context.md")
    shutil.copyfile(source, target)
    kind = "worked-example" if args.example else "blank"
    print(f"Wrote {kind} context to {target}")
    if not args.example:
        print("Next: fill it in, then run `cos monday`.")
    return 0


def cmd_example(args: argparse.Namespace) -> int:
    dest = Path(args.dest).expanduser()
    if dest.exists() and any(dest.iterdir()) and not args.force:
        print(f"{dest} is not empty. Use --force or choose another folder.")
        return 1
    shutil.copytree(_pkg_path("example"), dest, dirs_exist_ok=True)
    print(f"Worked example (fictional company) copied to {dest}\n")
    print("Try it:")
    print(f"  cos monday --context {dest}/context.md \\")
    print(f"    -i {dest}/inputs/week-calendar.txt -i {dest}/inputs/inbox.txt -i {dest}/inputs/pipeline.csv")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    skills = load_skills()
    for role in load_roles():
        if args.role and args.role != role.slug:
            continue
        print(f"\n{role.title}  [{role.slug}]")
        print(f"  {role.mission}")
        for s in (s for s in skills if s.role == role.slug):
            print(f"    {s.name:<22} {s.description}")
    print(f"\n{len(skills)} skills. Run one with: cos run <skill> -i <input file>")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    s = find_skill(args.skill)
    print(f"{s.title}  ({s.ref})\n\n{s.description}\n\nInput: {s.input_hint}\n\n{s.instructions}")
    return 0


def _execute(skill_ref: str, args: argparse.Namespace, history_days: int) -> int:
    skill = find_skill(skill_ref)
    context_path = resolve_context(args.context)
    inputs = read_inputs(args.input or [])
    history = recent_outputs(history_days, exclude_ref=skill.ref) if history_days else ""
    prompt = build_prompt(skill, context_path.read_text(), inputs, history)

    if args.dry_run:
        sys.stdout.write(prompt)
        return 0

    print(f"Running {skill.ref} with context {context_path} ...", file=sys.stderr)
    text = run_claude(prompt, model=args.model)
    sys.stdout.write(text)
    if not args.no_save:
        print(f"\nSaved: {save_output(skill, text)}", file=sys.stderr)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    return _execute(args.skill, args, args.history)


def cmd_monday(args: argparse.Namespace) -> int:
    return _execute(BRIEFING, args, args.history)


def cmd_outputs(args: argparse.Namespace) -> int:
    out_dir = cos_home() / "outputs"
    files = sorted(out_dir.glob("*/*.md"), reverse=True) if out_dir.is_dir() else []
    if not files:
        print("No saved outputs yet.")
        return 0
    for f in files[: args.limit]:
        print(f"{f.parent.name}  {f.stem}")
    print(f"\nFolder: {out_dir}")
    return 0


def _add_run_flags(p: argparse.ArgumentParser, default_history: int) -> None:
    p.add_argument("-i", "--input", action="append", metavar="FILE",
                   help="input file (repeatable); '-' reads stdin")
    p.add_argument("-c", "--context", help="business context file (default: ./context.md, then ~/.chiefofstaff/context.md)")
    p.add_argument("--history", type=int, default=default_history, metavar="DAYS",
                   help=f"include saved outputs from the last N days (default {default_history})")
    p.add_argument("--model", help="model passed to `claude -p --model`")
    p.add_argument("--dry-run", action="store_true", help="print the prompt; do not call Claude")
    p.add_argument("--no-save", action="store_true", help="do not save the output")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cos",
        description="Chief of Staff CLI: 6 roles, 30 skills, run on Claude Code. Drafts only - you decide and send.",
    )
    parser.add_argument("--version", action="version", version=f"cos {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create your business context file")
    p.add_argument("--example", action="store_true", help="start from the worked example instead of a blank template")
    p.add_argument("--path", help="where to write it (default ~/.chiefofstaff/context.md)")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("example", help="copy the worked example (context + sample inputs) to a folder")
    p.add_argument("dest", nargs="?", default="cos-example")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_example)

    p = sub.add_parser("list", help="list roles and skills")
    p.add_argument("role", nargs="?", help="only this role (e.g. inbox)")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="show what a skill does and what input it wants")
    p.add_argument("skill")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("run", help="run one skill")
    p.add_argument("skill", help="skill name, e.g. decision-memo or chief-of-staff/decision-memo")
    _add_run_flags(p, default_history=0)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("monday", help="the Monday weekly briefing")
    _add_run_flags(p, default_history=7)
    p.set_defaults(func=cmd_monday)

    p = sub.add_parser("outputs", help="list saved outputs")
    p.add_argument("-n", "--limit", type=int, default=20)
    p.set_defaults(func=cmd_outputs)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (CosError, KeyError) as e:
        msg = e.args[0] if e.args else str(e)
        print(f"error: {msg}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
