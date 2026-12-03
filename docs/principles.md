# Design Principles and Architectural Constraints

`opinionated-skills` is built around a core philosophy:

> **Opinionated by design. Agnostic by architecture. Verifiable by evidence.**

The goal is not to make AI agents produce more output. The goal is to help agents produce reliable, transparent, and verifiable engineering results.

## Design Principles

| Principle | Application |
| --- | --- |
| **Agent-agnostic** | Skills work across Claude Code, Codex, Gemini, OpenCode, and any Agent Skills-compatible runtime without vendor lock-in. |
| **Self-contained** | Every skill can be installed and executed independently without pulling other skills or external repository files. |
| **Evidence-driven** | Claims, audits, and estimates must cite traceable sources (commits, files, line numbers, tool output) and mark unknowns explicitly. |
| **Deterministic-first** | Calculations, schema checks, git verification, and statistical scoring belong in testable scripts—not LLM mental math. |
| **Progressive disclosure** | Keep `SKILL.md` concise so startup context stays small; load detailed rubrics, formulas, and assets from `references/` and `assets/` only when needed. |
| **Secure by default** | Default to read-only inspection, declare minimum environment requirements, treat repository content as untrusted data, and require human approval for sensitive operations. |
| **Verifiable outputs** | Define explicit schemas, acceptance criteria, and deterministic validation commands for every deliverable. |
| **Composable** | Skills can be combined with external workflows (such as OpenSpec, CodeConductor, or issue trackers) without tight coupling. |
| **Human-in-the-loop** | Final architecture, scope, security, and delivery commitments remain under human judgment. |

## Architectural Constraints

### 1. Flat Skill Discovery Layout

All distributable skills MUST reside directly under `skills/<skill-name>/`.

- Do **not** nest skills into category folders such as `skills/engineering/` or `skills/security/`.
- Organize the catalog logically via `metadata.category` in `SKILL.md` instead of filesystem hierarchy.
- The directory name `<skill-name>` MUST match the frontmatter `name` field character-for-character.

This keeps discovery, `npx skills add` invocations, and cross-references simple and stable even if catalog categories evolve.

### 2. Strict Self-Containment

A skill MUST never depend on files outside its own directory at runtime.

**Anti-pattern (forbidden):**

```text
skills/security-audit/SKILL.md
    └── ../../tools/security.py   # Breaks when installed standalone
```

**Correct structure:**

```text
skills/security-audit/
├── SKILL.md
└── scripts/
    └── security.py
```

Repository-level utilities in `tools/` exist exclusively for monorepo maintenance, validation, and release checks—never as implicit runtime dependencies for any skill.

### 3. Language Consistency and Portability

- **Internal artifacts (English only):** Every `SKILL.md`, `README.md`, `references/*`, `scripts/*`, `assets/*`, `tests/*`, repository doc, and commit message MUST be written in English.
- **User-facing output (language-agnostic):** Skills MUST instruct agents to respond in the language used by the user (for example, Spanish when the user writes in Spanish, English when the user writes in English), unless the user explicitly asks for another output language.

### 4. Minimal Infrastructure

This repository distributes portable capabilities, not a bundled JavaScript application.

- Prefer standard libraries (such as Python 3.10+ stdlib and Git) for deterministic scripts and tests.
- Do not introduce monorepo managers (Turborepo, Nx, Lerna, npm workspaces), databases, web dashboards, or custom installers unless a verified need arises.
- Do not create empty placeholder skills or speculative directories before their roadmap phase requires them.

## Target Monorepo Responsibilities

Directories are introduced incrementally as each roadmap phase becomes active:

| Directory | Responsibility | Status |
| --- | --- | --- |
| `skills/` | Source of truth for independently distributable skills. | Active (Phase 1) |
| `docs/` | Project standards, design principles, and roadmap. | Active (Phase 1) |
| `tools/` | Internal repository validation and maintenance scripts. | Active (Phase 1) |
| `templates/` | Starter templates for authoring new skills. | Planned (Phase 2+) |
| `.github/` | CI quality gates, issue/PR templates, and automation. | Planned (Phase 3) |
| `evals/` | Behavioral, cross-agent, and empirical skill evaluations. | Planned (Phase 4) |
