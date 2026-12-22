# Methodology

Four evidence sources, combined. Prefer the most direct one for each claim and
state when a conclusion rests on inference.

## 1. Black-box, in the browser

Drive the real login and read what the backend actually returns, not just the UI.

- **HTTP contracts.** Install the sanitized interceptor (`assets/http-interceptor.js`) before the first request, then exercise the flow. It records method, path, status, request field names and a shape of the response — never values. This separates frontend behavior from backend enforcement (a UI that hides a control is not the control).
- **Client state.** Read cookie names (not values), `localStorage`/`sessionStorage` keys and lengths to locate the session token and the intermediate (pre-OTP) state. If the session token is a JWT, decode only the header and `iat`/`exp` (never the signature or sensitive claims) to get the algorithm and lifetime.
- **Direct probes.** Call a protected endpoint with no auth and with cookies only to confirm the backend rejects it (SEC-02/SEC-04). Respect CORS; a credentialed cross-origin rejection is itself a signal.

The interceptor output can trip a client-side secret filter if it echoes token-like values; return key names, lengths and shapes, not raw bodies or cookie values.

## 2. Provider consoles (read-only)

With access, confirm Twilio Verify and SendGrid configuration directly and
separate provider-native limits from app-added ones. See
[twilio-sendgrid.md](twilio-sendgrid.md).

## 3. Source review

With the repository, read the auth filter, session/JWT utility, password policy,
lockout policy and the Twilio/SendGrid integration. The server-side code settles
questions black-box testing can only infer: the exact lockout threshold and
duration, whether MFA runs before or after password validation, token lifetime
and revocation, and whether a permanent lock is reachable by failed logins.

## 4. Dependencies

Identify the resolved versions (a framework BOM may override a library's declared
version — confirm with the build tool, e.g. `./gradlew <module>:dependencies`).
Cross-check against GHSA/OSV/NVD and assess reachability; a version appearing in a
CVE database is not a confirmed, exploitable finding on its own.

## How Phase 0 answers shape scope

- **Production vs staging.** On production, lockout tests lock the real user; pace them and never force a permanent lock. A "use staging/test accounts" policy that conflicts with being pointed at production is a finding to surface before acting.
- **Destructive consent.** Without it, run only non-destructive cases (happy path, negatives, enumeration, intermediate-state authorization, SEC checks that do not lock).
- **Console/source access.** Absent, mark the configuration and dependency sections NOT TESTED / documentation-only; do not guess.

## Investigating an unexpected OTP

If the trigger is "a user received an OTP they did not request": AUTH-02 is the
decisive test. If a wrong password sends no OTP, then receiving an OTP implies
valid credentials were submitted — a likely credential leak/reuse/phishing, since
an effective lockout rules out online brute force. If the OTP challenge records
the client IP and user-agent, those are the forensic lead. MFA still contains the
account unless the attacker also controls the inbox and completes the code.

## Online password-guessing resistance

Resistance = password policy entropy x account lockout x per-IP rate limiting x
no enumeration. Quantify it: with an N-attempt lockout for T minutes, an attacker
gets ~N guesses per T, which makes online brute force infeasible against any
non-trivial password and points compromise toward offline vectors.
