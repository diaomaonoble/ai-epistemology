"""
epistemology-enforcer 插件 v2
━━━━━━━━━━━━━━━━━━━━━━━━━━

核心机制：利用 Hermes pre_llm_call hook，自动检索AI认识论经验库，
将检索摘要注入到用户消息中。

v2升级：不再是静态铁律文本，而是真正的自动预检索——
每次新对话的首条消息自动在经验库中搜索相关经验并返回摘要。

v3升级（2026-10-10）：修复迁移环境根解析（镜像 provider 候选顺序，优先生产共享根，
不再读到 HERMES_HOME/shared 旧副本）；每轮消息轻量检索 + 会话去重 + 命中标题注入。

v3.1升级（2026-10-10）：新增工具失败提醒链——注册 transform_tool_result hook，
工具报错时把"先查经验库"提醒就地追加到工具结果尾部（含本会话累计次数，
≥3次升级措辞防盲目试错），失败发生当刻模型即可见，不依赖模型记忆或下一轮注入。

工作流程：
1. 用户发消息
2. 插件提取消息关键词
3. 插件在理性.md（提炼规则）中做轻量级关键词匹配
4. 将匹配结果摘要追加到用户消息中
5. LLM看到用户消息+经验摘要，根据摘要决定是否需要进一步详细检索

设计原则（v3）：
- 每轮消息：轻量检索（<50ms），仅注入"新命中规则"的标题摘要（会话去重，防重复刷屏）
- 命中摘要只给线索（规则标题），如需详细内容，LLM自行调用epistemology_search()
"""

import logging
import os
import re
from pathlib import Path

logger = logging.getLogger(__name__)


# ── 经验库根解析（v3）────────────────────────────────────────────────────────
# 迁移环境里 HERMES_HOME/shared 可能是数月前的旧副本（数据分叉、缺记录）。
# 必须镜像 epistemology provider 的候选顺序，优先生产共享根，并要求核心脚本存在，
# 避免"经验预检索"接到旧数据上。
def _resolve_memory_dir() -> Path:
    explicit = os.environ.get("WORKSPACE_ROOT")
    if explicit:
        try:
            p = Path(explicit).expanduser()
            if (p / "memory").is_dir():
                return p / "memory"
        except Exception:
            logger.warning("epistemology-enforcer: invalid WORKSPACE_ROOT=%r", explicit)
    home = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes")))
    candidates = [
        Path.home() / ".qclaw" / "skills" / "AI认识论",
        Path.home() / ".hermes" / "shared" / "AI认识论",
        home / "shared" / "AI认识论",
        home / "skills" / "AI认识论",
    ]
    required = ("unified_search.py", "log_entry.py", "classify_error.py")
    for path in candidates:
        if all((path / "scripts" / name).is_file() for name in required) and (path / "memory").is_dir():
            # 与 provider 相同的归一化：解析 junction/链接到真实共享根
            return (path / "scripts").resolve().parent / "memory"
    for path in candidates:  # 兜底：首个存在 memory 子目录的候选
        if (path / "memory").is_dir():
            return path / "memory"
    return candidates[1] / "memory"


_MEMORY_DIR = _resolve_memory_dir()

# 中文停用词（避免全匹配噪声）
_STOP_WORDS = {
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
    "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
    "没有", "看", "好", "自己", "这", "他", "她", "它", "们", "那", "什么",
    "怎么", "如何", "为什么", "可以", "吗", "吧", "呢", "啊", "哦", "嗯",
    "请", "帮", "让", "把", "被", "对", "从", "向", "在", "跟", "与",
}


# 会话级去重：同一会话内已注入过的规则不再重复注入（防每轮刷屏、防烧token）
_SESSION_SEEN: dict = {}
_SESSION_SEEN_MAX = 64


def _novel_rule_keys(session_id: str, keys: list) -> list:
    """返回本会话尚未注入过的规则键，并把全部键标记为已见。"""
    seen = _SESSION_SEEN.setdefault(session_id or "_global", set())
    new_keys = [k for k in keys if k not in seen]
    seen.update(keys)
    if len(_SESSION_SEEN) > _SESSION_SEEN_MAX:
        for stale in list(_SESSION_SEEN)[: len(_SESSION_SEEN) - _SESSION_SEEN_MAX]:
            _SESSION_SEEN.pop(stale, None)
    return new_keys


