#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI认识论 经验桥接脚本 (experience_bridge.py)

功能:
  --sync     : 将本地最新记录广播到共享目录
  --search   : 搜索本地+共享经验，按 source 加权排序
  --diff     : 对比本地与共享目录的差异
  --validate : 检查两边数据一致性
  --merge-graph : 合并两边的 experience_graph.json

架构:
  写入: log_entry.py → 本地 memory/ + 广播 AI_Shared_Experience/
  检索: 本地(权重1.0) → 共享目录(权重0.6) → RAGFlow(兜底)
  共享记录: 每条带 source: qclaw|hermes
"""
import sys
import io
import os
import json
import re
import hashlib
import shutil
import argparse
from datetime import datetime
from pathlib import Path

# 强制 UTF-8 输出
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# ============================================================
# 路径配置
# ============================================================
HOME = Path.home()

# 自动检测来源 agent
def detect_source():
    """检测当前是 QClaw 还是 Hermes 环境"""
    cwd = str(Path.cwd()).lower()
    env = os.environ.get('WORKSPACE_ROOT', '').lower()
    if 'hermes' in cwd or 'hermes' in env:
        return 'hermes'
    return 'qclaw'

SOURCE = detect_source()

# 本地 AI认识论 路径
# 优先使用 WORKSPACE_ROOT 环境变量（由 epistemology 插件注入）
WORKSPACE_ROOT = os.environ.get('WORKSPACE_ROOT', '')
if WORKSPACE_ROOT:
    LOCAL_WORKSPACE = Path(WORKSPACE_ROOT)
    if SOURCE == 'qclaw':
        LOCAL_SKILL = HOME / '.qclaw' / 'skills' / 'AI认识论'
    else:
        LOCAL_SKILL = HOME / '.hermes' / 'skills' / 'AI认识论'
else:
    if SOURCE == 'qclaw':
        LOCAL_SKILL = HOME / '.qclaw' / 'skills' / 'AI认识论'
        LOCAL_WORKSPACE = HOME / '.qclaw' / 'workspace-agent-a9acc0e0'
    else:
        LOCAL_SKILL = HOME / '.hermes' / 'skills' / 'AI认识论'
        LOCAL_WORKSPACE = HOME / '.hermes' / 'shared' / 'AI认识论'

# 数据分散在两处：
#   workspace/memory/ — log_entry.py 写入的 感性.md/理性.md 分类文件
#   skill/memory/ — experience_graph.json（图结构数据）
LOCAL_MEMORY = LOCAL_WORKSPACE / 'memory'  # 感性/理性.md 分类文件
LOCAL_GRAPH_PATH = LOCAL_SKILL / 'memory' / 'experience_graph.json'  # 图结构

# 对端路径
if SOURCE == 'qclaw':
    PEER_SKILL = HOME / '.hermes' / 'skills' / 'AI认识论'
else:
    PEER_SKILL = HOME / '.qclaw' / 'skills' / 'AI认识论'
PEER_MEMORY = PEER_SKILL / 'memory'

# 共享目录
SHARED_DIR = HOME / 'AI_Shared_Experience'
SHARED_MEMORY = SHARED_DIR / 'memory'
SHARED_GRAPH = SHARED_MEMORY / 'experience_graph.json'
BROADCAST_LOG = SHARED_DIR / 'BROADCAST_LOG.json'

# 权重
SOURCE_WEIGHTS = {
    'local': 1.0,
    'shared': 0.6,
    'peer': 0.3,  # 直接从对端目录读取（应急）
}

# ============================================================
# 工具函数
# ============================================================
def ensure_dirs():
    """确保共享目录结构存在"""
    SHARED_MEMORY.mkdir(parents=True, exist_ok=True)
    BROADCAST_LOG.parent.mkdir(parents=True, exist_ok=True)

def load_json(path, default=None):
    """安全加载 JSON 文件"""
    if not path.exists():
        return default if default is not None else {}
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return default if default is not None else {}

def save_json(path, data, indent=2):
    """安全保存 JSON 文件"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=indent, ensure_ascii=False), encoding='utf-8')

def load_broadcast_log():
    """加载广播日志"""
    return load_json(BROADCAST_LOG, default={'entries': []})

