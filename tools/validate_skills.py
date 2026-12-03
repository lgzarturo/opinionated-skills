#!/usr/bin/env python3
"""Static Agent Skills specification and self-containment validator.

Zero external dependencies; requires Python 3.10+.
Maintainer utility only — never imported by any skill at runtime.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any

ALLOWED_TOP_LEVEL_KEYS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}

ALLOWED_CATEGORIES = {
    "engineering",
    "security",
    "web-marketing",
    "product-data",
    "ai-engineering",
}

ALLOWED_MATURITIES = {
    "experimental",
    "preview",
    "stable",
    "deprecated",
}

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
EXTERNAL_ESCAPE_RE = re.compile(r"(?:\.\./|\.\.\\)")


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str, list[str]]:
    """Parse YAML frontmatter subset used by Agent Skills without third-party libs."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if not lines or lines[0].strip() != "---":
        return None, normalized, ["SKILL.md must start with YAML frontmatter delimiter '---'"]

    end_idx: int | None = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return None, normalized, ["SKILL.md frontmatter is missing closing '---' delimiter"]

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :])
    data: dict[str, Any] = {}
    errors: list[str] = []

    i = 0
    while i < len(fm_lines):
        raw = fm_lines[i]
        if not raw.strip() or raw.lstrip().startswith("#"):
            i += 1
            continue
        if raw.startswith(" ") or raw.startswith("\t"):
            errors.append(f"unexpected top-level indentation in frontmatter line {i + 2}: {raw!r}")
            i += 1
            continue
        if ":" not in raw:
            errors.append(f"invalid frontmatter syntax at line {i + 2}: {raw!r}")
            i += 1
            continue

        key, rest = raw.split(":", 1)
        key = key.strip()
        rest = rest.strip()

        if key in data:
            errors.append(f"duplicate frontmatter key '{key}'")

        if rest in (">", ">-", "|", "|-"):
            block_lines: list[str] = []
            i += 1
            while i < len(fm_lines):
                nxt = fm_lines[i]
                if nxt.strip() == "":
                    block_lines.append("")
                    i += 1
                    continue
                if nxt.startswith(" ") or nxt.startswith("\t"):
                    block_lines.append(nxt.strip())
                    i += 1
                    continue
                break
            if rest.startswith(">"):
                data[key] = " ".join(part for part in block_lines if part).strip()
            else:
                data[key] = "\n".join(block_lines).strip()
            continue

        if rest == "":
            nested: dict[str, str] = {}
            i += 1
            while i < len(fm_lines):
                nxt = fm_lines[i]
                if not nxt.strip() or nxt.lstrip().startswith("#"):
                    i += 1
                    continue
                if nxt.startswith(" ") or nxt.startswith("\t"):
                    if ":" not in nxt:
                        errors.append(f"invalid nested mapping line {i + 2}: {nxt!r}")
                    else:
                        nkey, nval = nxt.strip().split(":", 1)
                        nested[nkey.strip()] = _strip_quotes(nval)
                    i += 1
                    continue
                break
            data[key] = nested
            continue

        data[key] = _strip_quotes(rest)
        i += 1

    return data, body, errors


def _validate_markdown_links(skill_dir: Path, md_file: Path) -> list[str]:
    errors: list[str] = []
    skill_root = skill_dir.resolve()
    content = md_file.read_text(encoding="utf-8")

    # Ignore fenced code blocks when scanning links
    in_fence = False
    clean_lines: list[str] = []
    for line in content.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            clean_lines.append(line)
    clean_text = "\n".join(clean_lines)

    for match in MD_LINK_RE.finditer(clean_text):
        raw_target = match.group(1).strip().strip("<>")
        if not raw_target or raw_target.startswith("#"):
            continue
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", raw_target):
            continue

        target_path_str = raw_target.split("#", 1)[0].split("?", 1)[0]
        if not target_path_str:
            continue

        resolved = (md_file.parent / target_path_str).resolve()
        try:
            resolved.relative_to(skill_root)
        except ValueError:
            errors.append(
                f"{md_file.relative_to(skill_dir).as_posix()}: link '{raw_target}' escapes skill directory"
            )
            continue

        if not resolved.exists():
            errors.append(
                f"{md_file.relative_to(skill_dir).as_posix()}: broken local link '{raw_target}'"
            )

    return errors


def _validate_self_containment(skill_dir: Path) -> list[str]:
    errors: list[str] = []
    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(skill_dir)
        # Unit tests may intentionally construct synthetic path-traversal payloads to test rejection.
        if rel.parts and rel.parts[0] == "tests":
            continue
        if path.suffix in (".md", ".py", ".sh", ".ps1"):
            text = path.read_text(encoding="utf-8")
            if path.suffix == ".md":
                errors.extend(_validate_markdown_links(skill_dir, path))
            if EXTERNAL_ESCAPE_RE.search(text):
                # Allow prose discussing paths only outside code/links? Keep strict for scripts,
                # and verify no relative '../' path escapes anywhere in runtime assets/scripts/docs.
                errors.append(
                    f"{rel.as_posix()}: contains parent-directory reference ('../') which violates self-containment"
                )
    return errors


