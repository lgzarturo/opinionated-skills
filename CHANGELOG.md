# Changelog

All notable changes to the `opinionated-skills` catalog and repository infrastructure will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). This repository uses two-level versioning: repository tags (`vX.Y.Z`) track catalog snapshots, while each skill tracks its own semantic version in `SKILL.md` (`metadata.version`).

## [Unreleased]

### Added

- Established repository foundation documentation (`README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`).
- Documented design principles, six-level quality standards, maturity lifecycle, two-level versioning, and five-phase migration roadmap under `docs/`.
- Added zero-dependency static validator (`tools/validate_skills.py`) enforcing Agent Skills specification compliance and skill self-containment.
- Added reference skill `engineering-effort-estimator` (`0.1.0`, `experimental`) with rubric, forecasting methodology, synthetic example assets, deterministic Python CLI (`scripts/estimate.py`), and unit test suite (`tests/test_estimate.py`).
- Added security skill `device-exposure-audit` (`0.1.0`, `experimental`): read-only device inventory for Windows, macOS, and Linux, deterministic assessment with explicit unknowns, k-anonymity breached-password check, and login-event correlation (`scripts/device_audit.py`, `tests/test_device_audit.py`).
- Added security skill `mfa-otp-login-audit` (`0.1.0`, `experimental`): evidence-driven audit of an email/SMS OTP login (Twilio Verify + SendGrid) across a real browser, provider consoles, and source, with a deterministic helper (`scripts/mfa_audit.py`: scaffold, redact, matrix, dns-auth) and unit tests (`tests/test_mfa_audit.py`).
