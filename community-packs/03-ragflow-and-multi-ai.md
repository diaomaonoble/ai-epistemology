# Community Starter Pack 03: RAGFlow, MCP & Multi-AI Engineering (12 Golden Lessons)

> Curated & 100% desensitized from real RAGFlow, MCP server, Sandboxie, and multi-agent production work.

## G0301 — Never Prepend Source Citations Inside Chunk Text (Embedding Pollution)
- **触发条件**: Prepending `[Book | Author 2024]` to every paragraph before overlapping chunking degrades semantic recall and forces full re-indexing whenever metadata changes.
- **根因与解法**: Ingest 100% clean body text, store provenance in document-level `meta_fields` via `PUT /api/v1/datasets/{id}/documents/{doc_id}`, and stitch citations back at query time via cached two-step retrieval.

## G0302 — RAGFlow `/api/v1/retrieval` Ignores `top_k` on Certain Builds (Use `page_size`)
- **触发条件**: Passing `top_k: 5` to RAGFlow retrieval still returns 30 chunks by default.
- **根因与解法**: Explicitly pass `"page_size": max(top_k * 3, 10)` and slice after enrichment/reranking.

## G0303 — RAGFlow Legacy Dataset `PUT` Rejects Full `parser_config` Echo (`code=101`)
- **触发条件**: Reading a dataset created on an older RAGFlow version and `PUT`-ing its full `parser_config` back fails with `code=101 Extra inputs are not permitted`.
- **根因与解法**: Send minimal PATCH/PUT payloads containing only the fields you intend to change (never echo deprecated legacy keys like old delimiter/context fields).

## G0304 — Official Python MCP SDK Crashes Inside Loopback-Blocked Windows Sandboxes
- **触发条件**: Running an `mcp` Python SDK stdio server inside Sandboxie with loopback sockets blocked throws `ConnectionRefusedError: [WinError 10061]` during `asyncio` `ProactorEventLoop` `socketpair()` initialization.
- **根因与解法**: Write a lightweight pure-stdlib synchronous JSON-RPC 2.0 stdio MCP server (no `asyncio` `socketpair` needed) — works identically inside strict sandboxes and normal hosts.

## G0305 — Single-Process FFmpeg Screen+Mic Recording Drops to 5fps Without Interleave Tuning
- **触发条件**: Adding a live microphone stream to Windows screen capture (`gdigrab`/WGC) causes frame rate to collapse from 15fps to ~5fps on 4K displays.
- **根因与解法**: Pass `-thread_queue_size 1024 -max_interleave_delta 0 -fps_mode cfr` to FFmpeg; verified steady 15.0fps across 1080p and 4K captures.

## G0306 — Video/Audio/WAV Have Three Different Time-Zero Origins (False Alignment Trap)
- **触发条件**: Aligning ASR timestamps from exported WAV directly against browser event timestamps without accounting for MP4 audio track PTS offset and container start offset.
- **根因与解法**: Probe actual stream `start_time` / PTS via `ffprobe` and align all streams (video, audio PTS, DOM events) onto one unified monotonic anchor clock.

## G0307 — Stripped Custom FFmpeg Builds Break `volumedetect` / Aux Audio Filters
- **触发条件**: Replacing general `ffmpeg` with a minimal custom-compiled capture binary breaks mic level checks (`No such filter: volumedetect`).
- **根因与解法**: Separate binary roles explicitly: keep standard full-featured `ffmpeg`/`ffprobe` for audio/transcoding/QA, and bind custom capture binaries strictly to their capture step with SHA verification.

## G0308 — `SetForegroundWindow` Fails Under Windows Foreground Lock (`pywintypes.error 0`)
- **触发条件**: Background automation calls `win32gui.SetForegroundWindow` + window-bbox `ImageGrab` and captures another window's pixels.
- **根因与解法**: Don't trust occluded bbox grabs when foreground lock rejects activation; verify actual foreground HWND or use full-screen capture + target verification / UIA inspection.

## G0309 — Don't Over-Assume Docker Compose Stop Disables Auto-Restart on Reboot
- **触发条件**: Stopping heavy GPU/RAG Docker containers temporarily without checking their `RestartPolicy` (`always` / `unless-stopped`).
- **根因与解法**: Inspect `docker inspect --format '{{.HostConfig.RestartPolicy.Name}}'` and separate temporary stop (`docker stop`) from boot policy changes (`docker update --restart=no`).

## G0310 — Prompt-Only "Don't Repeat Mistakes" Rules Fail ~60–70% of the Time
- **触发条件**: Relying solely on system prompt instructions to remind an AI Agent to check past lessons before retrying failed tools.
- **根因与解法**: Move enforcement into code-level lifecycle hooks (`PreInvocation` `<50ms` rule scan + `PostToolUse` immediate failure reminder escalating at `fail >= 3`).

## G0311 — Substring Trigger Matching (`c.at(sub)`) Can Invert Animation Intervals
- **触发条件**: Driving timeline animations by searching a short keyword that accidentally appears earlier in a title sentence than in the target cue sentence.
- **根因与解法**: Match unique high-specificity tokens or explicit sentence indices, assert `start_t < end_t`, and visually sample key frames before shipping.

## G0312 — Don't Flood Image-Generation Subagents with 5+ Concurrent Calls
- **触发条件**: Fanning out 5+ parallel image-generation requests triggers cascading HTTP 503 capacity errors.
- **根因与解法**: Run image generation sequentially (or max concurrency 2) with explicit output verification per asset.
