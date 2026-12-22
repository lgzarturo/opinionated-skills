#!/usr/bin/env python3
"""Deterministic helpers for the mfa-otp-login-audit skill.

Four subcommands, zero external dependencies, Python 3.10+ stdlib only:

  scaffold  Create the audit deliverable skeleton (reports + folders).
  redact    Find and mask likely secrets (JWT, tokens, OTP codes, keys) in a file.
  matrix    Summarize a TEST_RESULTS matrix: case coverage and status counts.
  dns-auth  Check SPF / DMARC of a sending domain over DNS-over-HTTPS (network).

Only `dns-auth` uses the network (dns.google). Everything else is offline and
pure. No argument is ever an executable; files are only read or written as text.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any
import urllib.parse
import urllib.request

MAX_INPUT_BYTES = 8 * 1024 * 1024

# --- Deliverable skeleton -------------------------------------------------

DELIVERABLES: dict[str, str] = {
    "REFERENCES.md": "# REFERENCES.md\n\nOfficial documentation consulted. Columns: id, url, "
    "consulted-on, sections, requirement/recommendation, implication, related cases. "
    "Tag each as [REQUIREMENT], [PROVIDER-LIMIT], [RECOMMENDATION] or [STANDARD].\n",
    "AUTH_FLOW.md": "# AUTH_FLOW.md\n\nReconstructed authentication flow: endpoints, HTTP "
    "contracts (method, path, status, request keys, response shape), a sequence diagram, "
    "and the state machine (unauthenticated, credentials rejected, OTP pending, OTP invalid, "
    "OTP expired, OTP blocked, account locked, authenticated).\n",
    "TEST_PLAN.md": "# TEST_PLAN.md\n\nReproducible plan: environment, account(s), execution "
    "order, and the case matrix. Include the online password brute-force analysis "
    "(policy x lockout x rate-limit).\n",
    "TEST_RESULTS.md": "# TEST_RESULTS.md\n\nPer-case results. Each row: ID | action | expected "
    "| observed | HTTP | UI message | evidence | reference | status | severity. "
    "Status is one of PASS, FAIL, BLOCKED, NOT TESTED, N/A.\n",
    "CONFIGURATION_AUDIT.md": "# CONFIGURATION_AUDIT.md\n\nTwilio Verify and SendGrid "
    "configuration (read-only): service, code length/TTL, channels, rate limits, email "
    "integration, SPF/DKIM/DMARC, API-key least privilege, activity/deliverability.\n",
    "SECURITY_FINDINGS.md": "# SECURITY_FINDINGS.md\n\nFindings with evidence, severity and "
    "surgical recommendations; confirmed positive controls; residual/limitations.\n",
    "AUDIT_REPORT.md": "# AUDIT_REPORT.md\n\nExecutive and technical conclusion. Verdict: "
    "APPROVED / APPROVED WITH OBSERVATIONS / NOT APPROVED / INCONCLUSIVE. Prioritized "
    "recommendations. Scope and limitations.\n",
}

SUBDIRS = ("evidence", "http")


def scaffold(out_dir: Path) -> list[str]:
    """Create the deliverable files and folders under out_dir. Never overwrites."""
    out_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    for sub in SUBDIRS:
        d = out_dir / sub
        d.mkdir(exist_ok=True)
        keep = d / ".gitkeep"
        if not keep.exists():
            keep.write_text("", encoding="utf-8")
            created.append(keep.relative_to(out_dir).as_posix())
    for name, header in DELIVERABLES.items():
        f = out_dir / name
        if not f.exists():
            f.write_text(header, encoding="utf-8")
            created.append(name)
    return sorted(created)


# --- Secret redaction -----------------------------------------------------

# Order matters: more specific patterns first so they win the match.
_REDACTIONS: list[tuple[str, re.Pattern[str]]] = [
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\b")),
    ("sendgrid-key", re.compile(r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\b")),
    ("twilio-account-sid", re.compile(r"\bAC[0-9a-fA-F]{32}\b")),
    ("bearer-token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}")),
]

# key=value / key: value secret assignments (value masked, key kept).
_KV_SECRET = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|auth[_-]?token|access[_-]?token"
    r"|refresh[_-]?token|client[_-]?secret|jwt[_-]?secret)\b(\s*[:=]\s*)(?:\"|')?([^\s\"',}]+)"
)

# OTP/verification codes stated near a code keyword (digits masked).
_OTP_IN_CONTEXT = re.compile(
    r"(?i)\b(otp|code|c[oó]digo|verification\s+code|one[-\s]?time)\b([^\n\d]{0,24})(\d{4,8})\b"
)


def redact_text(text: str) -> tuple[str, dict[str, int]]:
    """Return (redacted_text, {finding_type: count}). Pure and deterministic."""
    counts: dict[str, int] = {}

    def _bump(kind: str, n: int = 1) -> None:
        if n:
            counts[kind] = counts.get(kind, 0) + n

    for kind, pattern in _REDACTIONS:
        def _sub(_m: re.Match[str], _k: str = kind) -> str:
            _bump(_k)
            return f"[REDACTED:{_k}]"

        text = pattern.sub(_sub, text)

    def _kv(m: re.Match[str]) -> str:
        _bump("secret-assignment")
        return f"{m.group(1)}{m.group(2)}[REDACTED:value]"

    text = _KV_SECRET.sub(_kv, text)

    def _otp(m: re.Match[str]) -> str:
        _bump("otp-code")
        return f"{m.group(1)}{m.group(2)}[REDACTED:otp]"

    text = _OTP_IN_CONTEXT.sub(_otp, text)
    return text, counts


# --- Results matrix -------------------------------------------------------

_CASE_ID = re.compile(r"\b([A-Z]{2,5}-[A-Z]?\d{1,2})\b")
_STATUS = re.compile(r"\b(PASS|FAIL|BLOCKED|NOT TESTED|N/A)\b")

REQUIRED_CASES: tuple[str, ...] = (
    *(f"AUTH-{i:02d}" for i in range(1, 9)),
    *(f"OTP-{i:02d}" for i in range(1, 10)),
    *(f"OTP-L{i:02d}" for i in range(1, 10)),
    *(f"PWD-{i:02d}" for i in range(1, 11)),
    *(f"SEC-{i:02d}" for i in range(1, 17)),
)


def parse_results_matrix(text: str) -> dict[str, Any]:
    """Summarize case coverage and status counts from a TEST_RESULTS markdown table."""
    found: dict[str, str | None] = {}
    status_counts: dict[str, int] = {}
    for line in text.splitlines():
        ids = _CASE_ID.findall(line)
        if not ids:
            continue
        status_match = _STATUS.search(line)
        status = status_match.group(1) if status_match else None
        if status:
            status_counts[status] = status_counts.get(status, 0) + 1
        for cid in ids:
            # First status seen for an id wins; keep any later non-null status.
            if cid not in found or (found[cid] is None and status):
                found[cid] = status
    missing = [c for c in REQUIRED_CASES if c not in found]
    return {
        "cases_found": len(found),
        "status_counts": dict(sorted(status_counts.items())),
        "required_total": len(REQUIRED_CASES),
        "missing_required": missing,
        "coverage_pct": round(100 * (len(REQUIRED_CASES) - len(missing)) / len(REQUIRED_CASES), 1),
    }


# --- Email authentication (DNS) -------------------------------------------

def parse_dmarc(txt: str) -> dict[str, str]:
    """Parse a DMARC TXT record into a tag map. Pure and deterministic."""
    out: dict[str, str] = {}
    if "v=DMARC1" not in txt.replace(" ", ""):
        return out
    for part in txt.split(";"):
        part = part.strip()
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().lower()] = v.strip()
    return out


def _doh_txt(name: str, timeout: float = 10.0) -> list[str]:
    """Fetch TXT records for name via dns.google DoH JSON. Network access."""
    query = urllib.parse.urlencode({"name": name, "type": "TXT"})
    url = f"https://dns.google/resolve?{query}"
    req = urllib.request.Request(url, headers={"accept": "application/dns-json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (https only, fixed host)
        data = json.loads(resp.read(MAX_INPUT_BYTES).decode("utf-8"))
    records: list[str] = []
    for ans in data.get("Answer", []):
        value = str(ans.get("data", "")).strip()
        if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
            value = value[1:-1]
        records.append(value.replace('" "', ""))
    return records


def dns_auth(domain: str, timeout: float = 10.0) -> dict[str, Any]:
    """Report SPF presence and DMARC policy for a sending domain."""
    domain = domain.strip().lower().rstrip(".")
    spf = [r for r in _doh_txt(domain, timeout) if r.lower().startswith("v=spf1")]
    dmarc_records = [r for r in _doh_txt(f"_dmarc.{domain}", timeout) if "v=DMARC1" in r.replace(" ", "")]
    dmarc = parse_dmarc(dmarc_records[0]) if dmarc_records else {}
    return {
        "domain": domain,
        "spf_present": bool(spf),
        "spf": spf[0] if spf else None,
        "dmarc_present": bool(dmarc_records),
        "dmarc_policy": dmarc.get("p"),
        "dmarc_pct": dmarc.get("pct", "100" if dmarc else None),
        "dmarc": dmarc_records[0] if dmarc_records else None,
    }


# --- CLI ------------------------------------------------------------------

def _read_text(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"error: not a file: {path}")
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise SystemExit(f"error: file too large (> {MAX_INPUT_BYTES} bytes): {path}")
    return path.read_text(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic helpers for mfa-otp-login-audit.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scaffold = sub.add_parser("scaffold", help="Create the deliverable skeleton.")
    p_scaffold.add_argument("--out", type=Path, required=True, help="Output directory.")

    p_redact = sub.add_parser("redact", help="Mask likely secrets in a file.")
    p_redact.add_argument("file", type=Path)
    p_redact.add_argument("--write", type=Path, help="Write redacted copy to this path.")

    p_matrix = sub.add_parser("matrix", help="Summarize a TEST_RESULTS matrix.")
    p_matrix.add_argument("file", type=Path)

    p_dns = sub.add_parser("dns-auth", help="Check SPF/DMARC of a domain (network).")
    p_dns.add_argument("domain")

    args = parser.parse_args(argv)

    if args.command == "scaffold":
        created = scaffold(args.out)
        print(json.dumps({"out": str(args.out), "created": created}, indent=2))
        return 0

    if args.command == "redact":
        redacted, counts = redact_text(_read_text(args.file))
        if args.write:
            args.write.write_text(redacted, encoding="utf-8")
        print(json.dumps({"findings": dict(sorted(counts.items())),
                          "written": str(args.write) if args.write else None}, indent=2))
        return 0

    if args.command == "matrix":
        print(json.dumps(parse_results_matrix(_read_text(args.file)), indent=2))
        return 0

    if args.command == "dns-auth":
        try:
            print(json.dumps(dns_auth(args.domain), indent=2))
        except Exception as exc:  # noqa: BLE001 - surface network/parse errors cleanly
            print(json.dumps({"error": str(exc)[:200]}, indent=2))
            return 1
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
