# AI Epistemology (AI 认识论) — Multi-AI Shared Explainable Experience-Learning Engine

![AI Epistemology — Multi-AI Shared Anti-Mistake Brain & Hot-Pluggable Experience Packs](./docs/preview_hero.png)

<!-- DIRECT_DOWNLOAD_START -->
## 📦 官方免 Git 直链下载（国内朋友可直接下载压缩包，带防篡改 SHA-256 校验）

- **Release 发布页**：https://github.com/diaomaonoble/ai-epistemology/releases/tag/v1.0.0
- **压缩包直链（176 KB）**：https://github.com/diaomaonoble/ai-epistemology/releases/download/v1.0.0/AI-Epistemology-v1.0.0.zip
- **校验文件直链**：https://github.com/diaomaonoble/ai-epistemology/releases/download/v1.0.0/CHECKSUMS.sha256
- **整包 SHA-256**：`B0DADD90F5E4B10E474CB7ADA220688732287E2AE49A1448087F1ACEF98C9DA3`

> **免折腾提示**：不需要会用 `git`！直接点上方压缩包直链下载（若网络访问 GitHub 较慢，可开代理或用常用下载器拉取），**落盘后先核对 SHA-256 严格等于 `B0DADD90F5E4B10E474CB7ADA220688732287E2AE49A1448087F1ACEF98C9DA3`** 再解压；然后把整个解压目录交给你的本机 AI（Claude Code / Antigravity / Cursor / Codex / Hermes / Trae）并复制下方提示词即可全自动跑通！
<!-- DIRECT_DOWNLOAD_END -->

> **Give ALL your AI agents one shared, self-evolving anti-mistake brain — so Claude, Cursor, Antigravity & Hermes never waste 40 minutes hitting the same bug twice.**  
> **给电脑上所有 AI 装同一个“防重复踩坑大脑”：一次踩坑，全员永久免疫！零依赖 MCP + 代码级 Hook 强制拦截 + 内置 52 条血泪实战经验包。**

```text
               ┌──────────────────────────────────────────────────┐
               │       Shared Local Pool (WORKSPACE_ROOT)         │
               │  memory/<cat>/感性.md  (Perceptual Pitfalls)      │
               │  memory/<cat>/理性.md  (Distilled Rules)          │
               │  vectors/ (Optional Ollama) + graph (Optional)   │
               └────────────────────────┬─────────────────────────┘
                                        │ Atomic File Lock (store_io.py)
        ┌───────────────┬───────────────┼───────────────┬───────────────┐
        ▼               ▼               ▼               ▼               ▼
  Universal MCP    Antigravity      Hermes Agent   Claude Code /     OpenClaw /
 (stdio JSON-RPC) PreInvocation +  MemoryProvider  Cursor / Codex   CLI (ep.py)
  Zero-Dep Stdlib  PostToolUse      + Enforcer       Hooks + MCP     Any Shell
```

## Why This Exists (为什么做这套系统？)

Every time you switch between Claude Code, Antigravity, Cursor, Codex, or Hermes, each AI **forgets what the other AI just spent 40 minutes debugging**. Worse, telling an AI *"please remember not to repeat mistakes"* in system prompts only works ~30–40% of the time.

**AI Epistemology** solves both problems:
1. **Two-Layer Memory (感性 → 理性)**:
   - **Perceptual (`感性.md`)**: Structured raw pitfall records (`error_type`, `trigger condition`, `verified solution`, `result`, atomic cross-process file lock, unique long IDs).
   - **Rational (`理性.md`)**: Distilled, high-signal engineering rules scanned in `<50ms` before every new turn.
2. **Code-Level Enforcement (Hooks, Not Just Prompts)**:
   - On every new user prompt: scans `理性.md` and injects only *newly matched* rule titles (session-deduped, near-zero token overhead).
   - On every tool failure: automatically injects a reminder to search the pool first — escalating to a hard-stop warning after 3 failures in the same session.
3. **True Multi-AI Sharing (一个真源，多端共用)**:
   - Pure-stdlib `ep.py` CLI + pure-stdlib stdio **MCP Server** (`adapters/mcp/epistemology_mcp.py`) + native adapters for **Antigravity**, **Hermes**, **Claude Code**, and **OpenClaw**.
   - All writes go through `store_io.py` cross-process locking + atomic replacement so multiple agents never corrupt Markdown files.

## Quick Start (30 秒跑起来)

Zero third-party dependencies required for core Markdown search, atomic recording, CLI, and MCP!

```bash
git clone https://github.com/diaomaonoble/ai-epistemology.git
cd ai-epistemology

# 1. Initialize your own shared pool (put it outside the repo so all your AIs share it)
python ep.py --root ~/.ai-epistemology init

# 2. Record a verified lesson
python ep.py --root ~/.ai-epistemology record   --component 07   --error-type "PowerShell UTF-8 Mojibake"   --condition "Printing Chinese JSON from Python in Windows PowerShell"   --solution "Set PYTHONIOENCODING=utf-8 and call sys.stdout.reconfigure(encoding='utf-8')"   --result success

# 3. Search before debugging
python ep.py --root ~/.ai-epistemology search "PowerShell UTF-8"

# 4. Read distilled rules
python ep.py --root ~/.ai-epistemology rules

# 5. Run offline self-tests
python -m unittest tests/test_epistemology_portable.py -v
```

## Pluggable Experience Packs (可插拔经验包分区 — 与 Skill 的本质区别)

