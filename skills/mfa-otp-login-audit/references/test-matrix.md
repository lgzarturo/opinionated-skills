# Test matrix

Generic, provider-agnostic cases. Adapt IDs to the target; keep the coverage.
Status per case: PASS, FAIL, BLOCKED, NOT TESTED, N/A. `scripts/mfa_audit.py matrix`
checks that these IDs appear in `TEST_RESULTS.md`.

## A. Authentication and session (AUTH)

| ID | Case | Expected |
| --- | --- | --- |
| AUTH-01 | Valid credentials | OTP challenge starts; no session yet |
| AUTH-02 | Invalid password | Rejected; **no OTP sent**; generic message |
| AUTH-03 | Nonexistent user | Response indistinguishable from AUTH-02 (no enumeration) |
| AUTH-04 | OTP delivery | Code reaches the registered recipient |
| AUTH-05 | Correct OTP | Authenticated session established |
| AUTH-06 | Protected resource before OTP | Denied by the backend |
| AUTH-07 | Logout | Session invalidated per contract |
| AUTH-08 | New login after logout | Verification required again |

## B. OTP lifecycle (OTP)

| ID | Case | Expected |
| --- | --- | --- |
| OTP-01 | Wrong code | Rejected and counted |
| OTP-02 | Empty / malformed code | Controlled rejection |
| OTP-03 | Expired code | No access |
| OTP-04 | Reused (already approved) code | Cannot authenticate again |
| OTP-05 | Code bound to another account | No access |
| OTP-06 | Abandon / restart the challenge | State kept or invalidated per policy |
| OTP-07 | Resend | Behaves per documented lifecycle |
| OTP-08 | Repeated resends | Send limits apply |
| OTP-09 | Two legitimate challenges at once | No cross-binding of challenge, user or session |

## C. OTP lockout (OTP-L)

| ID | Case | Expected |
| --- | --- | --- |
| OTP-L01..L05 | Successive wrong codes | Reach the attempt limit |
| OTP-L06 | Attempt during the block | Cannot complete |
| OTP-L07 | Correct code during the block | Block still honored |
| OTP-L08 | Resend during the block | Does not clear the restriction |
| OTP-L09 | Attempt after the block | New valid challenge allowed |

Record generation time, the last failed attempt, and recovery. Determine whether
the block is measured from code generation (provider window) or from the last
failure (app-added).

## D. Password lockout (PWD)

| ID | Case | Expected |
| --- | --- | --- |
| PWD-01..05 | Wrong passwords | Counted |
| PWD-06 | Threshold reached | Temporary lock activates |
| PWD-07 | Correct password during lock | Access stays blocked |
| PWD-08 | New browser session during lock | Restriction persists (backend) |
| PWD-09 | After the lock period | Account can authenticate |
| PWD-10 | Successful login after lock | Counters reset per policy |

Measure the real threshold, lock duration, reset mechanism and scope. Note any
per-user override and any escalation to a permanent lock (and its DoS risk).

## E. Implementation security (SEC)

| ID | Control |
| --- | --- |
| SEC-01 | No user enumeration (status, message, timing) |
| SEC-02 | Limits enforced in the backend, not only the UI |
| SEC-03 | OTP challenge bound to identity and auth context |
| SEC-04 | No authorization before the OTP completes |
| SEC-05 | Approved verifications cannot be reused |
| SEC-06 | Password and OTP counters independent |
| SEC-07 | Lock consistency across backend instances |
| SEC-08 | Safe under concurrent requests / race conditions |
| SEC-09 | No credentials/OTP in logs, URLs or responses |
| SEC-10 | Safe exception handling; no stack traces; consistent HTTP vs result |
| SEC-11 | Session cookie/token security (HttpOnly, Secure, SameSite; storage) |
| SEC-12 | Safe handling of provider timeout/unavailability (fail secure) |
| SEC-13 | Abuse/cost protection on OTP sends |
| SEC-14 | Denial of service via account lockout |
| SEC-15 | Authentication event auditing and traceability |
| SEC-16 | MFA applied on the right interactive routes, not service-to-service |
