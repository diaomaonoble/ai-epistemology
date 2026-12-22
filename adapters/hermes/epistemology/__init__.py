"""Epistemology memory plugin — MemoryProvider for AI认识论.

AI认识论是一个可解释的经验学习引擎，提供双向闭环：失败调试+成功提取模式，
三层语义签名，context-aware检索，solution lifecycle管理。

插件自动在每轮检索相关经验，并在检测到错误/成功模式时自动记录。

Config: 
  - AI认识论脚本目录: ~/.qclaw/skills/AI认识论/ 或 ~/.hermes/skills/AI认识论/
  - 向量模型: qwen3-embedding:8b@Ollama
"""

from __future__ import annotations
import sys

import json
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent.memory_manager import sanitize_context
from agent.memory_provider import MemoryProvider
from tools.registry import tool_error

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Python 解释器解析
# ---------------------------------------------------------------------------

def _get_python() -> str:
    """获取可用的 Python 解释器路径。
    
    优先级：
    1. 独立工具 Python 环境（有 requests/numpy 等依赖）
    2. 系统 Python
    3. "python" 回退
    """
    dependency_root = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "hermes" / ".venv"
    candidates = [
        dependency_root / "Scripts" / "python.exe",
        dependency_root / "bin" / "python",
        Path(sys.executable),
    ]
    for cand in candidates:
        if cand.exists():
            return str(cand)
    return "python"


# ---------------------------------------------------------------------------
# 工具 schemas
# ---------------------------------------------------------------------------

SEARCH_SCHEMA = {
    "name": "epistemology_search",
    "description": (
        "检索AI认识论经验库中的相关历史方案。IMPORTANT: 遇到错误或问题时，"
        "优先调用此工具搜索已有经验，不要盲目试错。适合场景：遇到报错、"
        "工具失败、配置问题、环境异常等。按语义相似度检索，返回最相关的"
        "历史解决方案。"
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "问题或错误描述，如 'CDP connection timeout'",
            },
            "top_k": {
                "type": "integer",
                "description": "返回结果数量 (default 5)",
                "default": 5,
            },
            "auto_category": {
                "type": "boolean",
                "description": "是否自动推断分类并限定范围 (default True)",
                "default": True,
            },
        },
        "required": ["query"],
    },
}

RECORD_SCHEMA = {
    "name": "epistemology_record",
    "description": (
        "记录一条经验到AI认识论。IMPORTANT: 解决问题后主动调用此工具记录经验，"
        "不要等用户要求。适合场景：多次尝试后找到解决方案、发现非显而易见的"
        "workaround、工具行为异常、配置踩坑。包括错误分类、触发条件、"
        "解决方案和结果。自动生成语义签名，便于后续检索。"
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "description": "分类编号，如 '01' (Edge浏览器), '07' (Python环境)",
            },
            "error_type": {
                "type": "string",
                "description": "错误类型，如 '超时', '连接失败'",
            },
            "trigger": {
                "type": "string",
                "description": "触发条件描述",
            },
            "action": {
                "type": "string",
                "description": "采取的解决方案",
            },
            "result": {
                "type": "string",
                "description": "结果: 'success' 或 'fail'",
                "enum": ["success", "fail"],
            },
        },
        "required": ["category", "error_type", "trigger", "action", "result"],
    },
}

RULES_SCHEMA = {
    "name": "epistemology_rules",
    "description": (
        "查看AI认识论中已提炼的规律。规律是从多次成功/失败经验中自动提炼的"
        "可复用规则（触发≥3次、成功率≥80%、跨度≥7天）。开始新任务前可查看"
        "相关领域的规律，避免重复踩坑。"
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "description": "分类编号过滤，如 '01' (可选)",
            },
            "signature": {
                "type": "string",
                "description": "精确签名过滤，如 'EDGE_TIMEOUT_001' (可选)",
            },
        },
        "required": [],
    },
}

ALL_TOOL_SCHEMAS = [SEARCH_SCHEMA, RECORD_SCHEMA, RULES_SCHEMA]


