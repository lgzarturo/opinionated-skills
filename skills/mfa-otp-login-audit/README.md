# MFA OTP Login Audit

Evidence-driven audit of a web login that uses two-step verification with an
email or SMS one-time passcode (OTP) via Twilio Verify and SendGrid. Generic and
provider-agnostic; it asks every requirement before touching the login, drives a
real browser (Claude in Chrome, a Codex browser extension, or an in-app browser),
captures sanitized HTTP contracts, inspects the providers read-only, and reviews
source when available.

It verifies the controls that matter: invalid credentials never send an OTP, no
resource is authorized before the OTP, OTP and password lockouts and recovery
behave correctly and are enforced in the backend, the session token is stored and
scoped safely, provider configuration (SPF/DKIM/DMARC, least-privilege keys) is
sound, and dependencies are current. It also helps investigate an unexpected OTP
email.

## Install

```sh
npx skills add lgzarturo/opinionated-skills --skill mfa-otp-login-audit
```

## Use

Start the audit and answer the Phase 0 questions
([SKILL.md](SKILL.md)). Then:

```sh
python scripts/mfa_audit.py scaffold --out <audit-dir>
python scripts/mfa_audit.py redact <file> [--write <redacted-file>]
python scripts/mfa_audit.py matrix <audit-dir>/TEST_RESULTS.md
python scripts/mfa_audit.py dns-auth <sending-domain>
```

## Layout

- `SKILL.md` — guardrails, requirements, workflow, verdict.
- `references/` — methodology, test matrix, browser tooling, Twilio/SendGrid checklist, deliverables.
- `assets/` — sanitized HTTP interceptor and lockout drivers, example requirements.
- `scripts/mfa_audit.py` — scaffold, redact, matrix, dns-auth (stdlib only).
- `tests/` — deterministic unit tests.

## Safety

Owner-authorized only. The user enters the OTP and submits the real password; the
skill never handles real secrets, keeps them out of reports, inspects consoles
read-only, and does not implement fixes until findings and scope are approved.
