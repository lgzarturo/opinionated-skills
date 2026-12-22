# Deliverables

`scripts/mfa_audit.py scaffold --out <dir>` creates these files and the
`evidence/` and `http/` folders. Fill them as you go; keep secrets out (run
`scripts/mfa_audit.py redact` over evidence first).

| File | Content |
| --- | --- |
| `REFERENCES.md` | Official docs consulted: id, URL, date, sections, requirement/recommendation, implication, related cases. Tag each as [REQUIREMENT], [PROVIDER-LIMIT], [RECOMMENDATION] or [STANDARD]. |
| `AUTH_FLOW.md` | Endpoints and HTTP contracts, a sequence diagram, and the state machine. |
| `TEST_PLAN.md` | Environment, accounts, execution order, the case matrix, and the password brute-force analysis. |
| `TEST_RESULTS.md` | One row per case (see below). |
| `CONFIGURATION_AUDIT.md` | Twilio Verify and SendGrid findings. |
| `SECURITY_FINDINGS.md` | Findings with severity and surgical fixes; confirmed positive controls; residuals. |
| `AUDIT_REPORT.md` | Executive + technical conclusion with the single verdict. |
| `evidence/` | Sanitized screenshots and logs, named by case (e.g. `AUTH-01-ui.png`). |
| `http/` | Sanitized request/response notes per case. |

## TEST_RESULTS row

```
| ID | Precondition | Action | Expected | Observed | HTTP | UI message | Evidence | Reference | Status | Severity |
```

Status: PASS, FAIL, BLOCKED, NOT TESTED, N/A. Do not mark PASS without evidence.
Distinguish executed tests, blocked-by-access tests, and documentation/static
review. Validate coverage with `scripts/mfa_audit.py matrix TEST_RESULTS.md`.

## Finding entry

Each finding: evidence, severity, affected cases/controls, a surgical
recommendation, and residual risk. Separate confirmed findings from observations
to investigate. A per-case detail is only as strong as its evidence or its named
limitation.

## Verdict (AUDIT_REPORT.md)

Exactly one: APPROVED, APPROVED WITH OBSERVATIONS, NOT APPROVED, or INCONCLUSIVE.
List limitations explicitly (production-only, no staging, destructive cases
skipped, access not granted). Recommend fixes ordered by impact and urgency, and
do not implement them until the owner approves findings and scope.
