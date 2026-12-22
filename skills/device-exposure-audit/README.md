# Device Exposure Audit — v0.1.0

Agent Skills-compatible experimental audit that answers two questions after a suspicious event: does this device show evidence of compromise, and were the owner's credentials exposed? Instructions and identifiers are in English for portability; agents respond in the user's language unless another output language is requested.

## Install

### Via the open `skills` CLI

```sh
npx skills add lgzarturo/opinionated-skills \
  --skill device-exposure-audit
```

### Manual installation

Copy the entire `device-exposure-audit` directory into your agent's skill directory (for example `.agents/skills/` or `.claude/skills/`). For agents without native skill discovery, instruct them to read `SKILL.md` and follow its local references.

No global install, API key, database, or external Python package is required. Python 3.10+ is required to run the scripts and tests. Do not grant extra permissions automatically.

### Example request

> Use `device-exposure-audit`. I received a login code I did not request at 3:30 am. Check this computer read-only, tell me whether my email or password appear in breaches, and report what you could not verify. Ask before changing anything.

## CLI

Run from inside `skills/device-exposure-audit/`:

```sh
python scripts/device_audit.py assess assets/inventory.example.json --now 2030-03-10T16:00:00Z
python -m unittest discover -s tests -v
```

Real use (paths are illustrative):

```sh
python scripts/device_audit.py collect --out /path/outside/any/repo/inventory.json
python scripts/device_audit.py assess /path/outside/any/repo/inventory.json
python scripts/device_audit.py password
python scripts/device_audit.py correlate challenges.csv deliveries.csv --utc-offset -05:00
```

| Command | What it does | Side effects |
| --- | --- | --- |
| `collect` | Reads antimalware state, firewall, local accounts, autostart entries, browser extensions, and temp-folder scripts into one JSON inventory. | None. Refuses to overwrite an existing output file. |
| `assess` | Turns an inventory into findings (`high` to `info`) and an explicit list of unknowns. | None. |
| `password` | Prompts locally for a password and checks it against Pwned Passwords with k-anonymity. | One HTTPS request carrying five hash characters. |
| `correlate` | Pairs login-challenge timestamps with delivery timestamps and lists orphans and quiet-hours events. | None. |

The bundled `assets/inventory.example.json` is marked `"synthetic": true`. A real inventory contains usernames, paths, and extension lists: keep it out of repositories and tickets.

## Limitations

- Maturity is **`experimental`**: the Windows collector was exercised on a real machine; the macOS and Linux collectors are covered by parser unit tests only and have not been validated on those systems.
- It reads Microsoft Defender on Windows and detects ClamAV on Linux. Third-party antimalware and EDR products are not read, and macOS does not expose scan state.
- Findings are heuristics over configuration. They cannot detect fileless malware, a clean-looking infostealer, or a compromised browser profile, and a scan without detections is not proof of a clean device.
- Some checks need administrator rights. Without them the value is reported as unknown, never as a pass.
- The breach lookup for an email address is a manual step that discloses the address to a third party; the skill only automates the password check.
- A skill provides instructions, not hard sandboxing; permission enforcement depends on the host runtime and human review.

Methodology and references: see [references/platforms.md](references/platforms.md) and [references/exposure.md](references/exposure.md).
