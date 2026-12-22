# Community Starter Pack 02: CDP Browser Automation & Multi-Source Scraping (14 Golden Lessons)

> Curated & 100% desensitized from 1,100+ real Edge/Chrome CDP and web-collection sessions.

## G0201 — Edge Silently Ignores `--remote-debugging-port` When Sharing Default User Data Dir
- **触发条件**: Launching `msedge.exe --remote-debugging-port=9222 --profile-directory=Default` while another Edge window is already open.
- **根因与解法**: Edge delegates the launch to the existing process and drops the debugging flag. Always pass an isolated `--user-data-dir=<dedicated_folder>` (never kill the user's daily browser).

## G0202 — React Virtual-Scroll Lists Silently Drop Off-Screen Items on `innerText` Reads
- **触发条件**: Scraping modern React web apps (chat threads, meeting transcripts, feeds) via a single DOM dump.
- **根因与解法**: Read React Fiber/props backing arrays when available, or perform overlapping **synchronous** incremental scroll snapshots deduplicated by stable item IDs.

## G0203 — Background Browser Tabs Freeze React Rendering (`document.hidden`) & Clip Screenshots Can Lock Viewport
- **触发条件**: Driving an inactive tab via CDP while another tab is active; timers throttle and clipped `Page.captureScreenshot` can hang or lock a `1x1` viewport.
- **根因与解法**: Keep capture logic synchronous or use Web Worker timers; avoid clipped screenshots on hidden tabs (capture unclipped viewport or reload `Page.navigate` if locked).

## G0204 — Never Navigate or Reuse a User's Active Dashboard / Control Tab
- **触发条件**: Automating CDP tasks by grabbing `tabs[0]` indiscriminately.
- **根因与解法**: Always open a dedicated tab via `Target.createTarget` (tracking your own `targetId`) and close only tabs you created.

## G0205 — Loopback CDP Probes Fail When System/Clash Proxy Env Vars Are Set
- **触发条件**: Calling `http://127.0.0.1:9222/json/version` from Python `urllib`/`requests` while `HTTP_PROXY` is set.
- **根因与解法**: Use `urllib.request.build_opener(urllib.request.ProxyHandler({}))` or `requests.Session()` with `trust_env = False` for all localhost/CDP calls.

## G0206 — Bilibili Anonymous API `-352` / `412` & Subtitle CDN CORS Failure
- **触发条件**: Calling Bilibili comment/view APIs anonymously returns `-352`/`412`, or fetching subtitle CDN URLs inside page JS fails with CORS `TypeError: Failed to fetch`.
- **根因与解法**: Run metadata/WBI calls inside the logged-in page context (`fetch(url, {credentials: 'include'})`) without exporting cookies, then download the returned public subtitle CDN URL via Python `requests` (`trust_env=False` + proper `User-Agent` and `Referer`).

## G0207 — Bilibili Media CDN Single-Host HTTP 567 Needs Candidate Rotation
- **触发条件**: Fetching DASH audio/video streams fails completely when the first mirror host returns HTTP 567.
- **根因与解法**: Always iterate through all `backup_url` CDN candidates in `playurl` responses before declaring media download failed.

## G0208 — Direct `fetch` on DPoP-Bound Enterprise Admin APIs Returns 401
- **触发条件**: Replaying captured cookies/tokens outside the browser against DPoP-bound admin endpoints returns HTTP 401.
- **根因与解法**: Execute read-only queries inside the authenticated browser tab via CDP `Runtime.evaluate`, never export or spoof DPoP keys.

## G0209 — Local Static Server + Playwright Canvas Fails 404 on Non-ASCII Texture Filenames
- **触发条件**: Loading local Chinese-named PNG textures (`tex/图1.png`) inside headless Chromium/Playwright renders 404 and leaves image maps empty.
- **根因与解法**: Use pure ASCII asset filenames (`tex/a1.png`) across local render servers and assert `Object.keys(window.TEX).length > 0` via CDP before rendering frames.

## G0210 — Markdown Auto-TOC Anchors Collide with Custom HTML `<details>` Card IDs
- **触发条件**: Generating single-file HTML reports where Python-Markdown auto-generates heading IDs that duplicate interactive card IDs, breaking `getElementById(...).click()`.
- **根因与解法**: Disable unused auto heading anchors or namespace interactive element IDs (`card-...`) and assert DOM ID uniqueness across the entire output HTML.

## G0211 — News Sites Return HTTP 200 with Boilerplate Recommended Articles Under First `<article>`
- **触发条件**: Generic scrapers picking the first `<article>` or `.entry-content` tag silently harvest sidebar recommendations instead of the main story.
- **根因与解法**: Verify canonical URL, headline match, author/date metadata, and body byte length (`>= 500B`); on WordPress sites, prefer the site's structured JSON post API when available.

## G0212 — GitHub Public Research: Use API + `raw.githubusercontent.com` Instead of Scraping HTML Pages
- **触发条件**: Fetching GitHub repo pages via web-fetch returns truncated navigation chrome instead of README content or live star counts.
- **根因与解法**: Query `api.github.com/repos/{owner}/{repo}` for metadata (pace requests >= 0.7s) and fetch README directly from `raw.githubusercontent.com/{owner}/{repo}/main/README.md`.

## G0213 — P0 Collection Gate: Title + Abstract Is Never "Collected"
- **触发条件**: Subagents finish a scraping batch quickly by saving only titles/summaries (<500 bytes) when content pages hit lazy loading or soft walls.
- **根因与解法**: Enforce a deterministic post-scrape script gate requiring all 5 P0 metadata fields + full body/transcript `>= 500B`, quarantining thin items for targeted retry.

## G0214 — Enterprise SaaS / REST API Row-Cap & Aggregate Query Limit
- **触发条件**: Running large read-only aggregate or export queries against enterprise SaaS APIs hits hard server-side row limits (e.g. 50,000-row aggregate caps).
- **根因与解法**: Slice read-only queries by bounded date/month windows, verify slice totals independently, and aggregate client-side instead of requesting oversized single-shot queries.