def append_broadcast_log(entry):
    """追加广播日志"""
    log = load_broadcast_log()
    entry['timestamp'] = datetime.now().isoformat()
    entry['source'] = SOURCE
    log['entries'].append(entry)
    # 只保留最近 500 条
    if len(log['entries']) > 500:
        log['entries'] = log['entries'][-500:]
    save_json(BROADCAST_LOG, log)

def parse_sensual_md(filepath):
    """解析 感性.md 文件，提取所有错误记录"""
    if not filepath.exists():
        return []
    content = filepath.read_text(encoding='utf-8', errors='ignore')
    entries = []
    # 匹配格式: ## 错误记录 [E05121428] [sig: 50c7e58e] 或 ## [E05121428] [sig: 50c7e58e]
    pattern = r'## (?:错误记录 )?\[([^\]]+)\]\s*(?:\[sig:\s*([^\]]+)\])?\s*\n((?:(?!## ).+\n)*)'
    for match in re.finditer(pattern, content):
        error_id = match.group(1)
        sig = match.group(2) or ''
        body = match.group(3)
        
        entry = {'error_id': error_id, 'signature': sig.strip()}
        for line in body.strip().split('\n'):
            line = line.strip().lstrip('- **').rstrip('**')
            if '**: ' in line:
                key, val = line.split('**: ', 1)
                entry[key.strip()] = val.strip()
        entries.append(entry)
    return entries

# ============================================================
# --sync: 广播最新记录到共享目录
# ============================================================
def cmd_sync(args):
    """将本地最新经验记录广播到共享目录"""
    ensure_dirs()
    
    synced = 0
    skipped = 0
    
    # 1. 同步 experience_graph.json
    local_graph_path = LOCAL_GRAPH_PATH
    if local_graph_path.exists():
        local_graph = load_json(local_graph_path)
        shared_graph = load_json(SHARED_GRAPH, default={'nodes': {}, 'edges': []})
        
        for node_id, node_data in local_graph.get('nodes', {}).items():
            if node_id not in shared_graph.get('nodes', {}):
                # 标记来源
                node_copy = dict(node_data)
                node_copy['source'] = SOURCE
                shared_graph.setdefault('nodes', {})[node_id] = node_copy
                synced += 1
            else:
                skipped += 1
        
        # 合并边
        existing_edges = set()
        for edge in shared_graph.get('edges', []):
            existing_edges.add((edge.get('source', ''), edge.get('target', ''), edge.get('relation', '')))
        
        for edge in local_graph.get('edges', []):
            edge_key = (edge.get('source', ''), edge.get('target', ''), edge.get('relation', ''))
            if edge_key not in existing_edges:
                shared_graph.setdefault('edges', []).append(edge)
                synced += 1
        
        save_json(SHARED_GRAPH, shared_graph)
        print(f"[sync] experience_graph: synced {synced}, skipped {skipped}")
    
    # 2. 同步 感性.md 和 理性.md
    synced_files = 0
    for category_dir in LOCAL_MEMORY.iterdir():
        if not category_dir.is_dir():
            continue
        if category_dir.name in ('vectors', 'sensory'):
            continue
        
        shared_cat_dir = SHARED_MEMORY / category_dir.name
        shared_cat_dir.mkdir(parents=True, exist_ok=True)
        
        for md_file in ['感性.md', '理性.md']:
            local_file = category_dir / md_file
            shared_file = shared_cat_dir / md_file
            
            if not local_file.exists():
                continue
            
            # 如果共享文件不存在，直接复制
            if not shared_file.exists():
                content = local_file.read_text(encoding='utf-8', errors='ignore')
                # 在文件头添加 source 标记
                if 'source:' not in content[:200]:
                    content = f"<!-- source: {SOURCE} -->\n{content}"
                shared_file.write_text(content, encoding='utf-8')
                synced_files += 1
            else:
                # 合并：找出本地有但共享没有的条目
                local_entries = parse_sensual_md(local_file) if md_file == '感性.md' else []
                shared_content = shared_file.read_text(encoding='utf-8', errors='ignore')
                
                new_entries = []
                for entry in local_entries:
                    sig = entry.get('signature', '')
                    if sig and sig not in shared_content:
                        new_entries.append(entry)
                
                if new_entries:
                    # 追加新条目到共享文件
                    append_text = ""
                    for entry in new_entries:
                        append_text += f"\n## 错误记录 [{entry.get('error_id', '')}] [sig: {entry.get('signature', '')}] <!-- source: {SOURCE} -->\n"
                        for key, val in entry.items():
                            if key not in ('error_id', 'signature'):
                                append_text += f"- **{key}**: {val}\n"
                    
                    shared_file.write_text(shared_content + append_text, encoding='utf-8')
                    synced_files += len(new_entries)
    
    print(f"[sync] md files: synced {synced_files} entries")
    
    # 3. 记录广播日志
    append_broadcast_log({
        'action': 'sync',
        'graph_synced': synced,
        'files_synced': synced_files,
    })
    
    print(f"[sync] Broadcast log updated")

