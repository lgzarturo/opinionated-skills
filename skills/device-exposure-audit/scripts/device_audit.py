#!/usr/bin/env python3
"""Read-only device inventory, deterministic assessment, breached-password
check, and authentication-event correlation for device-exposure-audit.

Zero external dependencies; requires Python 3.10+.
Only the `password` command uses the network (api.pwnedpasswords.com).
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, time, timedelta, timezone
import getpass
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any
import urllib.error
import urllib.request

SCHEMA_VERSION = 1

FULL_SCAN_MAX_AGE_DAYS = 30
SIGNATURE_MAX_AGE_DAYS = 7

SUBPROCESS_TIMEOUT_SECONDS = 90
MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_HASH_BYTES = 50 * 1024 * 1024
TEMP_SCAN_MAX_DEPTH = 2
TEMP_SCAN_LIMIT = 200
HEAD_BYTES = 160

SCRIPT_EXTENSIONS = {
    ".bat",
    ".cmd",
    ".command",
    ".hta",
    ".js",
    ".jse",
    ".ps1",
    ".py",
    ".scr",
    ".sh",
    ".vbe",
    ".vbs",
    ".wsf",
}

BROAD_HOST_PATTERNS = {"<all_urls>", "*://*/*", "http://*/*", "https://*/*"}
STORE_UPDATE_HOSTS = ("clients2.google.com", "edge.microsoft.com")
FIREFOX_STORE_PREFIX = "https://addons.mozilla.org/"
BROAD_EXCLUSION_NAMES = {"appdata", "desktop", "documents", "downloads", "temp", "tmp"}
LINUX_ADMIN_GROUPS = {"admin", "sudo", "wheel"}
LINUX_NO_LOGIN_SHELLS = ("/nologin", "/false", "/sync", "/shutdown", "/halt")

SUSPICIOUS_COMMAND_PATTERNS = (
    (re.compile(r"-e(nc|ncodedcommand)?\s+[A-Za-z0-9+/=]{40,}", re.IGNORECASE), "encoded PowerShell command"),
    (re.compile(r"\bmshta(\.exe)?\b", re.IGNORECASE), "mshta launcher"),
    (re.compile(r"\bregsvr32(\.exe)?\b.*\b(https?:|scrobj)", re.IGNORECASE), "regsvr32 remote scriptlet"),
    (re.compile(r"\b(wscript|cscript)(\.exe)?\b", re.IGNORECASE), "script host launcher"),
    (re.compile(r"(\\temp\\|\\tmp\\|/tmp/|/var/tmp/|\\downloads\\|/downloads/)", re.IGNORECASE), "runs from a temp or downloads folder"),
    (re.compile(r"\b(curl|wget)\b.*\|\s*(ba|z)?sh\b", re.IGNORECASE), "pipes a download into a shell"),
)

LOCALE_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
FRACTION_RE = re.compile(r"\.(\d{1,6})\d*")
OFFSET_RE = re.compile(r"^([+-])(\d{2}):?(\d{2})$")
QUIET_RE = re.compile(r"^(\d{2}):(\d{2})-(\d{2}):(\d{2})$")
HEX5_RE = re.compile(r"^[0-9A-F]{5}$")

WINDOWS_COLLECT_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
function T($d) { if ($d) { ([datetime]$d).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ') } else { $null } }
$o = [ordered]@{}
$o.elevated = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$s = Get-MpComputerStatus
if ($s) { $o.status = [ordered]@{ realtime = $s.RealTimeProtectionEnabled; tamper = $s.IsTamperProtected; signatures = (T $s.AntivirusSignatureLastUpdated); full_scan = (T $s.FullScanEndTime); quick_scan = (T $s.QuickScanEndTime) } }
$p = Get-MpPreference
if ($p) { $o.exclusions = [ordered]@{ paths = @($p.ExclusionPath); extensions = @($p.ExclusionExtension); processes = @($p.ExclusionProcess) } }
$o.detections = @(Get-MpThreatDetection | ForEach-Object { [ordered]@{ threat_id = "$($_.ThreatID)"; detected_at = (T $_.InitialDetectionTime); resources = @($_.Resources) } })
$o.firewall = @(Get-NetFirewallProfile | ForEach-Object { [ordered]@{ name = $_.Name; enabled = ("$($_.Enabled)" -eq 'True') } })
$admins = @(Get-LocalGroupMember -SID 'S-1-5-32-544' | ForEach-Object { "$($_.SID)" })
$o.users = @(Get-LocalUser | ForEach-Object { [ordered]@{ name = $_.Name; enabled = $_.Enabled; password_required = $_.PasswordRequired; last_logon = (T $_.LastLogon); sid = "$($_.SID)"; is_admin = ($admins -contains "$($_.SID)") } })
$o.startup = @(Get-CimInstance Win32_StartupCommand | ForEach-Object { [ordered]@{ name = $_.Name; command = $_.Command; location = $_.Location } })
$o.tasks = @(Get-ScheduledTask | Where-Object { $_.TaskPath -notlike '\Microsoft\*' -and $_.State -ne 'Disabled' } | ForEach-Object { [ordered]@{ name = $_.TaskName; location = $_.TaskPath; command = (($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)".Trim() }) -join '; ') } })
$o | ConvertTo-Json -Depth 6 -Compress
"""