def validate_skill_dir(skill_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    dir_name = skill_dir.name

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return {
            "skill": dir_name,
            "valid": False,
            "errors": [f"missing required SKILL.md in skills/{dir_name}/"],
            "warnings": [],
        }

    raw_text = skill_md.read_text(encoding="utf-8")
    fm, body, parse_errors = parse_frontmatter(raw_text)
    errors.extend(parse_errors)

    if fm is not None:
        unknown_keys = sorted(set(fm.keys()) - ALLOWED_TOP_LEVEL_KEYS)
        if unknown_keys:
            errors.append(
                f"non-standard top-level frontmatter keys (move custom fields under metadata): {', '.join(unknown_keys)}"
            )

        name = fm.get("name")
        if not isinstance(name, str) or not name:
            errors.append("missing required frontmatter field 'name'")
        else:
            if len(name) > 64:
                errors.append(f"'name' exceeds 64 characters ({len(name)})")
            if not NAME_RE.match(name):
                errors.append(
                    f"'name' must use lowercase letters, digits, and single hyphens only: {name!r}"
                )
            if name != dir_name:
                errors.append(f"'name' ({name!r}) does not match directory name ({dir_name!r})")

        description = fm.get("description")
        if not isinstance(description, str) or not description.strip():
            errors.append("missing required frontmatter field 'description'")
        elif len(description) > 1024:
            errors.append(f"'description' exceeds 1024 characters ({len(description)})")

        compatibility = fm.get("compatibility")
        if compatibility is not None:
            if not isinstance(compatibility, str):
                errors.append("'compatibility' must be a string")
            elif len(compatibility) > 500:
                errors.append(f"'compatibility' exceeds 500 characters ({len(compatibility)})")

        metadata = fm.get("metadata")
        if not isinstance(metadata, dict):
            errors.append("missing required 'metadata' mapping with catalog fields (author, version, category, maturity)")
        else:
            author = metadata.get("author", "")
            if not isinstance(author, str) or not author.strip():
                errors.append("metadata.author must be a non-empty string")

            version = metadata.get("version", "")
            if not isinstance(version, str) or not SEMVER_RE.match(version):
                errors.append(f"metadata.version must be a valid SemVer string, got {version!r}")

            category = metadata.get("category", "")
            if category not in ALLOWED_CATEGORIES:
                errors.append(
                    f"metadata.category must be one of {sorted(ALLOWED_CATEGORIES)}, got {category!r}"
                )

            maturity = metadata.get("maturity", "")
            if maturity not in ALLOWED_MATURITIES:
                errors.append(
                    f"metadata.maturity must be one of {sorted(ALLOWED_MATURITIES)}, got {maturity!r}"
                )

    if not body.strip():
        errors.append("SKILL.md markdown body must not be empty")

    errors.extend(_validate_self_containment(skill_dir))

    scripts_dir = skill_dir / "scripts"
    tests_dir = skill_dir / "tests"
    if scripts_dir.is_dir():
        py_scripts = list(scripts_dir.glob("*.py"))
        if py_scripts:
            test_files = list(tests_dir.glob("test_*.py")) if tests_dir.is_dir() else []
            if not test_files:
                errors.append("skill has Python scripts under scripts/ but no tests/test_*.py files")

    return {
        "skill": dir_name,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


def validate_repository(repo_root: Path) -> dict[str, Any]:
    skills_root = repo_root / "skills"
    repo_errors: list[str] = []
    skill_results: list[dict[str, Any]] = []

    if not skills_root.is_dir():
        repo_errors.append("missing required 'skills/' directory at repository root")
    else:
        entries = sorted(skills_root.iterdir(), key=lambda p: p.name)
        skill_dirs = [p for p in entries if p.is_dir() and not p.name.startswith(".")]
        stray_files = [p for p in entries if p.is_file()]
        for sf in stray_files:
            repo_errors.append(f"unexpected file directly inside skills/: {sf.name}")
        if not skill_dirs:
            repo_errors.append("no skill directories found under skills/")
        for sdir in skill_dirs:
            skill_results.append(validate_skill_dir(sdir))

    all_valid = not repo_errors and all(r["valid"] for r in skill_results)
    return {
        "valid": all_valid,
        "repo_errors": repo_errors,
        "skills_checked": len(skill_results),
        "results": skill_results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate all skills in opinionated-skills against Agent Skills spec and repo rules."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Repository root directory (default: parent of tools/).",
    )
    args = parser.parse_args(argv)
    report = validate_repository(args.root)
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