# ============================================================
# --search: 搜索本地+共享经验
# ============================================================
def cmd_search(args):
    """搜索本地+共享经验，按 source 加权排序"""
    query = args.query.lower()
    results = []
    
    # 1. 搜索本地
    _search_dir(LOCAL_MEMORY, 'local', query, results)
    
    # 2. 搜索共享目录
    if SHARED_MEMORY.exists():
        _search_dir(SHARED_MEMORY, 'shared', query, results)
    
    # 3. 按权重排序
    results.sort(key=lambda x: x['weight'] * x['relevance'], reverse=True)
    
    if not results:
        print(f"[search] No results for '{args.query}'")
        return
    
    print(f"[search] Found {len(results)} results for '{args.query}':\n")
    for i, r in enumerate(results[:20], 1):
        source_tag = r['source']
        weight = r['weight']
        print(f"  {i}. [{source_tag}] (w={weight:.1f}) {r['title']}")
        print(f"     file: {r['file']}")
        if r.get('snippet'):
            print(f"     {r['snippet'][:100]}")
        print()

def _search_dir(base_dir, source_type, query, results):
    """在目录中搜索匹配条目"""
    if not base_dir.exists():
        return
    
    weight = SOURCE_WEIGHTS[source_type]
    
    for category_dir in base_dir.iterdir():
        if not category_dir.is_dir():
            continue
        
        for md_file in ['感性.md', '理性.md']:
            filepath = category_dir / md_file
            if not filepath.exists():
                continue
            
            content = filepath.read_text(encoding='utf-8', errors='ignore')
            lines = content.split('\n')
            
            # 检测此文件的 source 标记
            file_source = source_type
            for line in lines[:5]:
                m = re.match(r'<!-- source: (\w+) -->', line)
                if m:
                    file_source = m.group(1)
                    break
            
            # 如果是共享目录中对方的记录，降权
            effective_weight = weight
            if source_type == 'shared' and file_source != SOURCE:
                effective_weight = 0.6  # 对方经验，可见但降权
            elif source_type == 'shared' and file_source == SOURCE:
                effective_weight = 0.8  # 自己的广播，较可信
            
            # 搜索条目
            current_entry = []
            current_title = ''
            for line in lines:
                if line.startswith('## '):
                    # 先处理前一个条目
                    if current_entry and query in '\n'.join(current_entry).lower():
                        relevance = _calc_relevance(query, current_entry)
                        results.append({
                            'source': f"{source_type}:{file_source}",
                            'weight': effective_weight,
                            'relevance': relevance,
                            'title': current_title,
                            'file': str(filepath),
                            'snippet': current_entry[0][:100] if current_entry else '',
                        })
                    current_entry = []
                    current_title = line.strip('# ')
                else:
                    current_entry.append(line)
            
            # 处理最后一个条目
            if current_entry and query in '\n'.join(current_entry).lower():
                relevance = _calc_relevance(query, current_entry)
                results.append({
                    'source': f"{source_type}:{file_source}",
                    'weight': effective_weight,
                    'relevance': relevance,
                    'title': current_title,
                    'file': str(filepath),
                    'snippet': current_entry[0][:100] if current_entry else '',
                })

def _calc_relevance(query, lines):
    """计算搜索相关性"""
    text = '\n'.join(lines).lower()
    count = text.count(query)
    # 简单的词频评分
    return min(count / 5.0, 1.0) + 0.1

