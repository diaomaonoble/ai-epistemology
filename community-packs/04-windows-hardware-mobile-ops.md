# Community Starter Pack 04: Windows Hardware, Networking & Mobile Ops (11 Golden Lessons)

> Curated & 100% desensitized from 200+ real Windows USB, networking, Android ADB, and iOS diagnostics sessions.

## G0401 — Checking Only `EnhancedPowerManagementEnabled` Misses USB Hub Selective Suspend
- **触发条件**: Wireless mouse/peripherals still disconnect intermittently on an external USB hub even after `EnhancedPowerManagementEnabled=0`.
- **根因与解法**: Also check WMI `root\wmi` `MSPower_DeviceEnable` and WDF `IdleInWorkingState`. Updating `MSPower_DeviceEnable.Enable = False` via CIM takes effect live without resetting the USB port.

## G0402 — `Get-PnpDevice -PresentOnly` Can Time Out Under Windows 11 CIM Load
- **触发条件**: Subprocess calling full `Get-PnpDevice -PresentOnly` hits a 15-second timeout and gets misdiagnosed as a driver fault.
- **根因与解法**: Use native `pnputil /enum-devices /connected /class <Class>` or `pnputil /enum-devices /problem` with bounded timeouts.

## G0403 — Windows `adb pull` Fails (`Illegal byte sequence`) on Chinese or Ultra-Long Filenames
- **触发条件**: Pulling Android `/sdcard/Download` files containing CJK characters or >120-char URL filenames onto Windows via `adb pull`.
- **根因与解法**: Enumerate paths and exact sizes via `adb shell find` + `stat`, sanitize Windows-illegal characters & truncate lengths in Python, stream each file via `adb exec-out cat <quoted_path>`, and verify `written_bytes == expected_size`.

## G0404 — Never Toggle Airplane Mode or Reboot a Phone Providing Your Host's Hotspot
- **触发条件**: Troubleshooting cellular issues on a dual-SIM Android device while the host PC relies on that phone's SIM2 hotspot for network connectivity.
- **根因与解法**: Never run blind `adb reboot` or airplane mode; use slot-scoped commands (`cmd phone set-allowed-network-types-for-users -s <slotId>`) and record the exact original bitmask to restore cleanly.

## G0405 — Closed Windows Loopback Port May Raise `TimeoutError` Instead of `ConnectionRefusedError`
- **触发条件**: Automated teardown tests asserting `ConnectionRefusedError` on a stopped localhost service fail flakily with `TimeoutError`.
- **根因与解法**: Verify actual Windows TCP listening table ownership before/after exit plus real child process exit code, instead of relying solely on one socket exception class.

## G0406 — Windows Dual-Stack UDP Binds Show Two Rows (`0.0.0.0` + `::`) for the Same PID
- **触发条件**: Network ownership guards rejecting a valid Go/Mihomo UDP listener as "ambiguous" because both IPv4 and IPv6 wildcard rows share the port.
- **根因与解法**: Accept the exact dual-stack pair `(AF_INET 0.0.0.0, AF_INET6 ::)` when both share the identical verified PID, while still rejecting cross-PID or duplicate same-family binds.

## G0407 — Windows Wi-Fi NIC `ifindex` Can Shift Across Reboots
- **触发条件**: Network guards pinning a static numeric `ifindex` refuse to start after reboot even though the physical Wi-Fi adapter and SSID are unchanged.
- **根因与解法**: Match physical adapters by immutable hardware GUID / MAC / interface description rather than volatile numeric `ifindex`.

## G0408 — Partial Registry ACL Denials Abort Whole PowerShell Audit Scripts
- **触发条件**: Non-admin read-only audit reading `HKLM\...` keys under `$ErrorActionPreference = 'Stop'` aborts entirely when one legacy subkey denies read access.
- **根因与解法**: Open each key independently via `[Microsoft.Win32.Registry]::LocalMachine.OpenSubKey($path, $false)` inside per-key `try/catch`, marking denied keys as `unreadable` without escalating privileges.

## G0409 — iOS Lockdown `PasswordProtected=False` on Unlocked Trusted USB Does NOT Mean "No Passcode"
- **触发条件**: Auditing an already-unlocked, USB-trusted iPhone via `pymobiledevice3` and misreporting `PasswordProtected=False` as "device has no lockscreen passcode".
- **根因与解法**: Verify lock state vs passcode-configured semantics carefully before making security assertions; `False` during an active unlocked session can reflect current lock state rather than absence of passcode.

## G0410 — Disabling Carrier Auto-Registration Packages on Telecom SIM Phones Risks Losing SIM Recognition ~3 Days Later
- **触发条件**: Running `pm disable-user --user 0` on vendor carrier registration services (e.g. `regservice` / `AutoRegSms`) on dual-mode telecom devices.
- **根因与解法**: Always save a reversible change manifest and one-click `pm enable` rollback script whenever disabling system/carrier components.

## G0411 — Out-of-Tree 3-Way-Merge Patch Layer Beats Direct Edits to Auto-Updating Upstream Repos
- **触发条件**: Upstream desktop/CLI auto-updaters run `git stash push --include-untracked` and silently drop your local custom features after every upgrade.
- **根因与解法**: Store custom features as independent patches + symbol verification tests *outside* the upstream git repo, and run an idempotent 3-way-merge auto-heal script on startup that cleanly rolls back any single conflicting feature without leaving broken half-merges.
