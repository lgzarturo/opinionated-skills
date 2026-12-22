# Contributing to Opinionated Agent Skills

Thank you for contributing. This repository prioritizes verifiable quality and clear methodologies over volume.

## Core Expectations

Before opening a pull request, read:
- [docs/principles.md](docs/principles.md)
- [docs/quality-standards.md](docs/quality-standards.md)
- [AGENTS.md](AGENTS.md)

Every contribution MUST follow these rules:
1. **English everywhere in the repo:** Documentation, `SKILL.md` instructions, code, tests, comments, and commit messages MUST be in English. Skills should instruct agents to answer in the user's language.
2. **Self-contained skills:** Place every skill under `skills/<skill-name>/`. A skill must never depend on files outside its directory at runtime.
3. **Standard Agent Skills frontmatter:** Use only standard top-level fields (`name`, `description`, `license`, `compatibility`, `metadata`, optional `allowed-tools`). Store catalog attributes (`author`, `version`, `category`, `maturity`) under `metadata`.
4. **Deterministic-first execution:** Move calculations, parsing, and checks into testable scripts under `skills/<skill-name>/scripts/` using standard libraries whenever possible.
5. **No speculative bloat:** Do not introduce monorepo tools, unnecessary dependencies, or empty placeholder skills.

## Skill Directory Layout

```text
skills/<skill-name>/
├── SKILL.md          # Required: frontmatter + concise core workflow
├── README.md         # Recommended: human-facing usage, CLI, limitations
├── references/       # Optional: progressive-disclosure rubrics & methodology
├── scripts/          # Optional: deterministic executable scripts
├── assets/           # Optional: schemas and synthetic example fixtures
└── tests/            # Required when scripts/ exists: deterministic unit tests
```

## Adding or Migrating a Skill

1. Verify the skill does not already exist in `skills/`.
2. Choose a clear kebab-case `<skill-name>` (1–64 chars, `a-z`, `0-9`, `-`).
3. Start new skills at `metadata.maturity: experimental` and `metadata.version: "0.1.0"`, even if all unit tests pass. Maturity reflects empirical and cross-agent validation, not just code completeness.
4. Keep `SKILL.md` focused and delegate long rubrics, formulas, or edge-case specifications to `references/`.
5. Write deterministic unit tests in `skills/<skill-name>/tests/` using Python's built-in `unittest` (or another zero-dependency runner documented in `compatibility`).
6. Update the catalog table in `README.md`, `AGENTS.md`, and `CHANGELOG.md`.

## Validation Before Submitting

Run the repository validator and all skill test suites from the repo root:

```sh
python tools/validate_skills.py
python -m unittest discover -s skills/engineering-effort-estimator/tests -v
python -m unittest discover -s skills/device-exposure-audit/tests -v
```

## Commit Messages

Use [Conventional Commits](https://www.conventionalcommits.org/) in **English** with a meaningful scope when modifying a specific skill:

```text
feat(eee): add chronological backtesting
fix(eee): reject path traversal in evidence validation
test(eee): prevent future data leakage in backtest
docs: clarify maturity promotion criteria
chore: update skill validator checks
```

## Pull Request Checklist

- [ ] All files and commit messages are written in English.
- [ ] `python tools/validate_skills.py` passes with zero errors.
- [ ] All unit tests in affected `skills/*/tests/` pass.
- [ ] No files outside `skills/<skill-name>/` are referenced by the skill.
- [ ] No real secrets, credentials, or private project data are committed.
- [ ] `README.md`, `AGENTS.md`, and `CHANGELOG.md` are updated when catalog metadata changes.