> **Skill vs. Experience Pack**:  
> - A **Skill** teaches an AI how to do **one specific task**.  
> - An **Experience Pack** is a **composite brain cartridge** (organized by **Author** or by **Domain**) carrying dozens of cross-domain engineering pitfalls, anti-patterns, and verified fixes.

Each installed pack lives inside its own isolated partition (`memory/pack--<id>/`) — immediately searchable by `ep.py`, MCP, and all Enforcer hooks, and **unplugged in 1 second without ever touching your own personal lessons**:

```bash
# See built-in & installed packs
python ep.py --root ~/.ai-epistemology pack list

# One-click plug in @diaomaonoble's composite 52-lesson author pack (or a single domain pack)
python ep.py --root ~/.ai-epistemology pack install diaomaonoble
# Or plug in a friend's shared pack folder:
python ep.py --root ~/.ai-epistemology pack install /path/to/friend-pack

# Don't want a pack anymore? Unplug cleanly with zero residue!
python ep.py --root ~/.ai-epistemology pack remove diaomaonoble

# Export your own sanitized experiences as a pluggable pack for others
python ep.py --root ~/.ai-epistemology pack export --id my-pack --author yourname --out ./my-pack
```

Built-in cartridges in [`community-packs/`](./community-packs): **`diaomaonoble`** (all 52 cross-domain lessons), `windows-python` (15), `cdp-scraping` (14), `ragflow-mcp` (12), and `hardware-ops` (11).

## Connect Multiple AIs to the Same Pool (多 AI 共库接入)

Set one environment variable (`WORKSPACE_ROOT=~/.ai-epistemology`) and connect each tool:

| AI Platform | Adapter Path | Enforcement Level |
|---|---|---|
| **Claude Desktop / Claude Code / Cursor / Windsurf / Codex / Trae** | `adapters/mcp/epistemology_mcp.py` + `adapters/claude-code/` | MCP Tools (`search`/`record`/`rules`/`doctor`) + Rules/Hooks |
| **Antigravity** | `adapters/antigravity/` (`PreInvocation` + `PostToolUse` hooks) | Automatic `<50ms` pre-retrieval + tool-failure escalation |
| **Hermes Agent** | `adapters/hermes/epistemology` + `epistemology-enforcer` | Native MemoryProvider + `pre_llm_call` / `transform_tool_result` |
| **OpenClaw / Any Shell Agent** | `adapters/openclaw/openclaw_hook.py` or `ep.py` | CLI / Python Hook |

> **不想自己手动配置？** 直接打开 [PROMPTS_FOR_AI.md](./PROMPTS_FOR_AI.md)，把提示词复制给你正在用的 AI，让它自己完成安装、接库、联调和自检。

## Honest Capability Boundaries (能力边界实话实说)

| Capability | Status | Honest Boundary |
|---|---|---|
| Multi-AI concurrent Markdown read/write | **Production-ready** | File-locked & atomic on one local filesystem (or local shared folder). Not designed for multi-host distributed consensus over high-latency cloud sync (OneDrive/iCloud may create conflict copies if synced live). |
| Pure-text multi-path search (`unified_search.py`) | **Production-ready (zero deps)** | Works offline with zero vector DB. Keyword + category + BM25/bigram matching handles exact errors very well; abstract semantic paraphrases benefit from optional Ollama embeddings (`vector_store.py`). |
| Code-level error interception (Hooks) | **Production-ready** | Deterministic reminder injection in Antigravity, Hermes, and Claude Code. Cannot physically forbid an LLM from ignoring a reminder, though escalation at `fail >= 3` drastically reduces blind retry loops. |
| Automatic `感性 → 理性` distillation (`rationalize.py`) | **Semi-automatic** | Scripts assist clustering & compression, but high-quality rational rules still need periodic human/agent review to avoid noisy over-generalization. |
| Secret protection | **Caller responsibility** | Never log real API keys, tokens, cookies, or passwords into `condition`/`solution`. Review before sharing any `memory/` folder publicly. |

## Project Layout

- `ep.py` — Universal zero-dependency CLI (`init`, `doctor`, `search`, `record`, `rules`)
- `scripts/` — Core engine (`unified_search.py`, `log_entry.py`, `store_io.py`, `vector_store.py`, `graph_store.py`, `rationalize.py`, `solution_invalidation.py`, `memory_cleanup.py`, `dashboard_server.py`, ...)
- `adapters/mcp/epistemology_mcp.py` — Zero-dependency stdio MCP server for multi-AI sharing
- `adapters/antigravity/` — Antigravity `PreInvocation` + `PostToolUse` plugin
- `adapters/hermes/` — Hermes `MemoryProvider` + `epistemology-enforcer` plugins
- `adapters/claude-code/` — Claude Code MCP config & `CLAUDE.md` snippet
- `adapters/openclaw/` — OpenClaw Python hook
- `memory/` — Clean starter templates (with synthetic demo entries)
- `tests/` — Portable offline test suite
- `PROMPTS_FOR_AI.md` — Ready-to-paste prompts for any AI agent

## ⭐ 支持与交流

如果这个工具帮你省下了重复排坑的时间、或者让你的多个本机 AI 真的用上了同一个“防踩坑大脑”，欢迎顺手点一下右上角的 **⭐ Star** 收藏防走丢，也让更多有同样痛点的朋友看到！  
有任何报错、建议，或者想贡献你的经验包（Experience Pack），欢迎直接提 [Issue](https://github.com/diaomaonoble/ai-epistemology/issues) 或 PR。

## License

MIT
