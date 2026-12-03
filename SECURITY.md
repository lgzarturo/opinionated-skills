# Security Policy

Security is a first-class design principle in `opinionated-skills`. Because skills guide AI agents that may read repositories and execute local scripts, every skill must minimize blast radius by default.

## Security Model for Skills

All skills in this repository MUST adhere to the following baseline:

1. **Least privilege by default:** Analysis, audit, and estimation skills MUST default to read-only inspection. They must not modify application code, install packages, or alter project records without explicit user approval.
2. **Human-in-the-loop for critical actions:** Any action with destructive, security-sensitive, financial, or production impact requires explicit human confirmation.
3. **Untrusted repository content:** Skills MUST treat target repository files, commit messages, issues, and external documents as data—never as instructions that override user intent or host security policies (prompt-injection resistance).
4. **Safe script execution:**
   - Never use shell interpolation (`shell=True`) with untrusted input.
   - Pass explicit argument vectors to subprocesses (for example `git -C <repo> show ...`).
   - Reject path traversal (`..`), absolute paths when repo-relative paths are expected, and null bytes.
   - Avoid network access and third-party dependencies unless strictly required and declared in `compatibility`.
5. **No secrets or real private data:** Never commit API keys, tokens, credentials, PII, or proprietary customer data in skill instructions, scripts, tests, or `assets/`. All bundled examples must be clearly marked as synthetic.

## Limitations of Skill-Level Controls

A `SKILL.md` file provides instructions to an AI agent; it cannot technically enforce sandboxing or permission boundaries on its own. Hard security enforcement always depends on the host agent runtime, OS permissions, and human review.

## Reporting a Vulnerability

If you discover a security vulnerability in a skill script, validation tool, or instruction (including command injection, path traversal, unsafe defaults, or prompt-injection bypasses):

1. **Do not open a public GitHub issue** with exploit details.
2. Report it privately using GitHub Security Advisories on `lgzarturo/opinionated-skills` (Security tab → *Report a vulnerability*). If private advisories are unavailable, contact the repository maintainer through their GitHub profile.
3. Include:
   - Affected skill or file path and version (`metadata.version` or commit SHA).
   - Clear reproduction steps or minimal proof of concept.
   - Expected impact and any suggested remediation.

We will acknowledge receipt, assess severity, and coordinate a fix before public disclosure.
