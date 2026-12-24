"""Uta — Universal SKILL.md discovery, search, and on-demand loader."""

from __future__ import annotations

import re
from pathlib import Path

UTA_ROOT = Path(__file__).resolve().parent.parent


def _split_front_matter(text: str) -> tuple[dict[str, str], str]:
    """Parse YAML front matter with zero mandatory third-party dependencies."""
    cleaned = text.lstrip("\ufeff")
    m = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", cleaned, re.DOTALL)
    if not m:
        return {}, cleaned
    raw_meta, body = m.group(1), cleaned[m.end():]
    meta: dict[str, str] = {}
    try:
        import yaml  # type: ignore

        loaded = yaml.safe_load(raw_meta) or {}
        if isinstance(loaded, dict):
            meta = {str(k): str(v) for k, v in loaded.items() if v is not None}
            return meta, body
    except Exception:
        pass
    lines = raw_meta.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in line or line[:1].isspace():
            i += 1
            continue
        k, v = line.split(":", 1)
        key = k.strip()
        val = v.strip()
        if val in (">", ">-", ">+", "|", "|-", "|+"):
            is_folded = val.startswith(">")
            block_lines: list[str] = []
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    block_lines.append("")
                    i += 1
                    continue
                if nxt[:1].isspace():
                    block_lines.append(nxt.strip())
                    i += 1
                    continue
                break
            joiner = " " if is_folded else "\n"
            meta[key] = joiner.join(part for part in block_lines if part).strip()
            continue
        meta[key] = val.strip("\"'")
        i += 1
    return meta, body


class SkillTools:
    """Discover, search, and load SKILL.md packages from Uta and user/project roots."""

    def __init__(self, cwd: Path):
        self.cwd = Path(cwd)

    def _roots(self) -> list[Path]:
        candidates: list[Path] = [UTA_ROOT / "skills"]
        uta_plugins = UTA_ROOT / "plugins"
        if uta_plugins.is_dir():
            candidates.extend(sorted(uta_plugins.glob("*/skills")))
        home = Path.home()
        candidates.append(home / "hayula-agents" / "skills")
        candidates.append(home / ".uta" / "skills")
        user_plugins = home / ".uta" / "plugins"
        if user_plugins.is_dir():
            candidates.extend(sorted(user_plugins.glob("*/skills")))
        candidates.append(self.cwd / "skills")
        candidates.append(self.cwd / ".uta" / "skills")

        seen: set[Path] = set()
        roots: list[Path] = []
        for root in candidates:
            if not root.is_dir():
                continue
            resolved = root.resolve()
            if resolved not in seen:
                seen.add(resolved)
                roots.append(resolved)
        return roots

    def discover(self) -> dict[str, tuple[str, Path]]:
        """Return {skill_name: (description, skill_dir)} with higher-priority roots overriding."""
        entries: dict[str, tuple[str, Path]] = {}
        for root in self._roots():
            for skill_md in sorted(root.glob("*/SKILL.md")):
                if skill_md.parent.name.startswith("."):
                    continue
                try:
                    text = skill_md.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                meta, body = _split_front_matter(text)
                if not meta or not body.strip():
                    continue
                name = (meta.get("name") or skill_md.parent.name).strip().lower()
                desc = " ".join((meta.get("description") or "").split())
                if name and desc:
                    entries[name] = (desc, skill_md.parent.resolve())
        return entries

    def list_skills(self, query: str = "") -> str:
        """List available skills, optionally filtered by a search keyword."""
        skills = self.discover()
        q = (query or "").strip().lower()
        matches = [
            (name, desc)
            for name, (desc, _) in sorted(skills.items())
            if not q or q in name or q in desc.lower()
        ]
        if not matches:
            return "No matching skills found."
        return "\n".join(f"- {name}: {desc}" for name, desc in matches)

    def use_skill(self, name: str, file: str = "") -> str:
        """Load full instructions (or a bundled helper file) for a named skill."""
        key = (name or "").strip().lower()
        skills = self.discover()
        entry = skills.get(key)
        if not entry:
            return f"Unknown skill '{name}'. Call list_skills() to see available skills."
        _, skill_dir = entry
        skill_root = skill_dir.resolve()

        rel_file = (file or "").strip()
        if rel_file:
            target = (skill_root / rel_file).resolve()
            if skill_root not in target.parents or not target.is_file() or target.name == "SKILL.md":
                return "Error: file must be an existing relative path inside the skill folder."
            return target.read_text(encoding="utf-8", errors="replace")

        skill_md = skill_root / "SKILL.md"
        _, body = _split_front_matter(skill_md.read_text(encoding="utf-8", errors="replace"))
        extras: list[str] = []
        for p in sorted(skill_root.rglob("*")):
            if not p.is_file() or p.name == "SKILL.md":
                continue
            rel_parts = p.relative_to(skill_root).parts
            if any(part.startswith(".") or part == "__pycache__" for part in rel_parts):
                continue
            extras.append(p.relative_to(skill_root).as_posix())

        out = f"# Skill: {key}\nSkill folder: {skill_root}\n\n{body.strip()}"
        if extras:
            out += "\n\nBundled files:\n" + "\n".join(f"- {rel}" for rel in extras)
        return out

    def prompt_section(self, max_chars: int = 16000) -> str:
        """Format skill index for the system prompt, bounded by max_chars."""
        skills = self.discover()
        if not skills:
            return ""
        header = '\n\n## 📚 AVAILABLE SKILLS (call use_skill(name="...") on demand)\n'
        lines: list[str] = []
        size = 0
        items = sorted(skills.items())
        for idx, (name, (desc, _)) in enumerate(items):
            line = f"  - **{name}**: {desc}"
            if size + len(line) + 1 > max_chars:
                remaining = len(items) - idx
                lines.append(
                    f'  - … and {remaining} more — call list_skills(query="...") to search all skills'
                )
                break
            lines.append(line)
            size += len(line) + 1
        return header + "\n".join(lines)