def _format_search_results(ranked: list, top_k: int) -> str:
    """给模型真实经验摘录；文件级线索与具体经验明确区分。"""
    if not ranked:
        return ""
    parts = ["## AI认识论经验检索结果（排序分不是成功概率，请核对适用条件）"]
    for i, item in enumerate(ranked[:top_k], 1):
        exp_id = item.get("exp_id", "")
        if not exp_id:
            continue
        file_level = exp_id.endswith(("/感性.md", "/理性.md"))
        label = "文件级线索" if file_level else "经验"
        parts.append(f"\n### {i}. {label}: {exp_id} (排序分: {item.get('rerank_score', 0):.2f})")
        if file_level or item.get("actionable") is False:
            parts.append("适用性: 仅作线索，未验证或原文不完整，不可直接套用。")
        if item.get("category"):
            parts.append(f"分类: {item['category']}")
        if item.get("signature"):
            parts.append(f"签名: {item['signature']}")
        if item.get("file_path"):
            parts.append(f"来源: {item['file_path']}")
        if item.get("content_preview"):
            parts.append(f"原记录摘录: {item['content_preview'][:950]}")
        elif file_level:
            parts.append("尚未定位具体经验条目，不能直接套用。")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 路径解析
# ---------------------------------------------------------------------------

def get_epistemology_dir() -> Optional[Path]:
    """Explicit isolated roots never silently fall back to the production library."""
    explicit = os.environ.get("WORKSPACE_ROOT")
    if explicit:
        path = Path(explicit).expanduser().resolve()
        return path if (path / "scripts").is_dir() else None
    home = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes")))
    # Preserve the established shared store before considering migrated copies.
    # A copied HERMES_HOME/shared tree may exist but contain months-old data.
    candidates = [Path.home() / ".qclaw" / "skills" / "AI认识论",
                  Path.home() / ".hermes" / "shared" / "AI认识论",
                  home / "shared" / "AI认识论", home / "skills" / "AI认识论"]
    required = ("unified_search.py", "log_entry.py", "classify_error.py")
    for path in candidates:
        if all((path / "scripts" / name).is_file() for name in required):
            resolved = (path / "scripts").resolve().parent
            return resolved
    return None


def get_scripts_dir(ep_dir: Path) -> Path:
    """获取scripts目录。"""
    return ep_dir / "scripts"


# ---------------------------------------------------------------------------
# MemoryProvider 实现
# ---------------------------------------------------------------------------

