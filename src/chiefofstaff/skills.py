"""Load roles and skills from the bundled markdown files."""
from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from pathlib import Path

# Display order of roles; the filesystem order is not meaningful.
ROLE_ORDER = ["chief-of-staff", "priorities", "meetings", "inbox", "pipeline", "hiring"]


@dataclass(frozen=True)
class Role:
    slug: str
    title: str
    mission: str


@dataclass(frozen=True)
class Skill:
    name: str
    role: str
    title: str
    description: str
    input_hint: str
    instructions: str

    @property
    def ref(self) -> str:
        return f"{self.role}/{self.name}"


def _split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        return {}, text
    head, _, body = text[4:].partition("\n---\n")
    meta = {}
    for line in head.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            meta[key.strip()] = value.strip()
    return meta, body.strip()


def _skills_root() -> Path:
    return Path(str(resources.files("chiefofstaff") / "skills"))


def load_roles() -> list[Role]:
    roles = []
    for slug in ROLE_ORDER:
        meta, body = _split_frontmatter((_skills_root() / slug / "_role.md").read_text())
        roles.append(Role(slug=slug, title=meta["title"], mission=body))
    return roles


def load_skills() -> list[Skill]:
    skills = []
    for slug in ROLE_ORDER:
        for path in sorted((_skills_root() / slug).glob("*.md")):
            if path.name.startswith("_"):
                continue
            meta, body = _split_frontmatter(path.read_text())
            skills.append(
                Skill(
                    name=meta["name"],
                    role=meta["role"],
                    title=meta["title"],
                    description=meta["description"],
                    input_hint=meta.get("input", ""),
                    instructions=body,
                )
            )
    return skills


def find_skill(query: str) -> Skill:
    """Accept 'role/name' or a bare 'name' (names are unique across roles)."""
    skills = load_skills()
    for s in skills:
        if query in (s.ref, s.name):
            return s
    close = [s.ref for s in skills if query in s.ref]
    hint = f" Did you mean: {', '.join(close)}?" if close else " Run `cos list` to see all skills."
    raise KeyError(f"Unknown skill '{query}'.{hint}")