# ============================================================
# --diff: 对比本地与共享目录的差异
# ============================================================
def cmd_diff(args):
    """对比本地与共享目录的差异"""
    if not SHARED_MEMORY.exists():
        print("[diff] Shared directory does not exist yet. Run --sync first.")
        return
    
    local_graph = load_json(LOCAL_GRAPH_PATH)
    shared_graph = load_json(SHARED_GRAPH, default={'nodes': {}, 'edges': []})
    
    local_nodes = set(local_graph.get('nodes', {}).keys())
    shared_nodes = set(shared_graph.get('nodes', {}).keys())
    
    only_local = local_nodes - shared_nodes
    only_shared = shared_nodes - local_nodes
    common = local_nodes & shared_nodes
    
    print(f"[diff] Experience graph comparison:")
    print(f"  Local only:  {len(only_local)} nodes")
    print(f"  Shared only: {len(only_shared)} nodes")
    print(f"  Common:      {len(common)} nodes")
    
    if only_local:
        print(f"\n  Local-only nodes:")
        for n in sorted(only_local)[:10]:
            node = local_graph['nodes'][n]
            print(f"    - {n}: {node.get('title', '(no title)')} [{node.get('type', '?')}]")
        if len(only_local) > 10:
            print(f"    ... and {len(only_local) - 10} more")
    
    if only_shared:
        print(f"\n  Shared-only nodes (from peer):")
        for n in sorted(only_shared)[:10]:
            node = shared_graph['nodes'][n]
            print(f"    - {n}: {node.get('title', '(no title)')} [{node.get('type', '?')}] source={node.get('source', '?')}")
        if len(only_shared) > 10:
            print(f"    ... and {len(only_shared) - 10} more")
    
    # 检查共享目录中的文件差异
    print(f"\n[diff] Memory directory comparison:")
    local_cats = set()
    shared_cats = set()
    
    if LOCAL_MEMORY.exists():
        local_cats = {d.name for d in LOCAL_MEMORY.iterdir() if d.is_dir() and d.name not in ('vectors', 'sensory')}
    if SHARED_MEMORY.exists():
        shared_cats = {d.name for d in SHARED_MEMORY.iterdir() if d.is_dir()}
    
    only_local_cats = local_cats - shared_cats
    only_shared_cats = shared_cats - local_cats
    
    if only_local_cats:
        print(f"  Local-only categories: {', '.join(sorted(only_local_cats))}")
    if only_shared_cats:
        print(f"  Shared-only categories: {', '.join(sorted(only_shared_cats))}")
    if not only_local_cats and not only_shared_cats:
        print(f"  Categories are in sync")

# ============================================================
# --validate: 检查两边数据一致性
# ============================================================
def cmd_validate(args):
    """检查本地和共享数据的一致性"""
    errors = []
    warnings = []
    
    # 1. 检查共享目录存在
    if not SHARED_DIR.exists():
        errors.append("Shared directory does not exist")
    elif not SHARED_MEMORY.exists():
        errors.append("Shared memory directory does not exist")
    
    # 2. 检查 experience_graph.json
    local_graph_path = LOCAL_GRAPH_PATH
    if local_graph_path.exists() and SHARED_GRAPH.exists():
        local_graph = load_json(local_graph_path)
        shared_graph = load_json(SHARED_GRAPH)
        
        # 检查所有本地节点是否已广播
        local_nodes = set(local_graph.get('nodes', {}).keys())
        shared_nodes = set(shared_graph.get('nodes', {}).keys())
        missing = local_nodes - shared_nodes
        if missing:
            warnings.append(f"{len(missing)} local nodes not yet in shared graph: {', '.join(sorted(missing)[:5])}")
        
        # 检查共享节点的 source 标记
        no_source = []
        for nid, ndata in shared_graph.get('nodes', {}).items():
            if 'source' not in ndata:
                no_source.append(nid)
        if no_source:
            warnings.append(f"{len(no_source)} shared nodes missing 'source' tag")
    
    # 3. 检查广播日志
    if BROADCAST_LOG.exists():
        log = load_broadcast_log()
        entries = log.get('entries', [])
        if entries:
            last = entries[-1]
            last_time = last.get('timestamp', 'unknown')
            print(f"  Last broadcast: {last_time} by {last.get('source', '?')}")
        else:
            warnings.append("Broadcast log is empty")
    else:
        warnings.append("No broadcast log found")
    
    # 4. 检查对端目录可访问性
    if PEER_MEMORY.exists():
        peer_graph = load_json(PEER_MEMORY / 'experience_graph.json')
        peer_nodes = len(peer_graph.get('nodes', {}))
        print(f"  Peer ({'hermes' if SOURCE == 'qclaw' else 'qclaw'}) graph: {peer_nodes} nodes (accessible)")
    else:
        warnings.append(f"Peer memory not accessible at {PEER_MEMORY}")
    
    # 输出
    print(f"\n[validate] Results:")
    print(f"  Source: {SOURCE}")
    print(f"  Local skill: {LOCAL_SKILL}")
    print(f"  Shared dir: {SHARED_DIR}")
    print(f"  Errors: {len(errors)}")
    for e in errors:
        print(f"    ❌ {e}")
    print(f"  Warnings: {len(warnings)}")
    for w in warnings:
        print(f"    ⚠️ {w}")
    
    if not errors and not warnings:
        print("  ✅ All checks passed!")