class EpistemologyMemoryProvider(MemoryProvider):
    """AI认识论 MemoryProvider — 经验学习系统的Hermes接入。"""

    def __init__(self):
        self._epistemology_dir: Optional[Path] = None
        self._scripts_dir: Optional[Path] = None
        self._python: str = "python"
        self._prefetch_result = ""
        self._prefetch_lock = threading.Lock()
        self._prefetch_thread: Optional[threading.Thread] = None
        self._prefetch_thread_started_at: float = 0.0
        self._turn_count = 0
        self._initialized = False

    @property
    def name(self) -> str:
        return "epistemology"

    def is_available(self) -> bool:
        """检查AI认识论是否可用：无网络调用，只检查文件和依赖。"""
        ep_dir = get_epistemology_dir()
        if not ep_dir:
            logger.debug("Epistemology: not found")
            return False
        
        # 检查核心脚本存在
        scripts = ep_dir / "scripts"
        required = ["unified_search.py", "log_entry.py", "classify_error.py"]
        for name in required:
            if not (scripts / name).exists():
                logger.debug(f"Epistemology: missing {name}")
                return False
        
        # Vector search is optional; Markdown recording/search is independently available.
        self._epistemology_dir = ep_dir
        self._scripts_dir = get_scripts_dir(ep_dir)
        self._python = _get_python()
        return True

    def get_config_schema(self) -> List[Dict[str, Any]]:
        """返回配置字段。当前无额外配置需求。"""
        return []

    def save_config(self, values: Dict[str, Any], hermes_home: str) -> None:
        """无配置需要保存。"""
        pass

    def initialize(self, session_id: str, **kwargs) -> None:
        """初始化：检查目录、预热向量索引。"""
        if not self.is_available():
            logger.warning("Epistemology: not available")
            return

        # 检查 Ollama 是否运行（用于向量检索）
        # Optional embedding is probed lazily by the search engine, never blocks startup.
        
        self._initialized = True
        logger.info(f"Epistemology initialized: {self._epistemology_dir}")

    def _check_ollama(self) -> bool:
        """检查Ollama是否运行。"""
        try:
            result = subprocess.run(
                ["ollama", "list"],
                capture_output=True,
                timeout=5,
    creationflags=134217728 if sys.platform == 'win32' else 0,)
            if result.returncode == 0:
                # 检查模型是否存在
                if "qwen3-embedding" in result.stdout.decode("utf-8", errors="replace"):
                    return True
        except Exception:
            pass
        logger.debug("Epistemology: Ollama not running or model missing")
        return False

    def system_prompt_block(self) -> str:
        """返回系统提示块。"""
        if not self._initialized:
            return ""
        
        return (
            "# AI认识论记忆\n"
            "Active. 你有一个经验学习系统(AI认识论)，记录了各种错误类型及其解决方案。\n"
            "遇到错误时，优先使用 epistemology_search 检索相关经验。\n"
            "成功解决问题后，使用 epistemology_record 记录经验。\n"
            "使用 epistemology_rules 查看已提炼的规律。"
        )

    def _start_prefetch(self, query, session_id=""):
        key = (session_id, query)
        with self._prefetch_lock:
            old_thread = self._prefetch_thread
            if old_thread and old_thread.is_alive():
                if getattr(self, "_prefetch_key", None) != key:
                    self._prefetch_key = key
                    self._prefetch_result = ""
                    self._prefetch_pending = key  # one bounded latest request
                return old_thread
            self._prefetch_key = key
            self._prefetch_pending = None
            self._prefetch_result = ""
            def run():
                current = key
                while True:
                    try:
                        value = self._do_search(current[1], top_k=3, auto_category=True)
                    except Exception as exc:
                        logger.warning("Epistemology prefetch unavailable: %s", exc)
                        value = ""
                    with self._prefetch_lock:
                        if self._prefetch_key == current:
                            self._prefetch_result = value
                        pending = self._prefetch_pending
                        self._prefetch_pending = None
                        if pending is None:
                            self._prefetch_thread = None
                            return
                        current = pending
            self._prefetch_thread_started_at = time.monotonic()
            self._prefetch_thread = threading.Thread(target=run, daemon=True, name="epistemology-prefetch")
            thread = self._prefetch_thread
            thread.start()
            return thread

    def prefetch(self, query: str, *, session_id: str = "") -> str:
        if not self._initialized or not query or self._is_trivial_prompt(query):
            return ""
        key = (session_id, query)
        with self._prefetch_lock:
            if getattr(self, "_prefetch_key", None) == key and self._prefetch_result:
                result = self._prefetch_result
                self._prefetch_result = ""
                return result
        thread = self._start_prefetch(query, session_id)
        if thread is None:
            return ""
        thread.join(timeout=2.0)
        with self._prefetch_lock:
            if getattr(self, "_prefetch_key", None) != key:
                return ""
            result = self._prefetch_result
            self._prefetch_result = ""
            return result

    def queue_prefetch(self, query: str, *, session_id: str = "") -> None:
        if self._initialized and query and not self._is_trivial_prompt(query):
            self._start_prefetch(query, session_id)

    def _subprocess_env(self):
        env = os.environ.copy()
        env["WORKSPACE_ROOT"] = str(self._epistemology_dir)
        env["PYTHONIOENCODING"] = "utf-8"
        env["EPISTEMOLOGY_BROADCAST"] = "0"
        return env

    def _do_search(self, query: str, top_k: int = 5, auto_category: bool = True) -> str:
        if not self._scripts_dir or not (self._scripts_dir / "unified_search.py").is_file():
            raise RuntimeError("Search engine script is missing")
        if not 1 <= top_k <= 50:
            raise ValueError("top_k must be between 1 and 50")
        home = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes")))
        scratch = home / "cache" / "scratch" / "epistemology"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="search_", dir=scratch) as work:
            output = Path(work) / "result.json"
            args = [self._python, str(self._scripts_dir / "unified_search.py"),
                    "--top-k", str(top_k), "--output", str(output)]
            if not auto_category:
                args.append("--no-category-filter")
            args.extend(["--", query])
            r = subprocess.run(args, capture_output=True, timeout=30, env=self._subprocess_env(),
                               cwd=str(self._scripts_dir.parent),
                               creationflags=134217728 if sys.platform == "win32" else 0)
            if r.returncode != 0:
                raise RuntimeError("Search subprocess failed: " + r.stderr.decode("utf-8", errors="replace")[-1000:])
            if not output.is_file():
                raise RuntimeError("Search subprocess returned no result file")
            data = json.loads(output.read_text(encoding="utf-8"))
        if not isinstance(data.get("ranked_results"), list):
            raise RuntimeError("Invalid search result schema")
        text = _format_search_results(data["ranked_results"], top_k)
        warnings = data.get("warnings") or []
        if warnings:
            text = "检索降级提示: " + "; ".join(str(x) for x in warnings) + "\n" + (text or "未找到相关经验")
        return text

    def _is_trivial_prompt(self, text: str) -> bool:
        """判断是否是无意义的prompt。"""
        if not text:
            return True
        stripped = text.strip().lower()
        if stripped.startswith("/"):
            return True
        trivial_patterns = r"^(yes|no|ok|okay|sure|thanks|thank you|y|n|yep|nope|yeah|nah|continue|go ahead|do it|proceed|got it|cool|nice|great|done|next|lgtm|k)$"
        if re.match(trivial_patterns, stripped):
            return True
        return False

    def sync_turn(self, user_content: str, assistant_content: str, *, session_id: str = "",
                  messages: Optional[List[Dict[str, Any]]] = None) -> None:
        # A keyword is not evidence of a solved incident. Explicit record tools carry
        # the user's actual trigger/action/outcome; do not manufacture successes.
        return None

    def _auto_record(self, user_content: str, assistant_content: str) -> None:
        logger.debug("Unstructured automatic recording disabled; use epistemology_record")

    def on_turn_start(self, turn_number: int, message: str, **kwargs) -> None:
        """跟踪轮次。"""
        self._turn_count = turn_number

    def get_tool_schemas(self) -> List[Dict[str, Any]]:
        """返回工具 schemas。
        
        始终返回完整 schemas，即使未初始化。原因：MemoryManager 在
        register_provider() 时就调用 get_tool_schemas() 建立工具索引，
        而 initialize() 在注册之后才被调用。如果此时返回空列表，
        工具将不会被注册到 agent 的工具表中。
        """
        return list(ALL_TOOL_SCHEMAS)

    def handle_tool_call(self, tool_name: str, args: Dict[str, Any], **kwargs) -> str:
        """处理工具调用。"""
        if not self._initialized:
            return tool_error("Epistemology not initialized")

        try:
            if tool_name == "epistemology_search":
                query = args.get("query", "")
                if not isinstance(query, str) or not query.strip():
                    return tool_error("query must be a nonempty string")
                top_k = args.get("top_k", 5)
                auto_cat = args.get("auto_category", True)
                if type(top_k) is not int or not 1 <= top_k <= 50:
                    return tool_error("top_k must be an integer between 1 and 50")
                if type(auto_cat) is not bool:
                    return tool_error("auto_category must be a boolean")
                
                result = self._do_search(query, top_k=top_k, auto_category=auto_cat)
                if not result:
                    return json.dumps({"result": "未找到相关经验"})
                return json.dumps({"result": result})

            elif tool_name == "epistemology_record":
                category = args.get("category", "")
                error_type = args.get("error_type", "")
                trigger = args.get("trigger", "")
                action = args.get("action", "")
                result = args.get("result", "")
                
                if not all([category, error_type, trigger, action, result]):
                    return tool_error("Missing required parameters")
                
                record_result = self._do_record(
                    category, error_type, trigger, action, result
                )
                return json.dumps({"result": record_result})

            elif tool_name == "epistemology_rules":
                category = args.get("category")
                signature = args.get("signature")
                
                result = self._do_rules(category=category, signature=signature)
                return json.dumps({"result": result})

            return tool_error(f"Unknown tool: {tool_name}")

        except Exception as e:
            logger.error(f"Epistemology tool {tool_name} failed: {e}")
            return tool_error(f"Epistemology {tool_name} failed: {e}")

    def _do_record(self, category: str, error_type: str, trigger: str, action: str, result: str) -> str:
        if not self._scripts_dir or not (self._scripts_dir / "log_entry.py").is_file():
            raise RuntimeError("Recording script is missing")
        if result not in {"success", "fail"}:
            raise ValueError("result must be success or fail")
        args = [self._python, str(self._scripts_dir / "log_entry.py"),
                "--component=" + category, "--subcategory=" + error_type,
                "--error-type=" + error_type, "--condition=" + trigger,
                "--solution=" + action, "--result=" + result, "--no-broadcast"]
        r = subprocess.run(args, capture_output=True, timeout=30, env=self._subprocess_env(),
                           cwd=str(self._scripts_dir),
                           creationflags=134217728 if sys.platform == "win32" else 0)
        if r.returncode:
            raise RuntimeError("Recording failed: " + r.stderr.decode("utf-8", errors="replace")[-1000:])
        rec = json.loads(r.stdout.decode("utf-8").splitlines()[0])
        root = self._epistemology_dir.resolve()
        target = (root / rec["file"]).resolve()
        if not target.is_relative_to(root / "memory") or not target.is_file():
            raise RuntimeError("Recording returned an invalid or missing target file")
        eid = rec.get("error_id", "")
        text = target.read_text(encoding="utf-8")
        blocks = re.split(r"(?=^## 错误记录 \[)", text, flags=re.MULTILINE)
        matches = [b for b in blocks if b.startswith(f"## 错误记录 [{eid}]")]
        if not eid or len(matches) != 1:
            raise RuntimeError("Recording read-back ID is missing or ambiguous")
        block = matches[0]
        for label, value in {"错误类型":error_type,"触发条件":trigger,"解决方案":action,"结果":result}.items():
            encoded = value.replace(chr(13)+chr(10),chr(10)).replace(chr(13),chr(10)).replace(chr(10),chr(10)+"  ")
            if f"- **{label}**: {encoded}\n" not in block:
                raise RuntimeError("Recording read-back field mismatch: " + label)
        rec["verified"] = True
        rec["path"] = str(target)
        self._update_vector_index_async(exp_id=eid,category=target.parent.name,
                                       text=f"{error_type}: {trigger} → {action}",exp_type="感性")
        return json.dumps(rec, ensure_ascii=False)

    def _update_vector_index_async(
        self, exp_id: str, category: str, text: str, exp_type: str
    ):
        """异步更新向量索引，不阻塞主流程。"""
        vec_script = self._scripts_dir / "vector_store.py"
        if not vec_script.exists():
            return
        t = threading.Thread(
            target=self._do_vector_add,
            args=(vec_script, exp_id, category, text, exp_type),
            daemon=True,
            name=f"vec-add-{exp_id}",
        )
        t.start()

    def _do_vector_add(
        self, vec_script: Path, exp_id: str,
        category: str, text: str, exp_type: str,
    ):
        """后台执行向量库添加。"""
        try:
            subprocess.run(
                [self._python, str(vec_script), "add",
                 "--id", exp_id,
                 "--text", text,
                 "--category", category,
                 "--type", exp_type],
                capture_output=True,
                timeout=15,
                cwd=str(self._scripts_dir), env=self._subprocess_env(),
                check=True,
                creationflags=134217728 if sys.platform == 'win32' else 0)
        except Exception as exc:
            logger.warning("Optional vector index update failed (Markdown saved): %s", exc)

    def _do_rules(self, category: Optional[str] = None, signature: Optional[str] = None) -> str:
        if not self._epistemology_dir:
            raise RuntimeError("Experience library is not initialized")
        memory = self._epistemology_dir / "memory"
        if not memory.exists():
            return "未找到匹配的规律"
        parts = []
        for folder in sorted(memory.iterdir()):
            if not folder.is_dir():
                continue
            if category and not (folder.name == category or folder.name.startswith(category + "-")):
                continue
            source = folder / "理性.md"
            if not source.is_file():
                continue
            content = source.read_text(encoding="utf-8-sig")
            if signature:
                exact = r"(?<![A-Za-z0-9_])" + re.escape(signature) + r"(?![A-Za-z0-9_])"
                sections = re.split(r"(?=^#{2,3} )", content, flags=re.MULTILINE)
                selected = []
                for section in sections:
                    identities = []
                    for line in section.splitlines():
                        if re.match(r"^#{2,3} ", line) or re.match(r"^- \*\*(?:Error Signature|semantic_signature|exact_signature|签名)\*\*:", line):
                            identities.append(line)
                    if any(re.search(exact, line) for line in identities):
                        selected.append(section)
                if not selected:
                    continue
                content = "\n".join(selected)
            parts.append(f"\n## {folder.name}\n来源: {source}\n{content}")
        return "\n".join(parts) if parts else "未找到匹配的规律"

    def shutdown(self) -> None:
        """关闭。"""
        thread = self._prefetch_thread
        if thread and thread.is_alive():
            thread.join(timeout=5.0)


# ---------------------------------------------------------------------------
# Plugin entry point
# ---------------------------------------------------------------------------

def register(ctx) -> None:
    """注册Epistemology作为memory provider插件。"""
    ctx.register_memory_provider(EpistemologyMemoryProvider())
