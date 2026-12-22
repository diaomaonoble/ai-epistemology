# Community Starter Pack 01: Windows + Python + Shell Survival (15 Golden Lessons)

> Curated & 100% desensitized from 1,300+ real Windows AI Agent sessions. Zero personal paths, zero secrets.

## G0101 — PowerShell `Get-AuthenticodeSignature -Content` Misreports PE Binaries as `NotSigned`
- **触发条件**: Reading `.exe`/`.dll` bytes in memory (e.g. from a ZIP stream) and passing `-Content` to `Get-AuthenticodeSignature`.
- **根因与解法**: PowerShell's `-Content` parameter only supports script SIPs (`.ps1`/`.psm1`), NOT binary PE Authenticode signatures. Always verify archive SHA-256 first, extract to a clean disk directory, and call `Get-AuthenticodeSignature -LiteralPath <disk_path>`.

## G0102 — AI-Generated Windows `.bat` Files with LF Line Endings Crash Silently on UTF-8 Chinese Text
- **触发条件**: Writing Windows `.bat`/`.cmd` scripts via Linux-style file writers that emit LF (`\n`) instead of CRLF (`\r\n`).
- **根因与解法**: `cmd.exe` misparses labels and UTF-8 Chinese commands under LF endings. Always write Windows batch scripts with explicit CRLF (`\r\n`) and start with `@echo off` + `chcp 65001 >nul`.

## G0103 — Bare Drive Regex `[A-Z]:[\\/]` False-Positives `https://` as Drive `s:/`
- **触发条件**: Scanning Markdown/code for leaked Windows drive paths using `[A-Z]:[\\/]`.
- **根因与解法**: Use negative lookbehind `(?<![A-Za-z0-9_])[A-Z]:[\\/]` so URL schemes like `https://` or `ws://` never trigger false alerts.

## G0104 — Git Bash on Windows Rewrites REST API Paths (`/api/v1/...`) into Local File Paths
- **触发条件**: Passing `/open-apis/...` or `/api/v1/...` arguments to CLI tools inside Git Bash / MSYS2.
- **根因与解法**: Export `MSYS_NO_PATHCONV=1` before calling the CLI (and clear colliding `HERMES_HOME`/`OPENCLAW_HOME` env vars if calling global CLIs).

## G0105 — Windows PowerShell Python UTF-8 Mojibake (`???`)
- **触发条件**: Running Python scripts in Windows PowerShell 5.1 that print Chinese text or send UTF-8 payloads via shell arguments.
- **根因与解法**: Set `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`, `$env:PYTHONIOENCODING = "utf-8"`, and call `sys.stdout.reconfigure(encoding="utf-8", errors="replace")` at script startup.

## G0106 — CPython Windows High-Frequency `ctypes` Local Class Definitions Leak Tens of GiB Private Commit
- **触发条件**: Defining `class MIB_...(ctypes.Structure)` *inside* a repeatedly called polling function on Windows Python.
- **根因与解法**: `ctypes.POINTER(cls)` caches pointer types globally by class object identity; redefining classes in a hot loop retains unbounded commit memory (observed >40 GiB). Define all `ctypes.Structure` classes once at module top-level.

## G0107 — Git Bash Inline `python -c` Multi-Line Regex/Quote Escaping Breaks
- **触发条件**: Passing complex multi-line Python scripts containing backslashes or quotes via `python -c "..."` through Git Bash or PowerShell.
- **根因与解法**: Either pipe a PowerShell single-quoted here-string (`@'...'@ | python -`) or write a proper `.py` file and run it directly — never nest multi-layer shell quotes inside `python -c`.

## G0108 — Embedded Windows Python (`python313._pth`) Omits Script Directory from `sys.path`
- **触发条件**: Running scripts with an embeddable Windows Python distribution that ships a `._pth` file; sibling module imports fail with `ModuleNotFoundError`.
- **根因与解法**: Explicitly insert `Path(__file__).resolve().parent` at `sys.path[0]` at script entry, or uncomment `import site` cleanly in a controlled venv.

## G0109 — `os.stat_result.st_birthtime_ns` Missing on Older Windows Python Builds
- **触发条件**: Reading file creation timestamps across mixed Python 3.10–3.13 runtimes on Windows.
- **根因与解法**: Always use `getattr(st, "st_birthtime_ns", st.st_ctime_ns)` instead of assuming `st_birthtime_ns` exists.

## G0110 — `os.walk` Fails on Windows Documents Compatibility Junctions (`My Music` / `My Pictures`)
- **触发条件**: Recursively walking `~/Documents` on Windows hits `PermissionError: Access is denied` on legacy NTFS reparse points.
- **根因与解法**: Skip reparse points (`os.path.islink` / `st_reparse_tag`) or catch `PermissionError` via `onerror` rather than escalating privileges or aborting the entire scan.

## G0111 — Windows 11 Image Double-Click Unresponsive Due to Zombie `Photos.exe` Spare Processes
- **触发条件**: Double-clicking `.jpg`/`.png` does nothing even though file associations and Appx packages look healthy.
- **根因与解法**: Check `Get-Process Photos` for piled-up windowless `ms-photos:spareprocess-viewer` zombie processes; terminate stale `Photos` processes and re-test.

## G0112 — Verifying Only Main `.exe` Authenticode Misses Tampered Sidecar DLLs
- **触发条件**: Auditing a portable Windows software directory by checking Authenticode only on the main executable.
- **根因与解法**: Walk all `.exe`/`.dll` PE files in the package tree; a single DLL with `HashMismatch` invalidates trust in the whole unpacked bundle.

## G0113 — `np.sin(np.pi * t / dur) ** 1.6` Produces `NaN` That Poisons an Entire Audio Master
- **触发条件**: Raising a sine fade envelope to a fractional power (`1.6`, `0.5`, etc.) when floating-point drift makes `sin(pi) = -1e-16`.
- **根因与解法**: Always clamp non-negative first (`np.maximum(0.0, np.sin(...)) ** p`) and sanitize stems with `np.nan_to_num(..., nan=0.0, posinf=0.0, neginf=0.0)` before mixing.

## G0114 — Parallel CPU Video Rendering (`libx264`) Freezes High-Core Desktops
- **触发条件**: Spawning multiple concurrent canvas/PNG capture + CPU `libx264` ffmpeg encodes simultaneously.
- **根因与解法**: Enable GPU hardware encoding (`h264_nvenc` / hardware encoder), use fast frame capture (JPEG/raw pipe instead of slow PNG disk writes), cap concurrency to `<= 2`, and lower worker process priority.

## G0115 — `edge-tts 7.2.7` WebSocket HTTP 403 Fixed by Upgrading Package (No Proxy Change Needed)
- **触发条件**: `edge-tts` `/voices/list` returns 200 but synthesis fails with `WSServerHandshakeError 403` due to stale `Sec-MS-GEC-Version`.
- **根因与解法**: Run `pip install --upgrade edge-tts` (7.4.2+) before blaming network proxies or switching TTS providers.
