# Twilio Verify and SendGrid audit (read-only)

Confirm configuration directly and separate provider-native behavior from
app-added restrictions. Capture configuration identifiers only — never Auth
Tokens, API keys or other secrets. Do not click Update/Save.

## Twilio Verify

Check in the Verify service:

- **Environment separation.** One service shared across environments is a finding; prefer a separate Verify service per environment.
- **Code configuration.** Code length and whether custom (predictable) codes are enabled; expect random codes.
- **Channels.** Only the channel in use should be enabled. SMS/Voice/WhatsApp left on but unused widen the abuse/toll-fraud surface if credentials leak.
- **Fraud Guard / Geo permissions.** Protection level and allowed geographies for the enabled channels.
- **Email integration.** The mailer links to SendGrid (a mailer SID).
- **Observability.** Whether Verify events/webhooks are subscribed for the app's own auditing; verification logs.
- **Balance.** A near-empty balance threatens delivery (availability).

### Provider-native limits (verify against the official docs on the day)

- Code lifetime default is 10 minutes (configurable 2 min–24 h via support).
- A single verification allows a fixed number of check attempts (commonly 5);
  exceeding it returns HTTP 429 (error 60202) and the verification is no longer
  checkable until it expires — a new verification must be created.
- Send limits exist (error 60203). Status-check calls have their own per-minute/
  hour/day caps.

So an "N failed OTP attempts then a block" behavior is often the provider's
native 5-checks-per-verification limit within the code's lifetime window, surfaced
by the app as a rate-limited response — not a separate app lock. Say which it is.

Primary docs to consult: Verify rate limits and timeouts, Verification and
Verification Check APIs, error codes 60202/60203/60431, Verify with SendGrid, and
secure-credentials guidance.

## SendGrid

- **Domain authentication.** Verified sending domain (SPF + DKIM). Confirm DMARC
  separately on the organizational domain: `scripts/mfa_audit.py dns-auth <domain>`
  — report the policy (`p=none|quarantine|reject`). `p=reject` is strongest.
- **API keys.** Least privilege: the Verify mailer key should have Mail Send only,
  not full access. Read the slider positions carefully — the handle at the left is
  No Access; the other ticks are just marks.
- **Deliverability.** Activity feed, bounces/blocks (a permanent bounce can make an
  account unable to receive OTPs), link branding and reverse DNS (minor), and
  whether click/open tracking is on for transactional OTP mail (unnecessary).
- **Template.** The dynamic template and the variables it uses; confirm it does
  not expose more than needed.

Primary docs: API Keys and least privilege, domain authentication (SPF/DKIM/DMARC),
dynamic templates, account security, email activity feed.
