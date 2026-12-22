"""Deterministic unit tests for mfa-otp-login-audit (offline only)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import mfa_audit as ma  # noqa: E402


class ScaffoldTests(unittest.TestCase):
    def test_scaffold_creates_deliverables_and_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit"
            created = ma.scaffold(out)
            for name in ma.DELIVERABLES:
                self.assertTrue((out / name).is_file(), name)
            self.assertTrue((out / "evidence").is_dir())
            self.assertTrue((out / "http").is_dir())
            self.assertIn("AUDIT_REPORT.md", created)

    def test_scaffold_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit"
            ma.scaffold(out)
            (out / "AUDIT_REPORT.md").write_text("keep me", encoding="utf-8")
            second = ma.scaffold(out)
            self.assertNotIn("AUDIT_REPORT.md", second)
            self.assertEqual((out / "AUDIT_REPORT.md").read_text(encoding="utf-8"), "keep me")


class RedactTests(unittest.TestCase):
    def test_redacts_jwt(self) -> None:
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhYmMifQ.c2lnbmF0dXJlX3ZhbHVl"
        red, counts = ma.redact_text(f"token={jwt}")
        self.assertNotIn(jwt, red)
        self.assertEqual(counts.get("jwt"), 1)

    def test_redacts_sendgrid_key(self) -> None:
        key = "SG.abcdefabcdefabcdefabcd.ABCDEFABCDEFABCDEFABCDEFABCDEFABCDEFABCDEFabc"
        red, counts = ma.redact_text(key)
        self.assertNotIn(key, red)
        self.assertEqual(counts.get("sendgrid-key"), 1)

    def test_redacts_twilio_account_sid(self) -> None:
        sid = "AC" + "0" * 32
        red, counts = ma.redact_text(f"sid {sid}")
        self.assertNotIn(sid, red)
        self.assertEqual(counts.get("twilio-account-sid"), 1)

    def test_redacts_secret_assignment_keeps_key(self) -> None:
        red, counts = ma.redact_text('password: "SuperSecret123!"')
        self.assertIn("password", red)
        self.assertNotIn("SuperSecret123!", red)
        self.assertEqual(counts.get("secret-assignment"), 1)

    def test_redacts_otp_in_context_only(self) -> None:
        red, counts = ma.redact_text("your code is 482913")
        self.assertNotIn("482913", red)
        self.assertEqual(counts.get("otp-code"), 1)

    def test_leaves_plain_numbers_untouched(self) -> None:
        red, counts = ma.redact_text("the invoice total was 482913 pesos")
        self.assertIn("482913", red)
        self.assertNotIn("otp-code", counts)

    def test_leaves_config_sids_untouched(self) -> None:
        # Verify service SID (VA...) and SendGrid mailer SID (MD...) are config ids, not secrets.
        va = "VA" + "a" * 32
        red, _ = ma.redact_text(va)
        self.assertIn(va, red)


class MatrixTests(unittest.TestCase):
    def test_counts_statuses_and_missing(self) -> None:
        text = (
            "| AUTH-01 | login | ok | 200 | PASS |\n"
            "| OTP-L05 | wrong code | blocked | 429 | PASS |\n"
            "| SEC-11 | token storage | localStorage | FAIL |\n"
        )
        summary = ma.parse_results_matrix(text)
        self.assertEqual(summary["status_counts"].get("PASS"), 2)
        self.assertEqual(summary["status_counts"].get("FAIL"), 1)
        self.assertIn("PWD-06", summary["missing_required"])
        self.assertNotIn("AUTH-01", summary["missing_required"])
        self.assertLess(summary["coverage_pct"], 100.0)


class DmarcTests(unittest.TestCase):
    def test_parses_reject_policy(self) -> None:
        rec = "v=DMARC1; p=reject; pct=100; rua=mailto:x@example.com"
        parsed = ma.parse_dmarc(rec)
        self.assertEqual(parsed.get("p"), "reject")
        self.assertEqual(parsed.get("pct"), "100")

    def test_empty_on_non_dmarc(self) -> None:
        self.assertEqual(ma.parse_dmarc("v=spf1 include:example.com ~all"), {})


if __name__ == "__main__":
    unittest.main()
