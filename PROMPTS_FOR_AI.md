# 给 AI 的精准接手提示词（PROMPTS_FOR_AI）

<!-- DIRECT_DOWNLOAD_START -->
## 📦 官方免 Git 直链下载（国内朋友可直接下载压缩包，带防篡改 SHA-256 校验）

- **Release 发布页**：https://github.com/diaomaonoble/ai-epistemology/releases/tag/v1.0.0
- **压缩包直链（176 KB）**：https://github.com/diaomaonoble/ai-epistemology/releases/download/v1.0.0/AI-Epistemology-v1.0.0.zip
- **校验文件直链**：https://github.com/diaomaonoble/ai-epistemology/releases/download/v1.0.0/CHECKSUMS.sha256
- **整包 SHA-256**：`B0DADD90F5E4B10E474CB7ADA220688732287E2AE49A1448087F1ACEF98C9DA3`

> **免折腾提示**：不需要会用 `git`！直接点上方压缩包直链下载（若网络访问 GitHub 较慢，可开代理或用常用下载器拉取），**落盘后先核对 SHA-256 严格等于 `B0DADD90F5E4B10E474CB7ADA220688732287E2AE49A1448087F1ACEF98C9DA3`** 再解压；然后把整个解压目录交给你的本机 AI（Claude Code / Antigravity / Cursor / Codex / Hermes / Trae）并复制下方提示词即可全自动跑通！
<!-- DIRECT_DOWNLOAD_END -->

> 适用对象：Claude Code、Antigravity、Hermes、Cursor、Codex、Cline、Trae 等任何能执行本地命令或接入 MCP 的 AI。  
> 使用方式：把下面对应场景的整段话直接复制发给你的 AI，无需自己手动敲命令。

---

## 场景一：一键克隆、初始化共享池并跑通自检（推荐首次使用）

```text
请帮我部署开源项目 AI Epistemology（多 AI 共享的可解释经验学习引擎）：
- 仓库地址：https://github.com/diaomaonoble/ai-epistemology

请按以下步骤全自动执行：
1. 将仓库克隆到我本机一个固定目录（如 ~/tools/ai-epistemology）。
2. 在仓库外创建一个独立的共享经验池目录（例如 ~/.ai-epistemology），运行：
   python ep.py --root ~/.ai-epistemology init
   python ep.py --root ~/.ai-epistemology doctor
3. 运行离线单元测试确认环境与 MCP 服务全部通过：
   python -m unittest tests/test_epistemology_portable.py -v
4. 告诉我如何在当前这个 AI 工具（以及我电脑上的其他 AI 工具，如 Claude Code / Antigravity / Cursor / Hermes）里接入同一个共享池 ~/.ai-epistemology；如果你有权限改当前 AI 的 MCP/Hook 配置，先向我展示精确改动再帮我配好。

【安全红线】
- 共享经验池目录不要放到任何公开 git 仓库内。
- 以后往经验池记录坑点时，严禁写入任何 API Key、Token、Cookie、密码或隐私路径。
```

---

## 场景二：把当前 AI 接入已有的多 AI 共享认识论池（MCP 通用版）

```text
我已经在本地建好了 AI Epistemology 共享经验池：
- 引擎路径：<填你的 ai-epistemology 仓库路径>
- 共享池路径（WORKSPACE_ROOT）：<填你的共享池目录，如 ~/.ai-epistemology>

请帮我把当前 AI 接入这个共享池：
1. 参考仓库内 `adapters/claude-code/mcp-config.example.json`，注册 stdio MCP 服务 `adapters/mcp/epistemology_mcp.py`，并显式配置环境变量 `WORKSPACE_ROOT`、`PYTHONIOENCODING=utf-8`、`EPISTEMOLOGY_BROADCAST=0`。
2. 把 `adapters/claude-code/CLAUDE_SNIPPET.md` 中的三条铁律（报错先 search、修完主动 record、新阶段先扫 rules）写入我当前 AI 的全局规则文件。
3. 执行一次 `epistemology_doctor` 与 `epistemology_search` 验证连通性，确保读写落盘到同一个 `WORKSPACE_ROOT`，不是新建了孤立副本。
```

---

## 场景三：日常排查与复盘时调用（单次任务提示词）

```text
接下来排查这个问题时，请严格遵守 AI Epistemology 闭环：
1. 动手试错前，先调用 `epistemology_search`（或运行 `python ep.py search "<报错关键词>"`）查一下共享池里有没有现成解法。
2. 如果命中了历史方案，核对触发条件是否一致后再复用；不要盲目套用过期方案。
3. 如果没命中，按最小可逆步骤排查；真正解决并实测通过后，主动调用 `epistemology_record`（或 `python ep.py record ...`）把「触发条件、根因、验证通过的解法」回写进共享池（脱敏掉所有密钥和私人路径）。
```

---

## 场景四：定期把「感性流水账」提炼成「理性规律（理性.md）」

```text
请读取我共享经验池（WORKSPACE_ROOT）下 `memory/` 中近期新增的 `感性.md` 记录：
1. 找出重复出现 >= 2 次、或跨项目通用的高频坑点。
2. 剔除一次性偶发噪声和过时方案，按分类起草精炼的 `理性.md` 规则（每条包含：适用条件、一句话结论、反例/边界、推荐验证命令）。
3. 先把拟新增/修订的规则清单给我审阅，确认后再写入对应分类的 `理性.md`。
```

---

## 场景五：一键插拔作者/领域「复合经验包」（想用就装，不想要一键卸载零残留）

```text
请使用 AI Epistemology 的可插拔经验包功能，帮我管理共享池 `~/.ai-epistemology` 里的外部经验分区：
1. 查看当前可用的内置与已安装经验包：`python ep.py --root ~/.ai-epistemology pack list`（或调用 MCP 工具 `epistemology_pack(action="list")`）。
2. 如果我想直接继承作者 @diaomaonoble 沉淀的全部 52 条跨领域复合经验，运行：
   python ep.py --root ~/.ai-epistemology pack install diaomaonoble
   （或者按需只装单个领域包：`windows-python` / `cdp-scraping` / `ragflow-mcp` / `hardware-ops`，或插拔朋友发来的本地包目录）。
3. 如果以后不想要某个作者的经验包，直接运行 `python ep.py --root ~/.ai-epistemology pack remove <pack_id>` 一键卸载，确认只删掉 `memory/pack--<pack_id>/`，绝不碰我自己的个人经验目录。
```

---

> ⭐ **跑通后觉得好用？** 欢迎顺手给仓库 [diaomaonoble/ai-epistemology](https://github.com/diaomaonoble/ai-epistemology) 点个右上角 **Star** 收藏防走丢，后续更新新适配器与新经验包也能第一时间找到！
