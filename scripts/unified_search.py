#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
unified_search.py - 多路融合检索引擎 (P0 方向1)
四路召回 + 融合重排 + 可解释性输出

使用 subprocess 调用 category_search.py，避免其模块级 stdout 重定向副作用。
"""

import json
import os
import re
import sys
import subprocess
import warnings
import math
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

IMPORT_WARNINGS = []
try:
    from vector_store import semantic_search
except Exception as exc:
    IMPORT_WARNINGS.append(f"semantic_vector unavailable: {exc}")
    semantic_search = None
try:
    from graph_store import ExperienceGraph
except Exception as exc:
    IMPORT_WARNINGS.append(f"graph_traversal unavailable: {exc}")
    ExperienceGraph = None

SKILL_DIR = Path(os.environ.get('WORKSPACE_ROOT') or SCRIPTS_DIR.parent).expanduser().resolve()
CATEGORY_SEARCH = SCRIPTS_DIR / "category_search.py"

# ═══════════════════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════════════════

DEFAULT_WEIGHTS = {
    "semantic_vector":  0.10,
    "signature_exact":  0.15,
    "graph_traversal":  0.10,
    "context_match":    0.15,
    "keyword_match":    0.10,
    "fulltext_grep":    0.40,
}

# 分类关键词 → 分类目录名（用于预筛）
# 与 classify_error.py 的 COMPONENT_MAP 保持一致
CATEGORY_KEYWORDS = {
    "01-Edge浏览器":     ["edge", "cdp", "devtools", "playwright", "websocket", "浏览器"],
    "02-B站API":       ["bilibili", "bvid", "api.bilibili", "评论", "弹幕"],
    "03-文件处理":      ["excel", "xlsx", "csv", "encoding", "gbk", "bom", "文件"],
    "05-AstrBot微信":   ["wechat", "wx", "企微", "message", "微信"],
    "06-定时任务":      ["cron", "schedule", "定时", "提醒", "remind"],
    "07-Python环境":    ["python", "pip", "module", "import", "模块"],
    "08-Node.js环境":   ["node", "npm", "npx", "node_modules"],
    "09-动效生成":      ["gsap", "ffmpeg", "动效", "animation"],
    "09-视频处理":      ["jianying", "capcut", "剪映", "字幕"],
    "10-多信源采集":    ["采集", "爬虫", "scrape", "crawl", "搜索"],
    "11-Hermes-Kanban": ["hermes", "kanban", "orchestrator", "worker"],
    "99-其他":          [],  # 兜底
}


def infer_categories(query: str, max_categories: int = 3) -> list:
    """从 query 推断最相关的分类目录名列表。

    返回分类目录名列表，如 ["01-Edge浏览器", "07-Python环境"]。
    如果无法推断，返回空列表（表示不限制，全量检索）。
    """
    query_lower = query.lower()
    scores = {}
    for cat_dir, keywords in CATEGORY_KEYWORDS.items():
        if not keywords:
            continue
        score = sum(1 for kw in keywords if kw.lower() in query_lower)
        if score > 0:
            scores[cat_dir] = score

    if not scores:
        return []

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [cat_dir for cat_dir, _ in ranked[:max_categories]]


def _cat_dir_to_code(cat_dir: str) -> str:
    """从分类目录名提取编号，如 '01-Edge浏览器' → '01'"""
    m = re.match(r'(\d+)', cat_dir)
    return m.group(1) if m else "99"




# ═══════════════════════════════════════════════════════════════════════════
# 辅助：subprocess 调用 category_search.py
# ═══════════════════════════════════════════════════════════════════════════

def _call_category_search(args: list, timeout: int = 5) -> dict:
    """Isolated CLI call; propagate the same root and expose child failures."""
    try:
        env = dict(os.environ, WORKSPACE_ROOT=str(SKILL_DIR), PYTHONIOENCODING='utf-8')
        result = subprocess.run([sys.executable, str(CATEGORY_SEARCH)] + args,
            env=env, capture_output=True, text=True, encoding='utf-8', timeout=timeout,
            creationflags=134217728 if sys.platform == 'win32' else 0)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or f'exit {result.returncode}')
        data = json.loads(result.stdout)
        for message in data.get('warnings', []): warnings.warn(str(message), RuntimeWarning)
        return data
    except Exception as exc:
        warnings.warn(f'category_search unavailable: {exc}', RuntimeWarning)
        return {}


# ═══════════════════════════════════════════════════════════════════════════
# 1. 四路召回
# ═══════════════════════════════════════════════════════════════════════════

def recall_semantic_vector(query: str, top_k: int = 10, categories: list = None) -> list:
    """One embedding request per query; inferred categories are only hints."""
    if semantic_search is None:
        return []
    results = semantic_search(query, top_k=top_k)
    return [dict(item, path='semantic_vector') for item in results]


RECORD_HEADER = re.compile(r'^##(?: 错误记录)?\s+\[(E\d{8,})\](?:\s*\[sig:\s*([^\]]+)\])?', re.MULTILINE)


def _read_source(source):
    try:
        return source.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError) as exc:
        warnings.warn(f'Cannot read {source}: {exc}', RuntimeWarning)
        return ''


def _record_blocks(text):
    headers = list(RECORD_HEADER.finditer(text))
    for i, header in enumerate(headers):
        yield header.group(1), header.group(2) or '', text[header.start():headers[i+1].start() if i+1<len(headers) else len(text)]


def _source_path(value):
    path = Path(value).expanduser()
    path = (path if path.is_absolute() else SKILL_DIR / path).resolve()
    if not path.is_relative_to((SKILL_DIR / 'memory').resolve()):
        raise ValueError(f'Source outside WORKSPACE_ROOT/memory: {path}')
    return path


def recall_signature_exact(query: str, error_text: str = None, categories: list = None) -> list:
    text = error_text or query
    tokens = re.findall(r'\b(?:[0-9a-f]{12}|[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+)\b', text, re.IGNORECASE)
    if not tokens:
        # classify_error wraps stdout/stderr at import time: isolate its legacy CLI.
        script = SCRIPTS_DIR / 'classify_error.py'
        try:
            env = dict(os.environ, WORKSPACE_ROOT=str(SKILL_DIR), PYTHONIOENCODING='utf-8')
            process = subprocess.run([sys.executable, str(script), text], env=env,
                                     capture_output=True, text=True, encoding='utf-8', timeout=3,
                                     creationflags=134217728 if sys.platform=='win32' else 0)
            match = re.search(r'语义签名:\s*(\S+)', process.stdout)
            if process.returncode or not match: return []
            tokens = [match.group(1)]
        except Exception as exc:
            warnings.warn(f'signature classification unavailable: {exc}', RuntimeWarning)
            return []
    results = []
    for sig in dict.fromkeys(tokens):
        data = _call_category_search(['--sig', sig])
        for item in data.get('results', []):
            source = _source_path(item['file'])
            for block in item.get('matches', []):
                if not isinstance(block, str): continue
                header = RECORD_HEADER.match(block)
                if not header or (header.group(2) or '').casefold() != sig.casefold(): continue
                results.append({'exp_id':header.group(1), 'score':.9,
                                'path':'signature_exact', 'signature':sig,
                                'file_path':str(source), 'category':source.parent.name,
                                'content_preview':block[:500]})
    return results


def recall_graph_traversal(query: str, known_exp_ids: list = None, max_depth: int = 2, categories: list = None) -> list:
    if ExperienceGraph is None: return []
    graph = ExperienceGraph()
    if not known_exp_ids: return []  # Never request another query embedding here.
    results = []
    for item in graph.get_all_related(known_exp_ids, max_depth):
        node = item.get('node', {})
        category = item.get('category', node.get('category',''))
        if categories and category not in categories: continue
        results.append({'exp_id':item.get('exp_id', node.get('exp_id', item['node_id'])),
                        'category':category, 'file_path':item.get('file_path', node.get('file_path','')),
                        'type':item.get('type',node.get('type','')), 'score':item['weight'],
                        'relation':item.get('relation',''), 'depth':item.get('depth',0), 'path':'graph_traversal'})
    return results


def recall_fulltext_grep(query: str, categories: list = None, top_k: int = 10) -> list:
    """Standard-library full text, independent of rg/numpy/Ollama/graph availability."""
    memory_dir = SKILL_DIR / 'memory'
    keywords = [kw for kw in query.split() if len(kw) >= 2][:6]
    if not memory_dir.is_dir() or not keywords: return []
    keyword_weights = [4 if len(keywords)>1 and ('-' in kw or any(ch.isdigit() for ch in kw)) else 1 for kw in keywords]
    patterns = [re.compile(rf'(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])' if kw.isascii() else re.escape(kw), re.IGNORECASE) for kw in keywords]
    candidates = []
    for source in sorted(memory_dir.glob('*/感性.md')):
        if categories and source.parent.name not in categories: continue
        for eid, sig, block in _record_blocks(_read_source(source)):
            hits = [bool(pattern.search(block)) for pattern in patterns]
            if not any(hits): continue
            candidates.append({'exp_id':eid, 'score':.10+.75*sum(w for w,hit in zip(keyword_weights,hits) if hit)/sum(keyword_weights),
                               'path':'fulltext_grep', 'category':source.parent.name, 'file_path':str(source),
                               'signature':sig, 'content_preview':' '.join(block.split())[:500]})
    return sorted(candidates,key=lambda row:row['score'],reverse=True)[:max(0,top_k)]


def recall_context_match(query: str, current_context: dict = None, categories: list = None) -> list:
    results = []
    data = _call_category_search(['--ctx',query,'--top','5'])
    for item in data.get('results',[]):
        source = _source_path(item['file'])
        if categories and source.parent.name not in categories: continue
        results.append(dict(item, path='context_match', exp_id=item.get('exp_id',''),
                            file_path=str(source), category=source.parent.name,
                            content_preview=item.get('preview','')))
    queries = [[cat]+query.split()[:5] for cat in categories] if categories else [['--global']+query.split()[:5]]
    for args in queries:
        data = _call_category_search(args)
        for item in data.get('results',[]):
            source = _source_path(item['file'])
            for match in item.get('matches',[]):
                record = match if isinstance(match,dict) else {'context':str(match)}
                results.append({'exp_id':record.get('exp_id',source.parent.name+'/'+source.name),
                    'file_path':str(source),'category':source.parent.name,'score':.3,'path':'keyword_match',
                    'content_preview':record.get('context','')[:500]})
    return results


# ═══════════════════════════════════════════════════════════════════════════
# 2. 融合重排
# ═══════════════════════════════════════════════════════════════════════════

def get_experience_excerpt(exp_id: str, category: str, file_path: str = None) -> dict | None:
    """Use source + id, never silently read another category for a stale index."""
    if not re.fullmatch(r'E\d{8,}', exp_id): return None
    memory = SKILL_DIR / 'memory'
    if file_path:
        candidates = [_source_path(file_path)]
    elif category:
        candidates = [p for p in memory.glob('*/感性.md')
                      if p.parent.name == category or (category.isdigit() and p.parent.name.startswith(category+'-'))]
    else:
        candidates = list(memory.glob('*/感性.md'))
    matches = []
    for source in candidates:
        if not source.is_file(): continue
        for eid, sig, block in _record_blocks(_read_source(source)):
            if eid == exp_id: matches.append((source,block))
    if len(matches) != 1:
        if len(matches)>1: warnings.warn(f'Ambiguous experience id {exp_id}; include file_path', RuntimeWarning)
        return None
    source,block = matches[0]
    fields = {}
    for label,aliases in {'错误类型':('错误类型','error_type'),'触发条件':('触发条件','trigger'),
                          '解决方案':('解决方案','action'),'结果':('结果','result')}.items():
        for alias in aliases:
            match = re.search(rf'^- \*\*{alias}\*\*:\s*(.*?)(?=^- \*\*[^\n]+\*\*:|^## |\Z)', block, re.MULTILINE|re.DOTALL)
            if match:
                fields[label] = ' '.join(match.group(1).split())
                break
    status_words = {'success','fail','failure','pending','unknown','待处理','未知','成功','失败','已解决','待验证','无','none','n/a'}
    action = fields.get('解决方案','').strip()
    outcome = fields.get('结果','').strip().lower()
    actionable = bool(action and action.lower() not in status_words and re.match(r'^(success|成功|通过|已验证)(?:\b|[，。；:：]|$)',outcome))
    if any(marker in block for marker in ('损坏字节','UTF8损坏','UTF-8损坏','[CORRUPT')): actionable = False
    if action.lower() in status_words:
        excerpt = '\n'.join(filter(None,[
            f"问题描述（原错误类型字段）: {fields['错误类型'][:420]}" if fields.get('错误类型') else '',
            f"处理过程（原触发条件字段，须核对）: {fields['触发条件'][:520]}" if fields.get('触发条件') else '',
            f"结果（原记录，未验证）: {fields['结果'][:80]}" if fields.get('结果') else '',
            '解决方案字段仅为状态值或待处理；仅供源线索核查，非可执行经验。']))
    else:
        limits = {'错误类型':120,'触发条件':520,'解决方案':520,'结果':80}
        excerpt = '\n'.join(f'{label}: {fields[label][:limit]}' for label,limit in limits.items() if fields.get(label))
    return {'category':source.parent.name,'file_path':str(source),'content_preview':excerpt or ' '.join(block.split())[:500],
            'type':'感性','actionable':actionable}


def fuse_and_rerank(all_results: list, query: str, current_context: dict = None, weights: dict = None, top_k: int = 10) -> list:
    w = weights or DEFAULT_WEIGHTS
    fused = {}
    for original in all_results:
        try:
            row = dict(original)
            eid = row.get('exp_id','')
            if not eid: continue
            if re.fullmatch(r'E\d{8,}',eid):
                excerpt = get_experience_excerpt(eid,row.get('category',''),row.get('file_path') or None)
                if not excerpt:
                    warnings.warn(f'Discarded unresolved experience {eid} ({row.get("category","")})',RuntimeWarning)
                    continue
                row.update(excerpt)
            else:
                row['type'],row['actionable'] = 'file_candidate',False
                if row.get('file_path'):
                    source = _source_path(row['file_path'])
                else:
                    source = _source_path('memory/'+eid.replace('\\','/'))
                row['file_path'] = str(source)
                row['category'] = source.parent.name
                row['exp_id'] = eid = source.parent.name+'/'+source.name
                if not row.get('content_preview'):
                    if not source.is_file(): continue
                    row['content_preview'] = ' '.join(_read_source(source).split())[:500]
                if not row.get('content_preview'): continue
            key = (os.path.normcase(str(Path(row['file_path']).resolve())),eid)
            if key not in fused:
                fused[key] = {k:row.get(k,'') for k in ('exp_id','category','type','signature','file_path','content_preview','actionable')}
                fused[key]['paths'] = {}
            score = float(row.get('score',0))
            if not math.isfinite(score): continue
            path = row.get('path','unknown')
            fused[key]['paths'][path] = max(score,fused[key]['paths'].get(path,float('-inf')))
        except Exception as exc:
            warnings.warn(f'Discarded invalid candidate: {exc}',RuntimeWarning)
    ranked = []
    for entry in fused.values():
        paths = entry['paths']
        if not paths: continue
        denominator = sum(w.get(path,.05) for path in paths)
        entry['match_score'] = sum(score*w.get(path,.05) for path,score in paths.items())/denominator if denominator>0 else 0.
        entry['rerank_score'] = entry['match_score'] - (.08 if entry['type']=='file_candidate' else 0.)
        ranked.append(entry)
    return sorted(ranked,key=lambda item:item['rerank_score'],reverse=True)[:max(0,top_k)]


# ═══════════════════════════════════════════════════════════════════════════
# 3. 统一入口
# ═══════════════════════════════════════════════════════════════════════════

def search(query: str, error_text: str = None,
           current_context: dict = None,
           known_exp_ids: list = None,
           top_k: int = 10,
           recall_paths: list = None,
           categories: list = None,
           auto_infer_categories: bool = True,
           explain: bool = True) -> dict:
    """统一多路检索入口。
    
    Args:
        categories: 手动指定分类目录名列表，如 ["01-Edge浏览器"]
        auto_infer_categories: 是否自动从 query 推断分类（默认True）
    """
    all_paths = ["semantic_vector", "signature_exact", "graph_traversal", "context_match", "fulltext_grep"]
    if recall_paths:
        all_paths = [p for p in all_paths if p in recall_paths]

    # ══ 分类预筛 ══
    cats = categories
    if not cats and auto_infer_categories:
        cats = infer_categories(query)
    # cats 为空列表 = 无法推断 = 全量检索（向后兼容）

    all_results, messages, used = [], list(IMPORT_WARNINGS), []
    def recall(name, callback):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            try:
                rows = callback()
                all_results.extend(rows)
                used.append(name)
                return rows
            except Exception as exc:
                messages.append(f'{name} unavailable: {type(exc).__name__}: {exc}')
                return []
            finally:
                messages.extend(str(w.message) for w in caught)

    # Run reliable local recall first; inferred category hints may never exclude it.
    if "fulltext_grep" in all_paths:
        recall('fulltext_grep',lambda:recall_fulltext_grep(query,categories=categories,top_k=top_k*2))
    sv = []
    if "semantic_vector" in all_paths:
        sv = recall('semantic_vector',lambda:recall_semantic_vector(query,top_k=top_k*2,categories=cats))
    if "signature_exact" in all_paths:
        recall('signature_exact',lambda:recall_signature_exact(query,error_text,categories=cats))
    if "graph_traversal" in all_paths:
        seeds = known_exp_ids if known_exp_ids is not None else [
            {'exp_id':r['exp_id'],'category':r.get('category',''),'file_path':r.get('file_path','')}
            for r in sv[:1]]
        recall('graph_traversal',lambda:recall_graph_traversal(query,seeds,categories=cats))
    if "context_match" in all_paths:
        recall('context_match',lambda:recall_context_match(query,current_context,categories=cats))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        ranked = fuse_and_rerank(all_results,query,current_context=current_context,top_k=top_k)
    messages.extend(str(w.message) for w in caught)

    result = {
        "query": query,
        "recall_paths_used": used,
        "warnings": list(dict.fromkeys(messages)),
        "categories_inferred": cats,
        "category_filter_active": bool(categories),
        "total_recalled": len(all_results),
        "ranked_results": ranked,
    }

    if explain:
        result["explanation"] = _explain_search(query, ranked, all_paths, cats)

    return result


def _explain_search(query: str, ranked: list, paths_used: list, categories: list = None) -> dict:
    """检索可解释性。"""
    if not ranked:
        return {"message": "未找到匹配经验", "advice": "进入探索模式", "categories_inferred": categories}

    top = ranked[0]
    match_score = top.get("match_score", 0)

    if not top.get("actionable", False):
        mode, advice = "source_review", "仅为源线索或未经验证的记录；读取原文，不能直接套用"
    elif match_score >= 0.7:
        mode, advice = "cautious_apply", "高文本匹配度不是成功置信度；核对触发条件后验证方案"
    elif match_score >= 0.4:
        mode, advice = "cautious_apply", "中等匹配度，建议谨慎应用并验证"
    else:
        mode, advice = "exploration", "低匹配度，建议进入探索模式"

    best_paths = sorted(top.get("paths", {}).items(), key=lambda x: x[1], reverse=True)
    path_desc = [f"{p}={s:.2f}" for p, s in best_paths[:3]]

    return {
        "decision_mode": mode,
        "advice": advice,
        "categories_inferred": categories,
        "category_filter_active": bool(categories),
        "top_match": {
            "exp_id": top.get("exp_id"),
            "match_score": round(match_score, 4),
        },
        "best_recall_paths": path_desc,
        "paths_used": paths_used,
        "total_candidates": len(ranked),
    }


# ═══════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="多路融合检索引擎")
    parser.add_argument("query", help="查询文本/问题描述")
    parser.add_argument("--error-text", default=None, help="错误原文")
    parser.add_argument("--context", default=None, help="JSON格式的上下文")
    parser.add_argument("--paths", default=None, help="指定召回路径，逗号分隔")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--output", default=None, help="结果 JSON 的独立输出路径；省略时兼容旧版固定路径")
    parser.add_argument("--no-explain", action="store_true", help="不生成解释")
    parser.add_argument("--no-category-filter", action="store_true", help="禁用分类预筛，全量检索")
    parser.add_argument("--categories", default=None, help="手动指定分类，逗号分隔，如 '01-Edge浏览器,07-Python环境'")
    args = parser.parse_args()

    context = json.loads(args.context) if args.context else None
    paths = args.paths.split(",") if args.paths else None
    manual_cats = args.categories.split(",") if args.categories else None
    auto_infer = not args.no_category_filter

    result = search(
        query=args.query,
        error_text=args.error_text,
        current_context=context,
        top_k=args.top_k,
        recall_paths=paths,
        categories=manual_cats,
        auto_infer_categories=auto_infer,
        explain=not args.no_explain
    )
    # 输出到文件避免 stdout 冲突
    out_path = Path(args.output) if args.output else SKILL_DIR / "unified_search_result.json"
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    # 简单摘要到 stderr（安全）
    import os
    cats_str = ",".join(result.get("categories_inferred", []) or ["ALL"])
    os.write(2, f"结果已写入: {out_path}\n".encode('utf-8'))
    os.write(2, f"分类预筛: {cats_str} | 召回 {result['total_recalled']} 条, 排序后 {len(result['ranked_results'])} 条\n".encode('utf-8'))