def _extract_keywords(text: str, max_words: int = 12) -> list:
    """从用户消息中提取关键词用于经验库匹配。
    
    策略：
    1. 英文/数字术语：直接提取（Edge, CDP, RAGFlow, API等）
    2. 中文：用2字滑动窗口提取双字词（覆盖大部分中文词）
    3. 过滤停用词和过短的词
    4. 去重，取前max_words个
    """
    if not text:
        return []
    
    keywords = []
    
    # 1. 提取英文/数字术语（含连字符和点）
    eng_terms = re.findall(r'[a-zA-Z][a-zA-Z0-9._-]{1,}', text)
    keywords.extend(t.lower() for t in eng_terms)
    
    # 2. 提取连续中文字符串，用2字滑动窗口
    chn_segments = re.findall(r'[\u4e00-\u9fff]{2,}', text)
    for seg in chn_segments:
        for i in range(len(seg) - 1):
            bigram = seg[i:i+2]
            if bigram not in _STOP_WORDS:
                keywords.append(bigram)
    
    # 去重保持顺序
    seen = set()
    unique = []
    for k in keywords:
        if k not in seen:
            seen.add(k)
            unique.append(k)
    return unique[:max_words]


def _search_rational_rules(keywords: list, max_results: int = 3) -> dict:
    """在理性.md中搜索匹配的经验规则。
    
    返回：{total_matches, categories, brief_summary}
    只做轻量级文本扫描，< 50ms。
    """
    if not keywords:
        return {"total_matches": 0, "categories": [], "brief_summary": ""}
    
    if not _MEMORY_DIR.exists():
        return {"total_matches": 0, "categories": [], "brief_summary": ""}
    
    matches = []
    seen_rules = set()
    matched_titles = []
    matched_keys = []
    
    try:
        for cat_dir in sorted(_MEMORY_DIR.iterdir()):
            if not cat_dir.is_dir() or cat_dir.name.startswith((".", "vectors", "sensory", "experience")):
                continue
            
            rational_file = cat_dir / "理性.md"
            sensory_file = cat_dir / "感性.md"
            
            # 先搜理性.md（优先级高）
            if rational_file.exists():
                content = rational_file.read_text(encoding="utf-8", errors="replace")
                total_rules = 0
                matched_rules = 0
                for line in content.split("\n"):
                    if line.startswith("### "):
                        total_rules += 1
                        # 检查本条规则是否匹配关键词
                        rule_title = line[4:].strip()
                        rule_text = rule_title.lower()
                        for kw in keywords:
                            if kw in rule_text:
                                if rule_text not in seen_rules:
                                    seen_rules.add(rule_text)
                                    matched_rules += 1
                                    if len(matched_titles) < 6:
                                        matched_titles.append(rule_title[:48])
                                        matched_keys.append(f"{cat_dir.name}::{rule_text[:64]}")
                                break
                if matched_rules > 0:
                    matches.append({
                        "category": cat_dir.name,
                        "rational": matched_rules,
                        "total_rational": total_rules,
                    })
            
            # 再搜感性.md（补充）
            if sensory_file.exists():
                content = sensory_file.read_text(encoding="utf-8", errors="replace")
                total_sensory = 0
                matched_sensory = 0
                for line in content.split("\n"):
                    if line.startswith("## [E") or line.startswith("## 错误记录"):
                        total_sensory += 1
                if total_sensory > 0:
                    # 感性记录不需要逐条匹配，有理性规则就够
                    pass
                
    except Exception as e:
        logger.warning(f"epistemology-enforcer search failed: {e}")
        return {"total_matches": 0, "categories": [], "titles": [], "keys": [], "brief_summary": ""}
    
    total = sum(m["rational"] for m in matches)
    cats = [m["category"] for m in matches]
    
    if total == 0:
        return {"total_matches": 0, "categories": [], "titles": [], "keys": [], "brief_summary": ""}
    
    # 生成摘要
    cat_detail = ", ".join([f"{m['category']}({m['rational']}条)" for m in matches[:3]])
    if len(matches) > 3:
        cat_detail += f" 等{len(matches)}个分类"
    
    brief = f"经验库命中 {total} 条相关规则，分布在 {cat_detail}。"
    
    return {
        "total_matches": total,
        "categories": cats,
        "titles": matched_titles,
        "keys": matched_keys,
        "brief_summary": brief,
    }


