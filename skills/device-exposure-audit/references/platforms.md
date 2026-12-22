# Platform Reference

What `collect` reads on each operating system, what it cannot read, and the commands the owner runs for the rest. Commands under **Owner-run** need administrator rights or take a long time; hand them to the owner instead of running them. Commands under **Changes** modify the system and need explicit confirmation for each one.

## Coverage

| Area | Windows | macOS | Linux |
| --- | --- | --- | --- |
| Antimalware state, scan dates, detections | Microsoft Defender | Not exposed (XProtect scans in the background) | Detects ClamAV only |
| Antimalware exclusions | Elevated run only | Not applicable | Not applicable |
| Firewall | All profiles | Application firewall | `ufw` (often needs root) |
| Local accounts and administrators | Yes, guest found by SID | Admin group and guest toggle | `/etc/passwd`, `sudo`/`wheel`/`admin` groups |
| Autostart | Startup commands, non-Microsoft scheduled tasks | LaunchAgents, LaunchDaemons | Enabled systemd services, user crontab, XDG autostart |
| Platform controls | — | Gatekeeper, SIP, FileVault | — |
| Browser extensions | Chrome, Edge, Brave, Chromium, Firefox (all profiles) | Same | Same |
| Temp-folder scripts | Yes | Yes | Yes |

Anything marked "not exposed" appears in the inventory as `null` and in the assessment as an unknown. A third-party antimalware or EDR product is not read on any platform: ask the owner for its console status and last scan.

## Windows

**Owner-run (elevated PowerShell):**

```powershell
(Get-MpPreference).ExclusionPath
(Get-MpPreference).ExclusionProcess
(Get-MpPreference).ExclusionExtension
Start-MpScan -ScanType FullScan
Start-MpWDOScan
```

`Start-MpWDOScan` restarts the computer into an offline scan (about 15 minutes); the owner must save their work first. Re-running `collect` from an elevated terminal also fills in the exclusions.

**Read the result afterwards:**

```powershell
Get-MpComputerStatus | Select-Object FullScanEndTime, QuickScanEndTime
Get-MpThreatDetection
```

A full scan is finished only when `FullScanEndTime` moves to the new date. Do not start a second scan while one is running.

**Changes (confirm each):**

```powershell
Get-LocalUser | Where-Object { $_.SID -like '*-501' } | Disable-LocalUser
Remove-MpPreference -ExclusionPath '<path>'
```

The guest account name is localized, so select it by the `-501` SID suffix, not by name.

## macOS

**Owner-run:**

```sh
sudo sfltool dumpbtm
sudo launchctl list
```

There is no built-in on-demand full scan. XProtect runs in the background; keep the system updated and use the organization's EDR or a reputable scanner for an on-demand pass. Login items are visible in System Settings > General > Login Items.

**Changes (confirm each):**

```sh
sudo sysadminctl -guestAccount off
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate on
```

## Linux

**Owner-run:**

```sh
sudo ufw status verbose
sudo ls -la /etc/cron.d /etc/cron.daily
sudo clamscan -r -i /home
```

`clamscan` exists only when ClamAV is installed. Rootkit checkers (`rkhunter`, `chkrootkit`) are optional second opinions; a boot-time scan from live media is the offline equivalent.

**Changes (confirm each):**

```sh
sudo ufw enable
sudo passwd -l <account>
```

## Triage Notes

- **`ACC-BLANK-PASSWORD-ALLOWED`:** the flag means a blank password is permitted, not that the password is blank. Accounts signed in with an online identity or a PIN often carry it. Confirm with the owner before treating it as a hole.
- **`ACC-GUEST-ENABLED`:** check the last logon date. A recent logon on a guest account nobody uses is a lead.
- **`AV-EXCLUSIONS-PRESENT`:** developer tools add exclusions for caches and repositories. Each one is a blind spot the scanner never reads; keep only those the owner can justify and prune paths that no longer exist.
- **`PERSIST-INVENTORY`:** map each entry to installed software by publisher and install path. An entry is unexplained when neither the owner nor the file's signature accounts for it.
- **`EXT-BROAD-ACCESS`:** an extension that reads every site can read webmail and session pages. Being from an official store is not proof of safety; removing unused ones is the cheapest reduction in exposure.
- **`TEMP-SCRIPTS`:** development tools and desktop apps unpack bundles into the temp folder. Identify them from the `head` text, size, and `sha256`; a hash can be looked up in a reputation service with the owner's approval. Never run the file.
