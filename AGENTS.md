# AGENTS.md

Instructions for AI coding agents operating in `opinionated-skills`.

## Repository Purpose

`opinionated-skills` is a public monorepo that maintains, validates, and distributes independent, agent-agnostic skills compliant with the [Agent Skills Specification](https://agentskills.io/specification).

## Architectural Constraints (Non-Negotiable)

1. **Flat skill layout:** Every distributable skill MUST live directly under `skills/<skill-name>/`. Do not group skills into category subdirectories such as `skills/engineering/` or `skills/security/`.
2. **Exact name matching:** The directory name `<skill-name>` MUST match the `name` field in `skills/<skill-name>/SKILL.md`.
3. **Strict self-containment:** A skill MUST be installable and runnable on its own. Never reference files outside `skills/<skill-name>/` from inside a skill (no `../`, no imports from `tools/`, no hidden dependency on another skill).
4. **English-only repository artifacts:** Every file, `SKILL.md`, reference doc, script, test, comment, documentation page, and commit message in this repository MUST be written in English. Skills themselves MUST instruct agents to respond in the user's language (for example, Spanish when the user writes in Spanish, English when the user writes in English).
5. **Deterministic and stdlib-first scripts:** Scripts inside `skills/<skill-name>/scripts/` MUST be deterministic, testable, safe against path traversal and untrusted input, and prefer the language standard library (Python 3.10+ stdlib) over third-party dependencies.
6. **No unnecessary infrastructure:** Do not add monorepo managers (Turborepo, Nx, Lerna, npm workspaces), frameworks, databases, or speculative abstractions.
7. **No empty placeholders:** Do not create empty skill directories or stub files for unimplemented future skills.

## Agent Skills Specification Checklist

Every `skills/<skill-name>/SKILL.md` MUST satisfy:

- Valid YAML frontmatter delimited by `---`.
- Only standard Agent Skills top-level keys: `name`, `description`, `license`, `compatibility`, `metadata`, and (optional) `allowed-tools`.
- `name`: required, 1–64 characters, lowercase letters (`a-z`), digits (`0-9`), and hyphens (`-`) only; must not start or end with `-` or contain `--`; must match the parent directory name.
- `description`: required, non-empty, max 1024 characters; clearly states what the skill does and when to trigger it.
- `compatibility`: optional, max 500 characters; documents runtime/environment requirements.
- `metadata`: string-to-string key/value mapping used for catalog fields:
  - `author`: maintainer identifier (e.g., `lgzarturo`)
  - `version`: semantic version string (e.g., `"0.1.0"`)
  - `category`: logical catalog category (e.g., `engineering`, `security`, `web-marketing`, `product-data`, `ai-engineering`)
  - `maturity`: one of `experimental`, `preview`, `stable`, `deprecated`

## Registered Skills

| Skill | Category | Maturity | Entrypoint |
| --- | --- | --- | --- |
| `device-exposure-audit` | `security` | `experimental` | [skills/device-exposure-audit/SKILL.md](skills/device-exposure-audit/SKILL.md) |
| `engineering-effort-estimator` | `engineering` | `experimental` | [skills/engineering-effort-estimator/SKILL.md](skills/engineering-effort-estimator/SKILL.md) |
| `mfa-otp-login-audit` | `security` | `experimental` | [skills/mfa-otp-login-audit/SKILL.md](skills/mfa-otp-login-audit/SKILL.md) |

## Verification Before Finishing Any Change

Run these commands from the repository root and confirm exit code `0`:

```sh
python tools/validate_skills.py
python -m unittest discover -s skills/engineering-effort-estimator/tests -v
python -m unittest discover -s skills/device-exposure-audit/tests -v
python -m unittest discover -s skills/mfa-otp-login-audit/tests -v
```

If you add or modify scripts in another skill, run that skill's `tests/` suite as well. Never report passing checks that were not actually executed.

## Commit Convention

Use English Conventional Commits without AI attribution or `Co-Authored-By` trailers:

```text
feat(eee): add empirical forecasting
fix(seo-audit): validate canonical URLs
test(eee): prevent future data leakage
docs: define skill quality standards
ci: validate skill metadata
```