def _build_context(keywords: list, search_result: dict, is_first_turn: bool) -> str:
    """构建注入到用户消息中的context文本。"""
    parts = []

    # 经验检索摘要（含命中规则标题，给模型可操作的线索）
    if search_result["total_matches"] > 0:
        titles = "；".join(search_result.get("titles", [])[:4])
        parts.append(
            f"【🔍 经验预检索】命中 {search_result['total_matches']} 条规则：{titles}。"
            f"应用前先调 epistemology_search() 看详情"
        )
    elif is_first_turn:
        # 首条消息且无匹配→简短提示
        parts.append(
            "【经验预检索】未找到直接匹配的经验记录"
        )

    # 强制铁律（精简版）
    parts.append(
        "【铁律】报错先 epistemology_search → 修后 epistemology_record → 新任务前 epistemology_rules"
    )

    return "\n\n".join(parts)


def _on_pre_llm_call(**kwargs):
    """每次LLM调用前，自动检索AI认识论经验库+注入铁律。

    仅对maintainer本人（sender_id=example-user）或 sender_id 为空（桌面/CLI）时执行。
    每轮消息都做一次轻量级规则匹配（<50ms）；同一会话内只注入新命中的规则。
    """
    sender_id = kwargs.get("sender_id", "")
    user_message = kwargs.get("user_message", "")
    is_first_turn = kwargs.get("is_first_turn", False)
    session_id = kwargs.get("session_id", "") or ""

    # 非maintainer的消息不加（节省群聊token）
    if sender_id and sender_id != "example-user":
        return None

    # 提取关键词
    keywords = _extract_keywords(user_message) if user_message else []

    # 每轮轻量检索；仅当"新命中规则"或首轮时注入摘要（会话去重，防每轮刷屏）
    search_result = {"total_matches": 0, "categories": [], "titles": [], "keys": [], "brief_summary": ""}
    if keywords:
        found = _search_rational_rules(keywords)
        if found["total_matches"] > 0:
            new_keys = _novel_rule_keys(session_id, found["keys"])
            if is_first_turn or new_keys:
                search_result = found

    context = _build_context(keywords, search_result, is_first_turn)
    if context.strip():
        return {"context": context}
    return None


# ── v3.1: 工具失败提醒链（transform_tool_result hook）─────────────────────────
# 工具失败时，在结果字符串尾部就地追加"先查经验库"提醒——失败发生当刻模型即可见，
# 不再依赖模型记忆或下一轮注入。status/error_message 由 Hermes 框架算好传入。
_FAIL_MARK = "⚙️【工具失败"
_SESSION_FAIL_COUNT: dict = {}
_SESSION_FAIL_MAX = 64


def _on_transform_tool_result(**kwargs):
    """transform_tool_result hook：工具报错→追加认识论提醒；其余原样放行（返回None即不改）。"""
    try:
        if kwargs.get("status") != "error":
            return None
        tool_name = str(kwargs.get("tool_name") or "")
        if tool_name.startswith("epistemology_"):
            return None
        result = kwargs.get("result")
        if not isinstance(result, str) or _FAIL_MARK in result:
            return None

        sid = kwargs.get("session_id") or "_global"
        n = _SESSION_FAIL_COUNT.get(sid, 0) + 1
        _SESSION_FAIL_COUNT[sid] = n
        if len(_SESSION_FAIL_COUNT) > _SESSION_FAIL_MAX:
            for stale in list(_SESSION_FAIL_COUNT)[: len(_SESSION_FAIL_COUNT) - _SESSION_FAIL_MAX]:
                _SESSION_FAIL_COUNT.pop(stale, None)

        err = " ".join(str(kwargs.get("error_message") or "").split())[:140]
        err_part = f" | {err}" if err else ""
        if n >= 3:
            tip = (
                f"\n\n{_FAIL_MARK}·认识论提醒⚠️累计{n}次】{tool_name}{err_part}\n"
                "→ 停止盲目试错！先 epistemology_search(query='上面错误的关键词') 查历史方案，"
                "命中方案直接套用；确实无经验再逐项排查，解决后 epistemology_record。"
            )
        else:
            tip = (
                f"\n\n{_FAIL_MARK}·认识论提醒】{tool_name}{err_part}（本会话第{n}次）\n"
                "→ 铁律：先 epistemology_search(query='上面错误的关键词') 查经验库；"
                "无经验则排查，解决后 epistemology_record 记录。"
            )
        return result + tip
    except Exception:
        return None


def register(ctx):
    """注册 hooks 到 Hermes 插件系统（v3.1）。"""
    ctx.register_hook("pre_llm_call", _on_pre_llm_call)
    ctx.register_hook("transform_tool_result", _on_transform_tool_result)
    logger.info("epistemology-enforcer v3.1 loaded: 自动预检索+铁律+工具失败提醒链已挂载")