class AuditError(Exception):
    """Raised for invalid user input or unusable data."""


# --------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------


def parse_ts(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp into an aware UTC datetime; naive means UTC."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace(" ", "T", 1)
    if text[-1] in ("Z", "z"):
        text = text[:-1] + "+00:00"
    text = FRACTION_RE.sub(lambda m: "." + m.group(1).ljust(6, "0"), text, count=1)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run(argv: list[str]) -> tuple[int | None, str]:
    """Run a fixed argument vector without a shell; never raises."""
    try:
        done = subprocess.run(
            argv,
            capture_output=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return done.returncode, done.stdout.decode("utf-8", errors="replace")


def tri_state(text: str, true_marker: str, false_marker: str) -> bool | None:
    lowered = text.lower()
    if false_marker.lower() in lowered:
        return False
    if true_marker.lower() in lowered:
        return True
    return None


def read_json_file(path: Path) -> Any:
    """Read a bounded JSON file; returns None when missing, oversized, or invalid."""
    try:
        if not path.is_file() or path.stat().st_size > MAX_JSON_BYTES:
            return None
        return json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, ValueError):
        return None


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def normalize_path(value: str) -> str:
    return value.replace("\\", "/").rstrip("/").lower()


# --------------------------------------------------------------------------
# Browser extensions
# --------------------------------------------------------------------------


def resolve_extension_name(ext_dir: Path, manifest: dict[str, Any]) -> str | None:
    name = manifest.get("name")
    if not isinstance(name, str) or not name.strip():
        return None
    if not (name.startswith("__MSG_") and name.endswith("__")):
        return name.strip()
    key = name[6:-2].lower()
    candidates = [manifest.get("default_locale"), "en", "en_US"]
    for locale in candidates:
        # default_locale comes from untrusted extension data: reject separators.
        if not isinstance(locale, str) or not LOCALE_RE.match(locale):
            continue
        messages = read_json_file(ext_dir / "_locales" / locale / "messages.json")
        if not isinstance(messages, dict):
            continue
        for msg_key, entry in messages.items():
            if isinstance(msg_key, str) and msg_key.lower() == key and isinstance(entry, dict):
                message = entry.get("message")
                if isinstance(message, str) and message.strip():
                    return message.strip()
    return None


def manifest_host_patterns(manifest: dict[str, Any]) -> list[str]:
    patterns: list[str] = []
    for key in ("permissions", "host_permissions"):
        patterns.extend(p for p in as_list(manifest.get(key)) if isinstance(p, str))
    for script in as_list(manifest.get("content_scripts")):
        if isinstance(script, dict):
            patterns.extend(p for p in as_list(script.get("matches")) if isinstance(p, str))
    return patterns


def scan_chromium(user_data: Path, browser: str) -> list[dict[str, Any]]:
    """List installed extensions for every profile under a Chromium user-data dir."""
    found: list[dict[str, Any]] = []
    if not user_data.is_dir():
        return found
    for profile in sorted(p for p in user_data.iterdir() if (p / "Extensions").is_dir()):
        for ext in sorted(p for p in (profile / "Extensions").iterdir() if p.is_dir()):
            versions = sorted(v for v in ext.iterdir() if (v / "manifest.json").is_file())
            if not versions:
                continue
            ext_dir = versions[-1]
            manifest = read_json_file(ext_dir / "manifest.json")
            if not isinstance(manifest, dict):
                continue
            update_url = manifest.get("update_url")
            patterns = manifest_host_patterns(manifest)
            found.append(
                {
                    "browser": browser,
                    "profile": profile.name,
                    "id": ext.name,
                    "name": resolve_extension_name(ext_dir, manifest),
                    "version": str(manifest.get("version", "")) or None,
                    "broad_host_access": any(p in BROAD_HOST_PATTERNS for p in patterns),
                    "from_store": (
                        any(host in update_url for host in STORE_UPDATE_HOSTS)
                        if isinstance(update_url, str)
                        else False
                    ),
                }
            )
    return found


def scan_firefox(profiles_dir: Path) -> list[dict[str, Any]]:
    """List user-installed Firefox add-ons from each profile's extensions.json."""
    found: list[dict[str, Any]] = []
    if not profiles_dir.is_dir():
        return found
    for profile in sorted(p for p in profiles_dir.iterdir() if p.is_dir()):
        data = read_json_file(profile / "extensions.json")
        if not isinstance(data, dict):
            continue
        for addon in as_list(data.get("addons")):
            if not isinstance(addon, dict) or addon.get("location") != "app-profile":
                continue
            if addon.get("type") not in (None, "extension"):
                continue
            locale = addon.get("defaultLocale")
            name = locale.get("name") if isinstance(locale, dict) else None
            perms = addon.get("userPermissions")
            origins = as_list(perms.get("origins")) if isinstance(perms, dict) else []
            source = addon.get("sourceURI")
            found.append(
                {
                    "browser": "firefox",
                    "profile": profile.name,
                    "id": str(addon.get("id", "")),
                    "name": name if isinstance(name, str) and name.strip() else None,
                    "version": str(addon.get("version", "")) or None,
                    "broad_host_access": any(o in BROAD_HOST_PATTERNS for o in origins),
                    "from_store": (
                        source.startswith(FIREFOX_STORE_PREFIX) if isinstance(source, str) else None
                    ),
                }
            )
    return found


def browser_roots(system: str, home: Path, env: dict[str, str]) -> tuple[list[tuple[str, Path]], list[Path]]:
    """Return (chromium user-data dirs, firefox profile dirs) for the platform."""
    if system == "windows":
        local = Path(env.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
        roaming = Path(env.get("APPDATA", str(home / "AppData" / "Roaming")))
        chromium = [
            ("chrome", local / "Google" / "Chrome" / "User Data"),
            ("edge", local / "Microsoft" / "Edge" / "User Data"),
            ("brave", local / "BraveSoftware" / "Brave-Browser" / "User Data"),
            ("chromium", local / "Chromium" / "User Data"),
        ]
        return chromium, [roaming / "Mozilla" / "Firefox" / "Profiles"]
    if system == "macos":
        support = home / "Library" / "Application Support"
        chromium = [
            ("chrome", support / "Google" / "Chrome"),
            ("edge", support / "Microsoft Edge"),
            ("brave", support / "BraveSoftware" / "Brave-Browser"),
            ("chromium", support / "Chromium"),
        ]
        return chromium, [support / "Firefox" / "Profiles"]
    config = home / ".config"
    chromium = [
        ("chrome", config / "google-chrome"),
        ("edge", config / "microsoft-edge"),
        ("brave", config / "BraveSoftware" / "Brave-Browser"),
        ("chromium", config / "chromium"),
    ]
    return chromium, [home / ".mozilla" / "firefox"]


def collect_extensions(system: str, home: Path, env: dict[str, str]) -> list[dict[str, Any]]:
    chromium, firefox = browser_roots(system, home, env)
    found: list[dict[str, Any]] = []
    for browser, root in chromium:
        found.extend(scan_chromium(root, browser))
    for root in firefox:
        found.extend(scan_firefox(root))
    return found


# --------------------------------------------------------------------------
# Temp-folder scripts (inspected, never executed)
# --------------------------------------------------------------------------


def scan_temp_scripts(root: Path) -> list[dict[str, Any]]:
    """Describe script-like files near the top of a temp dir without running them."""
    found: list[dict[str, Any]] = []
    if not root.is_dir():
        return found
    base_depth = len(root.parts)
    for current, dirs, files in os.walk(root, followlinks=False):
        if len(Path(current).parts) - base_depth >= TEMP_SCAN_MAX_DEPTH - 1:
            dirs[:] = []
        dirs.sort()
        for name in sorted(files):
            path = Path(current) / name
            if path.suffix.lower() not in SCRIPT_EXTENSIONS or path.is_symlink():
                continue
            try:
                stat = path.stat()
                digest: str | None = None
                with path.open("rb") as handle:
                    head = handle.read(HEAD_BYTES)
                    if stat.st_size <= MAX_HASH_BYTES:
                        hasher = hashlib.sha256(head)
                        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                            hasher.update(chunk)
                        digest = hasher.hexdigest()
            except OSError:
                continue
            text = head.decode("utf-8", errors="replace")
            printable = "".join(ch if ch.isprintable() else " " for ch in text)
            found.append(
                {
                    "path": str(path),
                    "size": stat.st_size,
                    "modified_at": iso(datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)),
                    "sha256": digest,
                    "head": " ".join(printable.split()),
                }
            )
            if len(found) >= TEMP_SCAN_LIMIT:
                return found
    return found


# --------------------------------------------------------------------------
# Platform collectors
# --------------------------------------------------------------------------


def empty_antimalware(product: str | None) -> dict[str, Any]:
    return {
        "product": product,
        "realtime_enabled": None,
        "tamper_protection": None,
        "signature_updated_at": None,
        "last_full_scan_at": None,
        "last_quick_scan_at": None,
        "detections": None,
        "exclusions": {"readable": False, "paths": [], "extensions": [], "processes": []},
    }


def normalize_windows(raw: dict[str, Any]) -> dict[str, Any]:
    """Map the PowerShell collection payload onto the inventory schema."""
    gaps: list[str] = []
    antimalware = empty_antimalware("Microsoft Defender")
    status = raw.get("status")
    if isinstance(status, dict):
        antimalware.update(
            {
                "realtime_enabled": status.get("realtime"),
                "tamper_protection": status.get("tamper"),
                "signature_updated_at": status.get("signatures"),
                "last_full_scan_at": status.get("full_scan"),
                "last_quick_scan_at": status.get("quick_scan"),
            }
        )
        antimalware["detections"] = [d for d in as_list(raw.get("detections")) if isinstance(d, dict)]
    else:
        gaps.append("Microsoft Defender status unavailable (another antimalware product may be active)")

    exclusions = raw.get("exclusions")
    if isinstance(exclusions, dict):
        lists = {
            key: [str(v) for v in as_list(exclusions.get(key)) if v]
            for key in ("paths", "extensions", "processes")
        }
        # Non-elevated sessions get an "N/A: Must be an administrator..." placeholder.
        if not any(v.startswith("N/A:") for values in lists.values() for v in values):
            antimalware["exclusions"] = {"readable": True, **lists}

    accounts = []
    for user in as_list(raw.get("users")):
        if not isinstance(user, dict):
            continue
        accounts.append(
            {
                "name": user.get("name"),
                "enabled": user.get("enabled"),
                "password_required": user.get("password_required"),
                "is_admin": user.get("is_admin"),
                "is_guest": str(user.get("sid", "")).endswith("-501"),
                "uid": None,
                "last_logon": user.get("last_logon"),
            }
        )
    if not accounts:
        gaps.append("local accounts could not be listed")

    persistence = []
    for kind, key in (("startup", "startup"), ("scheduled-task", "tasks")):
        for item in as_list(raw.get(key)):
            if isinstance(item, dict):
                persistence.append(
                    {
                        "kind": kind,
                        "name": item.get("name"),
                        "command": item.get("command"),
                        "location": item.get("location"),
                    }
                )

    firewall = [f for f in as_list(raw.get("firewall")) if isinstance(f, dict)]
    if not firewall:
        gaps.append("firewall profiles could not be read")

    return {
        "elevated": raw.get("elevated"),
        "antimalware": antimalware,
        "firewall": firewall,
        "accounts": accounts,
        "persistence": persistence,
        "platform_controls": {},
        "gaps": gaps,
    }


def collect_windows() -> dict[str, Any]:
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if not shell:
        return {**normalize_windows({}), "gaps": ["PowerShell not found; host checks skipped"]}
    code, out = run([shell, "-NoProfile", "-NonInteractive", "-Command", WINDOWS_COLLECT_SCRIPT])
    try:
        raw = json.loads(out) if out.strip() else {}
    except ValueError:
        raw = {}
    if not isinstance(raw, dict) or not raw:
        return {**normalize_windows({}), "gaps": [f"PowerShell collection failed (exit {code})"]}
    return normalize_windows(raw)


def parse_launch_item(path: Path) -> dict[str, Any]:
    command: str | None = None
    try:
        if path.stat().st_size <= MAX_JSON_BYTES:
            with path.open("rb") as handle:
                data = plistlib.load(handle)
            args = data.get("ProgramArguments") or data.get("Program")
            command = " ".join(str(a) for a in as_list(args)) or None
    except Exception:  # noqa: BLE001 - malformed plists are data, not errors
        command = None
    return {"kind": "launch-item", "name": path.stem, "command": command, "location": str(path.parent)}


def collect_macos(home: Path) -> dict[str, Any]:
    gaps = ["login items are not enumerated (open System Settings > General > Login Items)"]
    antimalware = empty_antimalware("XProtect (built-in, background scans only)")

    _, gatekeeper = run(["spctl", "--status"])
    _, sip = run(["csrutil", "status"])
    _, filevault = run(["fdesetup", "status"])
    _, firewall_out = run(["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"])
    code, guest_out = run(["defaults", "read", "/Library/Preferences/com.apple.loginwindow", "GuestEnabled"])
    _, admins_out = run(["dscl", ".", "-read", "/Groups/admin", "GroupMembership"])

    firewall_state = tri_state(firewall_out, "enabled", "disabled")
    guest_enabled = guest_out.strip() == "1" if code == 0 and guest_out.strip() in ("0", "1") else None
    admins = admins_out.split(":", 1)[1].split() if ":" in admins_out else []

    accounts = [
        {
            "name": name,
            "enabled": None,
            "password_required": None,
            "is_admin": True,
            "is_guest": False,
            "uid": None,
            "last_logon": None,
        }
        for name in admins
        if name != "root"
    ]
    accounts.append(
        {
            "name": "Guest",
            "enabled": guest_enabled,
            "password_required": False,
            "is_admin": False,
            "is_guest": True,
            "uid": None,
            "last_logon": None,
        }
    )
    if not admins:
        gaps.append("administrator group membership could not be read")

    persistence = []
    for folder in (
        home / "Library" / "LaunchAgents",
        Path("/Library/LaunchAgents"),
        Path("/Library/LaunchDaemons"),
    ):
        if folder.is_dir():
            persistence.extend(parse_launch_item(p) for p in sorted(folder.glob("*.plist")))

    return {
        "elevated": os.geteuid() == 0 if hasattr(os, "geteuid") else None,
        "antimalware": antimalware,
        "firewall": [{"name": "application-firewall", "enabled": firewall_state}],
        "accounts": accounts,
        "persistence": persistence,
        "platform_controls": {
            "gatekeeper": tri_state(gatekeeper, "assessments enabled", "assessments disabled"),
            "system_integrity_protection": tri_state(sip, "enabled", "disabled"),
            "disk_encryption": tri_state(filevault, "FileVault is On", "FileVault is Off"),
        },
        "gaps": gaps,
    }


def parse_linux_accounts(passwd_text: str, group_text: str) -> list[dict[str, Any]]:
    """Derive interactive accounts and admin membership from passwd/group text."""
    admins: set[str] = set()
    for line in group_text.splitlines():
        parts = line.strip().split(":")
        if len(parts) >= 4 and parts[0] in LINUX_ADMIN_GROUPS:
            admins.update(m for m in parts[3].split(",") if m)
    accounts: list[dict[str, Any]] = []
    for line in passwd_text.splitlines():
        parts = line.strip().split(":")
        if len(parts) < 7 or line.startswith("#"):
            continue
        name, uid_text, shell = parts[0], parts[2], parts[6]
        if not uid_text.isdigit():
            continue
        uid = int(uid_text)
        interactive = not shell.endswith(LINUX_NO_LOGIN_SHELLS)
        if uid != 0 and not (1000 <= uid < 65534 and interactive):
            continue
        accounts.append(
            {
                "name": name,
                "enabled": None,
                "password_required": None,
                "is_admin": uid == 0 or name in admins,
                "is_guest": False,
                "uid": uid,
                "last_logon": None,
            }
        )
    return accounts


def parse_desktop_exec(text: str) -> str | None:
    for line in text.splitlines():
        if line.startswith("Exec="):
            return line[5:].strip() or None
    return None


def collect_linux(home: Path) -> dict[str, Any]:
    gaps: list[str] = []
    product = "ClamAV" if shutil.which("clamscan") else None
    if product is None:
        gaps.append("no on-demand antimalware scanner detected")
    antimalware = empty_antimalware(product)

    try:
        passwd_text = Path("/etc/passwd").read_text(encoding="utf-8", errors="replace")
        group_text = Path("/etc/group").read_text(encoding="utf-8", errors="replace")
        accounts = parse_linux_accounts(passwd_text, group_text)
    except OSError:
        accounts = []
        gaps.append("local accounts could not be read")

    persistence: list[dict[str, Any]] = []
    code, units = run(["systemctl", "list-unit-files", "--state=enabled", "--type=service", "--no-legend", "--no-pager"])
    if code == 0:
        for line in units.splitlines():
            if line.split():
                persistence.append(
                    {"kind": "systemd-service", "name": line.split()[0], "command": None, "location": "systemd"}
                )
    else:
        gaps.append("enabled systemd services could not be listed")
    code, cron = run(["crontab", "-l"])
    if code == 0:
        for line in cron.splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                persistence.append(
                    {"kind": "user-crontab", "name": None, "command": line.strip(), "location": "crontab"}
                )
    autostart = home / ".config" / "autostart"
    if autostart.is_dir():
        for entry in sorted(autostart.glob("*.desktop")):
            try:
                command = parse_desktop_exec(entry.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                command = None
            persistence.append(
                {"kind": "autostart", "name": entry.stem, "command": command, "location": str(autostart)}
            )

    code, ufw = run(["ufw", "status"])
    firewall_state = tri_state(ufw, "status: active", "status: inactive") if code == 0 else None
    if firewall_state is None:
        gaps.append("firewall state unknown (ufw missing or requires root)")

    return {
        "elevated": os.geteuid() == 0 if hasattr(os, "geteuid") else None,
        "antimalware": antimalware,
        "firewall": [{"name": "ufw", "enabled": firewall_state}],
        "accounts": accounts,
        "persistence": persistence,
        "platform_controls": {},
        "gaps": gaps,
    }


def detect_system() -> str:
    name = platform.system().lower()
    if name == "windows":
        return "windows"
    if name == "darwin":
        return "macos"
    return "linux"


def collect_inventory() -> dict[str, Any]:
    system = detect_system()
    home = Path.home()
    if system == "windows":
        host = collect_windows()
    elif system == "macos":
        host = collect_macos(home)
    else:
        host = collect_linux(home)
    temp_dir = Path(tempfile.gettempdir())
    return {
        "schema_version": SCHEMA_VERSION,
        "collected_at": iso(datetime.now(timezone.utc)),
        "platform": system,
        "os_version": platform.platform(),
        "home": str(home),
        "temp_dir": str(temp_dir),
        **host,
        "browser_extensions": collect_extensions(system, home, dict(os.environ)),
        "temp_scripts": scan_temp_scripts(temp_dir),
    }


# --------------------------------------------------------------------------
# Deterministic assessment
# --------------------------------------------------------------------------


def is_broad_exclusion(path: str, home: str, temp_dir: str) -> bool:
    norm = normalize_path(path)
    home_norm = normalize_path(home) if home else ""
    temp_norm = normalize_path(temp_dir) if temp_dir else ""
    if norm == "" or re.fullmatch(r"[a-z]:", norm):
        return True
    if norm in (home_norm, temp_norm):
        return True
    if home_norm and home_norm.startswith(norm + "/"):
        return True
    return norm.rsplit("/", 1)[-1] in BROAD_EXCLUSION_NAMES


def suspicious_reason(command: Any) -> str | None:
    if not isinstance(command, str):
        return None
    for pattern, reason in SUSPICIOUS_COMMAND_PATTERNS:
        if pattern.search(command):
            return reason
    return None


def assess(inventory: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Score an inventory. Unknown values become `unknowns`, never passes."""
    if not isinstance(inventory, dict) or inventory.get("schema_version") != SCHEMA_VERSION:
        raise AuditError(f"inventory must be a JSON object with schema_version {SCHEMA_VERSION}")

    findings: list[dict[str, Any]] = []
    unknowns: list[str] = [str(g) for g in as_list(inventory.get("gaps"))]

    def add(rule: str, severity: str, title: str, evidence: Any, action: str) -> None:
        findings.append(
            {"id": rule, "severity": severity, "title": title, "evidence": evidence, "recommendation": action}
        )

    am = inventory.get("antimalware") if isinstance(inventory.get("antimalware"), dict) else {}
    product = am.get("product")
    if am.get("realtime_enabled") is False:
        add("AV-REALTIME-OFF", "high", "Real-time protection is disabled", product, "Re-enable it and find out who or what turned it off.")
    elif am.get("realtime_enabled") is None:
        unknowns.append("real-time protection state")
    if am.get("tamper_protection") is False:
        add("AV-TAMPER-OFF", "medium", "Tamper protection is disabled", product, "Enable tamper protection.")

    signatures = parse_ts(am.get("signature_updated_at"))
    if signatures is None:
        unknowns.append("antimalware signature age")
    elif now - signatures > timedelta(days=SIGNATURE_MAX_AGE_DAYS):
        add("AV-SIGNATURES-STALE", "medium", f"Signatures older than {SIGNATURE_MAX_AGE_DAYS} days", am.get("signature_updated_at"), "Update signatures before scanning.")

    full_scan = parse_ts(am.get("last_full_scan_at"))
    if full_scan is None:
        unknowns.append("date of the last completed full scan")
    elif now - full_scan > timedelta(days=FULL_SCAN_MAX_AGE_DAYS):
        add("AV-FULL-SCAN-STALE", "medium", f"No full scan in the last {FULL_SCAN_MAX_AGE_DAYS} days", am.get("last_full_scan_at"), "Run a full scan, then an offline or boot-time scan.")

    detections = am.get("detections")
    if detections is None:
        unknowns.append("antimalware detection history")
    elif detections:
        add("AV-DETECTIONS", "high", "Antimalware detections on record", detections, "Treat the device as compromised until each detection is explained.")

    exclusions = am.get("exclusions") if isinstance(am.get("exclusions"), dict) else {}
    if not exclusions.get("readable"):
        unknowns.append("antimalware exclusions (re-run collect elevated or read them manually)")
    else:
        paths = [str(p) for p in as_list(exclusions.get("paths"))]
        home, temp_dir = str(inventory.get("home") or ""), str(inventory.get("temp_dir") or "")
        broad = [p for p in paths if is_broad_exclusion(p, home, temp_dir)]
        if broad:
            add("AV-EXCLUSION-BROAD", "high", "Exclusions cover broad or user-writable locations", broad, "Remove them unless the owner can justify each one.")
        typed = [*as_list(exclusions.get("extensions")), *as_list(exclusions.get("processes"))]
        if typed:
            add("AV-EXCLUSION-TYPE", "medium", "Process or file-extension exclusions exist", typed, "Confirm who added them and why.")
        narrow = [p for p in paths if p not in broad]
        if narrow:
            add("AV-EXCLUSIONS-PRESENT", "info", f"{len(narrow)} excluded paths are never scanned", narrow, "Confirm each path belongs to the owner; prune stale ones.")

    firewall = [f for f in as_list(inventory.get("firewall")) if isinstance(f, dict)]
    disabled = [f.get("name") for f in firewall if f.get("enabled") is False]
    if disabled:
        add("FW-DISABLED", "medium", "Firewall disabled", disabled, "Enable the firewall for every profile.")
    if not firewall or any(f.get("enabled") is None for f in firewall):
        unknowns.append("firewall state")

    accounts = [a for a in as_list(inventory.get("accounts")) if isinstance(a, dict)]
    for account in accounts:
        name = account.get("name")
        if account.get("is_guest"):
            if account.get("enabled") is True:
                add("ACC-GUEST-ENABLED", "high", "Guest account is enabled", {"name": name, "last_logon": account.get("last_logon")}, "Disable it after the owner confirms.")
            elif account.get("enabled") is None:
                unknowns.append("guest account state")
            continue
        if account.get("enabled") is True and account.get("password_required") is False:
            add("ACC-BLANK-PASSWORD-ALLOWED", "medium", "Enabled account is allowed to have a blank password", name, "The flag permits a blank password; it does not prove one. Confirm the account has a password or disable it.")
        if account.get("uid") == 0 and name != "root":
            add("ACC-EXTRA-UID0", "high", "Non-root account with UID 0", name, "Investigate: this is a common persistence technique.")
    admins = [a.get("name") for a in accounts if a.get("is_admin") and a.get("enabled") is not False]
    if admins:
        add("ACC-ADMINS", "info", "Accounts with administrator rights", admins, "The owner must recognize every one.")

    persistence = [p for p in as_list(inventory.get("persistence")) if isinstance(p, dict)]
    flagged = []
    for item in persistence:
        reason = suspicious_reason(item.get("command"))
        if reason:
            flagged.append({**item, "reason": reason})
    if flagged:
        add("PERSIST-SUSPICIOUS", "high", "Autostart entries with suspicious launch patterns", flagged, "Identify the owning software before removing anything.")
    if persistence:
        add("PERSIST-INVENTORY", "info", f"{len(persistence)} autostart entries to recognize", sorted({str(p.get('name')) for p in persistence}), "Map each entry to software the owner installed.")

    controls = inventory.get("platform_controls") if isinstance(inventory.get("platform_controls"), dict) else {}
    control_rules = (
        ("gatekeeper", "CTRL-GATEKEEPER-OFF", "high", "Gatekeeper is disabled"),
        ("system_integrity_protection", "CTRL-SIP-OFF", "high", "System Integrity Protection is disabled"),
        ("disk_encryption", "CTRL-DISK-UNENCRYPTED", "low", "Disk encryption is off"),
    )
    for key, rule, severity, title in control_rules:
        if key not in controls:
            continue
        if controls[key] is False:
            add(rule, severity, title, key, "Re-enable it unless the owner disabled it knowingly.")
        elif controls[key] is None:
            unknowns.append(key.replace("_", " "))

    extensions = [e for e in as_list(inventory.get("browser_extensions")) if isinstance(e, dict)]

    def label(ext: dict[str, Any]) -> str:
        return f"{ext.get('browser')}/{ext.get('profile')}: {ext.get('name') or ext.get('id')}"

    sideloaded = sorted({label(e) for e in extensions if e.get("from_store") is False})
    if sideloaded:
        add("EXT-NOT-FROM-STORE", "medium", "Extensions not installed from an official store", sideloaded, "Remove unless the owner installed them deliberately.")
    unnamed = sorted({label(e) for e in extensions if not e.get("name")})
    if unnamed:
        add("EXT-UNNAMED", "low", "Extensions whose name could not be resolved", unnamed, "Look up each ID in the browser's extensions page.")
    broad_ext = sorted({label(e) for e in extensions if e.get("broad_host_access")})
    if broad_ext:
        add("EXT-BROAD-ACCESS", "low", f"{len(broad_ext)} extensions can read every site", broad_ext, "Remove the ones the owner no longer uses.")

    temp_scripts = [t for t in as_list(inventory.get("temp_scripts")) if isinstance(t, dict)]
    if temp_scripts:
        add("TEMP-SCRIPTS", "low", f"{len(temp_scripts)} script files in the temp folder", [t.get("path") for t in temp_scripts], "Identify the origin from the header and hash; never execute them.")

    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    findings.sort(key=lambda f: (order[f["severity"]], f["id"]))
    counts = {level: sum(1 for f in findings if f["severity"] == level) for level in order}
    return {
        "assessed_at": iso(now),
        "platform": inventory.get("platform"),
        "summary": {**counts, "unknowns": len(unknowns)},
        "findings": findings,
        "unknowns": unknowns,
    }


# --------------------------------------------------------------------------
# Breached-password check (k-anonymity)
# --------------------------------------------------------------------------


def sha1_parts(password: str) -> tuple[str, str]:
    digest = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()  # noqa: S324 - API contract
    return digest[:5], digest[5:]


def count_in_range(range_body: str, suffix: str) -> int:
    """Return the breach count for a hash suffix in a range response (0 if absent)."""
    target = suffix.strip().upper()
    for line in range_body.splitlines():
        candidate, _, count = line.partition(":")
        if candidate.strip().upper() == target:
            return int(count.strip()) if count.strip().isdigit() else 0
    return 0


def fetch_range(prefix: str) -> str:
    if not HEX5_RE.match(prefix):
        raise AuditError("hash prefix must be exactly five hexadecimal characters")
    request = urllib.request.Request(
        f"https://api.pwnedpasswords.com/range/{prefix}",
        headers={"Add-Padding": "true", "User-Agent": "device-exposure-audit"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - fixed https URL
            return response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise AuditError(f"range lookup failed: {exc}") from exc


# --------------------------------------------------------------------------
# Authentication-event correlation
# --------------------------------------------------------------------------


def parse_offset(text: str) -> timezone:
    match = OFFSET_RE.match(text.strip())
    if not match:
        raise AuditError("--utc-offset must look like +HH:MM or -HH:MM")
    delta = timedelta(hours=int(match.group(2)), minutes=int(match.group(3)))
    return timezone(-delta if match.group(1) == "-" else delta)


def parse_quiet_hours(text: str) -> tuple[time, time]:
    match = QUIET_RE.match(text.strip())
    if not match:
        raise AuditError("--quiet-hours must look like HH:MM-HH:MM")
    try:
        return time(int(match.group(1)), int(match.group(2))), time(int(match.group(3)), int(match.group(4)))
    except ValueError as exc:
        raise AuditError("--quiet-hours contains an invalid time") from exc


def in_quiet_hours(moment: datetime, window: tuple[time, time], zone: timezone) -> bool:
    local = moment.astimezone(zone).time()
    start, end = window
    if start <= end:
        return start <= local < end
    return local >= start or local < end


def read_timestamps(path: Path, column: str) -> list[datetime]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None or column not in reader.fieldnames:
                raise AuditError(f"{path.name}: column '{column}' not found")
            rows = list(reader)
    except OSError as exc:
        raise AuditError(f"cannot read {path}: {exc}") from exc
    stamps: list[datetime] = []
    for index, row in enumerate(rows, start=2):
        parsed = parse_ts(row.get(column))
        if parsed is None:
            raise AuditError(f"{path.name} line {index}: invalid ISO-8601 timestamp {row.get(column)!r}")
        stamps.append(parsed)
    return sorted(stamps)


def correlate(
    challenges: list[datetime],
    deliveries: list[datetime],
    tolerance_seconds: float,
    quiet: tuple[time, time],
    zone: timezone,
) -> dict[str, Any]:
    """Pair each challenge with the nearest unused delivery within tolerance."""
    challenges, deliveries = sorted(challenges), sorted(deliveries)
    used = [False] * len(deliveries)
    unmatched_challenges: list[datetime] = []
    start = 0
    matched = 0
    for challenge in challenges:
        while start < len(deliveries) and (challenge - deliveries[start]).total_seconds() > tolerance_seconds:
            start += 1
        best: int | None = None
        best_gap = tolerance_seconds
        index = start
        while index < len(deliveries) and (deliveries[index] - challenge).total_seconds() <= tolerance_seconds:
            gap = abs((deliveries[index] - challenge).total_seconds())
            if not used[index] and gap <= best_gap:
                best, best_gap = index, gap
            index += 1
        if best is None:
            unmatched_challenges.append(challenge)
        else:
            used[best] = True
            matched += 1
    unmatched_deliveries = [d for d, taken in zip(deliveries, used) if not taken]

    def local(moment: datetime) -> str:
        return moment.astimezone(zone).isoformat(timespec="seconds")

    return {
        "challenges": len(challenges),
        "deliveries": len(deliveries),
        "matched": matched,
        "tolerance_seconds": tolerance_seconds,
        "unmatched_challenges": [local(c) for c in unmatched_challenges],
        "unmatched_deliveries": [local(d) for d in unmatched_deliveries],
        "quiet_hours_challenges": [local(c) for c in challenges if in_quiet_hours(c, quiet, zone)],
        "quiet_hours_deliveries": [local(d) for d in deliveries if in_quiet_hours(d, quiet, zone)],
    }


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def emit(payload: Any, out: Path | None) -> None:
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if out is None:
        sys.stdout.buffer.write((text + "\n").encode("utf-8"))
        return
    if out.exists():
        raise AuditError(f"refusing to overwrite existing file: {out}")
    out.write_text(text + "\n", encoding="utf-8")
    print(f"wrote {out}")


def cmd_collect(args: argparse.Namespace) -> int:
    emit(collect_inventory(), args.out)
    return 0


def cmd_assess(args: argparse.Namespace) -> int:
    inventory = read_json_file(args.inventory)
    if inventory is None:
        raise AuditError(f"cannot read inventory JSON: {args.inventory}")
    now = parse_ts(args.now) if args.now else datetime.now(timezone.utc)
    if now is None:
        raise AuditError("--now must be an ISO-8601 timestamp")
    emit(assess(inventory, now), args.out)
    return 0


def cmd_password(_: argparse.Namespace) -> int:
    if not sys.stdin.isatty():
        raise AuditError("run this command yourself in an interactive terminal; never pipe a password")
    password = getpass.getpass("Password to check (input hidden, never stored or sent): ")
    if not password:
        raise AuditError("empty password")
    prefix, suffix = sha1_parts(password)
    del password
    occurrences = count_in_range(fetch_range(prefix), suffix)
    emit({"found_in_breaches": occurrences > 0, "occurrences": occurrences}, None)
    return 0


def cmd_correlate(args: argparse.Namespace) -> int:
    if args.tolerance_seconds < 0:
        raise AuditError("--tolerance-seconds must not be negative")
    report = correlate(
        read_timestamps(args.challenges, args.challenge_column),
        read_timestamps(args.deliveries, args.delivery_column),
        args.tolerance_seconds,
        parse_quiet_hours(args.quiet_hours),
        parse_offset(args.utc_offset),
    )
    emit(report, None)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Device and exposure audit helpers (read-only).")
    sub = parser.add_subparsers(dest="command", required=True)

    collect = sub.add_parser("collect", help="Collect a read-only device inventory as JSON.")
    collect.add_argument("--out", type=Path, help="Write to a new file instead of stdout.")
    collect.set_defaults(func=cmd_collect)

    assess_cmd = sub.add_parser("assess", help="Score an inventory into findings and unknowns.")
    assess_cmd.add_argument("inventory", type=Path)
    assess_cmd.add_argument("--now", help="Reference time (ISO-8601) for reproducible age checks.")
    assess_cmd.add_argument("--out", type=Path, help="Write to a new file instead of stdout.")
    assess_cmd.set_defaults(func=cmd_assess)

    password = sub.add_parser("password", help="Check a password against breach corpora (k-anonymity).")
    password.set_defaults(func=cmd_password)

    corr = sub.add_parser("correlate", help="Match login challenges against delivery records.")
    corr.add_argument("challenges", type=Path, help="CSV exported from the authentication system.")
    corr.add_argument("deliveries", type=Path, help="CSV exported from the email/SMS provider.")
    corr.add_argument("--challenge-column", default="timestamp")
    corr.add_argument("--delivery-column", default="timestamp")
    corr.add_argument("--tolerance-seconds", type=float, default=5.0)
    corr.add_argument("--quiet-hours", default="00:00-06:00", help="Local window, HH:MM-HH:MM.")
    corr.add_argument("--utc-offset", default="+00:00", help="Owner's local UTC offset.")
    corr.set_defaults(func=cmd_correlate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except AuditError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