# ============================================================
# --merge-graph: 合并两边的 experience_graph.json
# ============================================================
def _resolve_real_path(p):
    """解析 junction/symlink 到真实路径，避免误读同一文件"""
    try:
        return Path(os.path.realpath(str(p)))
    except Exception:
        return p


def cmd_pull(args):
    """从 AI_Shared_Experience 拉取新节点到本地 graph"""
    ensure_dirs()
    
    if not SHARED_GRAPH.exists():
        print("[pull] Shared graph not found, nothing to pull")
        return
    
    shared_graph = load_json(SHARED_GRAPH)
    local_graph = load_json(LOCAL_GRAPH_PATH, default={'nodes': {}, 'edges': []})
    
    shared_nodes = set(shared_graph.get('nodes', {}).keys())
    local_nodes = set(local_graph.get('nodes', {}).keys())
    missing = shared_nodes - local_nodes
    
    if not missing:
        print(f"[pull] Local graph is up-to-date ({len(local_nodes)} nodes)")
        return
    
    pulled = 0
    for nid in missing:
        ndata = shared_graph['nodes'][nid]
        local_graph.setdefault('nodes', {})[nid] = ndata
        src = ndata.get('source', '?')
        cat = ndata.get('category', '?')
        print(f"  Pulled: {nid} (source={src}, category={cat})")
        pulled += 1
    
    # Also pull missing edges
    local_edge_set = set()
    for e in local_graph.get('edges', []):
        local_edge_set.add((e.get('source', ''), e.get('target', ''), e.get('relation', '')))
    for e in shared_graph.get('edges', []):
        key = (e.get('source', ''), e.get('target', ''), e.get('relation', ''))
        if key not in local_edge_set:
            local_graph['edges'].append(e)
    
    save_json(LOCAL_GRAPH_PATH, local_graph)
    
    # Also sync shared .md files to local memory if missing
    md_synced = 0
    for cat_dir in SHARED_MEMORY.iterdir():
        if not cat_dir.is_dir() or cat_dir.name in ('vectors', 'sensory'):
            continue
        for md_file in cat_dir.glob('*.md'):
            local_cat = LOCAL_MEMORY / cat_dir.name
            local_file = local_cat / md_file.name
            if not local_file.exists():
                local_cat.mkdir(parents=True, exist_ok=True)
                content = md_file.read_text(encoding='utf-8', errors='ignore')
                local_file.write_text(content, encoding='utf-8')
                md_synced += 1
                print(f"  Synced: {cat_dir.name}/{md_file.name}")
    
    append_broadcast_log({
        'timestamp': datetime.now().isoformat(),
        'source': SOURCE,
        'action': 'pull',
        'node_count': pulled,
        'files_synced': md_synced,
    })
    
    print(f"[pull] Done: pulled {pulled} nodes, synced {md_synced} .md files")
    print(f"  Local graph now: {len(local_graph['nodes'])} nodes, {len(local_graph['edges'])} edges")


