# Exposure Reference

How to check whether credentials leaked, whether an account was accessed, and whether a suspicious login event really happened.

## 1. Breach Lookup (Email or Domain)

Looking up an address discloses it to the lookup service. Ask first; the owner may prefer to do it in their own browser.

- **Single address:** a breach-notification service such as Have I Been Pwned. Record each breach name, date, and the data classes exposed. A breach that exposed only contact data does not explain a stolen password; one that exposed passwords or appears in stealer logs does.
- **Organization domain:** the owner or an administrator verifies the domain with the service (DNS record) to list every affected address. Prefer this for corporate accounts.

## 2. Breached-Password Check

The owner runs this in their own terminal:

```sh
python scripts/device_audit.py password
```

The prompt hides input. Only the first five characters of the SHA-1 hash leave the machine (k-anonymity range query with response padding); the password and full hash are never sent, printed, or stored. Check the current password and the previous ones.

| Result | Meaning |
| --- | --- |
| `found_in_breaches: true` | The password is in public corpora. Treat it as known to attackers and replace it everywhere it was used. |
| `found_in_breaches: false` | It is not in the public corpus. This does not rule out phishing, a keylogger, or a private stealer log. |

Then ask where else the same password was used and have the owner replace it there too.

## 3. Account Review Checklist

For the identity provider and mailbox behind the affected account, the owner reviews (or shows) each item. Unrecognized entries are evidence.

1. Devices and sessions currently signed in.
2. Recent security activity: sign-ins, locations, alerts, password and recovery changes.
3. Mail forwarding addresses and filters that forward, delete, or archive.
4. Delegated or shared mailbox access.
5. Third-party applications with granted access.
6. App passwords and legacy protocol access.
7. Recovery email and phone.

Remediation, each with the owner's confirmation: sign out all sessions, revoke unknown grants, rotate the password from a trusted device, and move the second factor to a phishing-resistant method (passkey or hardware security key).

## 4. Reconstructing a Login Event

Applies when the owner operates the service that sent the alert (for example a one-time code that arrived unexpectedly). Use read-only access.

**Sources to compare:**

- The service's own authentication records: challenge or login attempts with timestamp, account, source IP, user agent, and whether the challenge was consumed.
- The delivery provider's records: every message sent to the address, with send time and status.
- The account record: last password change, last successful login, lock or failed-attempt counters.

**Correlate:** export both sides to CSV with an ISO-8601 timestamp column (timestamps without an offset are read as UTC) and run:

```sh
python scripts/device_audit.py correlate challenges.csv deliveries.csv \
  --challenge-column created_at --delivery-column sent_at \
  --tolerance-seconds 5 --quiet-hours 00:00-06:00 --utc-offset -05:00
```

**Interpretation:**

| Observation | Reading |
| --- | --- |
| Every delivery matches a challenge the owner recognizes | The messages came from the owner's own activity. |
| A challenge the owner did not start, not consumed | Someone had the valid password; the second factor held. Rotate the password and look for the leak source. |
| A challenge the owner did not start, consumed | Unauthorized access occurred. Escalate to incident response and review what the session did. |
| A delivery with no challenge | The service's records are incomplete or another system sends on its behalf. Find the sender before concluding. |
| A challenge with no delivery | Delivery failed or the provider export is filtered. Check the provider's retention window. |
| No event in the reported time window on either side | The observation is not corroborated: consider another sender, a delayed message, a different date, or an event older than the retention window. |

**Limits to state in the report:** deleted messages cannot be recovered from the mailbox; provider logs have retention windows; a missing source IP or user agent in the service's records removes attribution; an empty result from a log source proves nothing unless that source is confirmed to receive those events.