def cmd_merge_graph(args):
    """合并本地、对端和共享的 experience_graph.json 到共享目录"""
    ensure_dirs()
    
    # 先从现有 shared graph 开始（保留其他 Agent 已写入的数据）
    merged = load_json(SHARED_GRAPH, default={'nodes': {}, 'edges': []})
    merged_nodes = dict(merged.get('nodes', {}))
    merged_edges = list(merged.get('edges', []))
    edge_set = set()
    for e in merged_edges:
        edge_set.add((e.get('source', ''), e.get('target', ''), e.get('relation', '')))
    
    # 1. 从本地合并
    local_graph = load_json(LOCAL_GRAPH_PATH)
    local_count = 0
    for nid, ndata in local_graph.get('nodes', {}).items():
        if nid not in merged_nodes:
            ndata_copy = dict(ndata)
            ndata_copy['source'] = SOURCE
            merged_nodes[nid] = ndata_copy
            local_count += 1
    
    for edge in local_graph.get('edges', []):
        edge_key = (edge.get('source', ''), edge.get('target', ''), edge.get('relation', ''))
        if edge_key not in edge_set:
            edge_set.add(edge_key)
            merged_edges.append(edge)
    
    # 2. 从对端合并（跳过 junction 指向同一文件的情况）
    peer_source = 'hermes' if SOURCE == 'qclaw' else 'qclaw'
    peer_graph_path = PEER_MEMORY / 'experience_graph.json'
    real_local = _resolve_real_path(LOCAL_GRAPH_PATH)
    real_peer = _resolve_real_path(peer_graph_path)
    peer_count = 0
    
    if real_peer != real_local and peer_graph_path.exists():
        peer_graph = load_json(peer_graph_path)
        for nid, ndata in peer_graph.get('nodes', {}).items():
            if nid not in merged_nodes:
                ndata_copy = dict(ndata)
                ndata_copy['source'] = peer_source
                merged_nodes[nid] = ndata_copy
                peer_count += 1
        
        for edge in peer_graph.get('edges', []):
            edge_key = (edge.get('source', ''), edge.get('target', ''), edge.get('relation', ''))
            if edge_key not in edge_set:
                edge_set.add(edge_key)
                merged_edges.append(edge)
    elif real_peer == real_local:
        print(f"  [skip] Peer path resolves to same file as local (junction), skipping")
    
    # 3. 保存
    merged['nodes'] = merged_nodes
    merged['edges'] = merged_edges
    save_json(SHARED_GRAPH, merged)
    
    total_nodes = len(merged_nodes)
    total_edges = len(merged_edges)
    print(f"[merge-graph] Merged experience graph:")
    print(f"  Local ({SOURCE}): {local_count} new nodes")
    print(f"  Peer ({peer_source}): {peer_count} new nodes")
    print(f"  Merged total: {total_nodes} nodes, {total_edges} edges")
    print(f"  Saved to: {SHARED_GRAPH}")

# ============================================================
# Main
# ============================================================
def main():
    parser = argparse.ArgumentParser(description='AI认识论 经验桥接工具')
    sub = parser.add_subparsers(dest='command')
    
    sync_p = sub.add_parser('sync', help='Broadcast local records to shared directory')
    sync_p.add_argument('--force', action='store_true', help='Force overwrite even if shared exists')
    
    search_p = sub.add_parser('search', help='Search local + shared experiences')
    search_p.add_argument('query', help='Search query')
    
    diff_p = sub.add_parser('diff', help='Compare local vs shared')
    
    validate_p = sub.add_parser('validate', help='Validate data consistency')
    
    pull_p = sub.add_parser('pull', help='Pull new nodes from shared to local graph')
    
    merge_p = sub.add_parser('merge-graph', help='Merge all experience graphs into shared (preserves existing)')
    
    args = parser.parse_args()
    
    if args.command == 'sync':
        cmd_sync(args)
    elif args.command == 'search':
        cmd_search(args)
    elif args.command == 'diff':
        cmd_diff(args)
    elif args.command == 'validate':
        cmd_validate(args)
    elif args.command == 'pull':
        cmd_pull(args)
    elif args.command == 'merge-graph':
        cmd_merge_graph(args)
    else:
        parser.print_help()

if __name__ == '__main__':
    main()
