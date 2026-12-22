#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
graph_store.py — 经验图谱引擎 (P0 混合存储 · 方向6)
基于 NetworkX 构建跨分类经验关联图。
节点 = 经验（感性/理性），边 = 关系（根因/相关/提炼/矛盾等）

实践论映射:
  关系类型 ← 对应认识过程
  caused_by     ← 感性观察的因果链
  refined_from  ← 感性→理性的提炼
  similar_to    ← 矛盾普遍性的发现
  contradicted  ← 矛盾特殊性的揭示
  evolves_into  ← 认识的螺旋上升
"""

import json
import os
from contextlib import contextmanager
from store_io import atomic_write, file_lock
from pathlib import Path
from datetime import datetime

SKILL_DIR = Path(os.environ.get('WORKSPACE_ROOT') or Path(__file__).resolve().parent.parent).expanduser().resolve()
GRAPH_FILE = SKILL_DIR / "memory" / "experience_graph.json"

# 关系类型
RELATION_TYPES = {
    "caused_by":     "因果关系（A 导致了 B）",
    "refined_from":  "提炼关系（感性→理性）",
    "similar_to":    "相似关系（不同领域的同一模式）",
    "contradicted":  "矛盾关系（条件不同，方案相反）",
    "evolves_into":  "演化关系（认识的螺旋上升）",
    "references":    "引用关系（经验引用另一经验）",
    "same_root":     "同根关系（不同表现，同一根因）",
}


class ExperienceGraph:
    """经验图谱 —— 跨分类语义关联网络。"""

    def __init__(self):
        self.graph = self._load()

    def _load(self) -> dict:
        if GRAPH_FILE.exists():
            graph = json.loads(GRAPH_FILE.read_text(encoding='utf-8'))
            if (not isinstance(graph, dict) or not isinstance(graph.get('nodes'), dict)
                    or not isinstance(graph.get('edges'), list) or not isinstance(graph.get('meta'), dict)):
                raise ValueError('Invalid experience graph schema; refusing to overwrite it')
            for key, node in graph['nodes'].items():
                if not isinstance(node, dict):
                    raise ValueError('Invalid graph node')
                node.setdefault('exp_id', key)
                node.setdefault('category', '')
                node.setdefault('type', '')
                node['file_path'] = self._source_path(node['category'], node['type'], node.get('file_path'))
            for edge in graph['edges']:
                if not isinstance(edge, dict) or not all(k in edge for k in ('source', 'target', 'relation', 'weight')):
                    raise ValueError('Invalid graph edge')
            return graph
        return {'nodes': {}, 'edges': [], 'meta': {'created': datetime.now().isoformat(), 'version': '1.0'}}

    @staticmethod
    def _source_path(category, exp_type, file_path=None):
        if file_path:
            path = Path(file_path).expanduser()
            return str((path if path.is_absolute() else SKILL_DIR / path).resolve())
        parent = SKILL_DIR / 'memory' / category
        if not parent.exists() and category and (SKILL_DIR / 'memory').is_dir():
            matches = [p for p in (SKILL_DIR / 'memory').iterdir()
                       if p.is_dir() and p.name.startswith(category + '-')]
            if len(matches) == 1:
                parent = matches[0]
        return str((parent / f'{exp_type or "感性"}.md').resolve())

    def _save(self):
        # Only called from _edit: serialize before atomically replacing the file.
        self.graph['meta']['updated'] = datetime.now().isoformat()
        data = json.dumps(self.graph, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
        atomic_write(GRAPH_FILE, data)

    @contextmanager
    def _edit(self):
        # Reload under the lock even for objects constructed before other writers.
        with file_lock(GRAPH_FILE):
            self.graph = self._load()
            yield
            self._save()

    def _resolve_id(self, selector):
        if isinstance(selector, dict):
            exp_id = selector.get('exp_id', selector.get('node_id'))
            category, source = selector.get('category'), selector.get('file_path')
        else:
            exp_id, category, source = selector, None, None
            # A composite node key returned by add_node is an explicit identity.
            if exp_id in self.graph['nodes'] and self.graph['nodes'][exp_id].get('exp_id', exp_id) != exp_id:
                return exp_id
        matches = [key for key, node in self.graph['nodes'].items()
                   if node.get('exp_id', key) == exp_id
                   and (category is None or node.get('category') == category)
                   and (not source or self._source_path(node.get('category', ''), node.get('type', ''), source)
                        == node.get('file_path'))]
        if len(matches) > 1:
            raise ValueError(f'Ambiguous graph experience id: {exp_id}; include category/file_path')
        return matches[0] if matches else None

    def _node_result(self, key):
        node = self.graph['nodes'].get(key, {})
        return {'node_id': key, 'node': node, 'exp_id': node.get('exp_id', key),
                'category': node.get('category', ''), 'type': node.get('type', ''),
                'file_path': node.get('file_path', '')}

    # ── 节点操作 ──

    def add_node(self, exp_id: str, category: str, exp_type: str, signature: str = '',
                 title: str = '', confidence: float = 0.0, conditions: dict = None,
                 file_path: str = None):
        """Add/update a source-scoped node; legacy positional arguments still work."""
        source = self._source_path(category, exp_type, file_path)
        with self._edit():
            key = self._resolve_id({'exp_id': exp_id, 'category': category, 'file_path': source})
            if key is None:
                key = exp_id if exp_id not in self.graph['nodes'] else json.dumps([category, source, exp_id], ensure_ascii=False)
                while key in self.graph['nodes']:
                    key = '@' + key
            self.graph['nodes'][key] = {
                'exp_id': exp_id, 'category': category, 'type': exp_type,
                'signature': signature, 'title': title, 'confidence': confidence,
                'conditions': conditions or {}, 'file_path': source,
                'added': datetime.now().isoformat()}
        return key

    def get_node(self, exp_id: str) -> dict:
        self.graph = self._load()
        key = self._resolve_id(exp_id)
        return self.graph['nodes'].get(key)

    def remove_node(self, exp_id: str):
        with self._edit():
            key = self._resolve_id(exp_id)
            if key is not None:
                del self.graph['nodes'][key]
                self.graph['edges'] = [e for e in self.graph['edges']
                                       if e['source'] != key and e['target'] != key]

    # ── 边操作 ──

    def add_edge(self, source: str, target: str, relation: str,
                 weight: float = 0.5, description: str = ''):
        if relation not in RELATION_TYPES:
            raise ValueError(f'Unknown relation type: {relation}. Choices: {list(RELATION_TYPES)}')
        with self._edit():
            source = self._resolve_id(source) or source
            target = self._resolve_id(target) or target
            if not isinstance(source, str) or not isinstance(target, str):
                raise ValueError('Unknown scoped graph endpoint')
            for edge in self.graph['edges']:
                if edge['source'] == source and edge['target'] == target and edge['relation'] == relation:
                    edge['weight'] = weight
                    edge['description'] = description or edge.get('description', '')
                    break
            else:
                self.graph['edges'].append({'source': source, 'target': target, 'relation': relation,
                    'weight': weight, 'description': description, 'added': datetime.now().isoformat()})

    def remove_edge(self, source: str, target: str, relation: str = None):
        with self._edit():
            source = self._resolve_id(source) or source
            target = self._resolve_id(target) or target
            self.graph['edges'] = [e for e in self.graph['edges']
                if not (e['source'] == source and e['target'] == target
                        and (relation is None or e['relation'] == relation))]

    # ── 图谱查询 ──

    def get_neighbors(self, exp_id: str, max_depth: int = 2) -> list:
        """获取节点的邻居（支持多跳遍历）。"""
        self.graph = self._load()
        exp_id = self._resolve_id(exp_id) or (exp_id if isinstance(exp_id, str) else None)
        if exp_id is None:
            return []
        visited = {exp_id}
        results = []

        # 广度优先遍历
        frontier = [(exp_id, 0)]
        while frontier:
            node, depth = frontier.pop(0)
            if depth >= max_depth:
                continue
            for e in self.graph["edges"]:
                neighbor = None
                if e["source"] == node and e["target"] not in visited:
                    neighbor = e["target"]
                elif e["target"] == node and e["source"] not in visited:
                    neighbor = e["source"]
                if neighbor:
                    visited.add(neighbor)
                    frontier.append((neighbor, depth + 1))
                    results.append({
                        **self._node_result(neighbor),
                        "relation": e["relation"],
                        "rel_description": e.get("description", ""),
                        "weight": e["weight"],
                        "depth": depth + 1
                    })

        return results

    def get_all_related(self, exp_ids: list, max_depth: int = 2) -> list:
        """批量查询关联经验。"""
        all_neighbors = []
        for eid in exp_ids:
            all_neighbors.extend(self.get_neighbors(eid, max_depth))
        # 去重（按 node_id）
        seen = set()
        unique = []
        for n in all_neighbors:
            if n["node_id"] not in seen:
                seen.add(n["node_id"])
                unique.append(n)
        return unique

    def find_similar(self, exp_id: str, relation: str = "similar_to") -> list:
        """查找与指定节点相似的经验。"""
        self.graph = self._load()
        exp_id = self._resolve_id(exp_id) or exp_id
        results = []
        for e in self.graph["edges"]:
            if e["relation"] == relation:
                if e["source"] == exp_id:
                    results.append({**self._node_result(e["target"]), "weight": e["weight"]})
                elif e["target"] == exp_id:
                    results.append({**self._node_result(e["source"]), "weight": e["weight"]})
        return sorted(results, key=lambda x: x["weight"], reverse=True)

    def find_root_cause(self, exp_id: str) -> list:
        """追溯根因：沿 caused_by 边向上走到底。"""
        self.graph = self._load()
        exp_id = self._resolve_id(exp_id) or exp_id
        root_causes = []
        current = exp_id
        visited = {current}
        while True:
            found = None
            for e in self.graph["edges"]:
                if e["target"] == current and e["relation"] == "caused_by":
                    found = {**self._node_result(e["source"]), "weight": e["weight"], "description": e.get("description", "")}
                    break
            if found and found['node_id'] not in visited:
                root_causes.append(found)
                current = found["node_id"]
                visited.add(current)
            else:
                break
        return root_causes

    def find_refinement_chain(self, exp_id: str) -> list:
        """追溯提炼链：沿 refined_from 边向上走，看感性→理性路径。"""
        self.graph = self._load()
        exp_id = self._resolve_id(exp_id) or exp_id
        chain = [self._node_result(exp_id)]
        current = exp_id
        visited = {current}
        while True:
            found = None
            for e in self.graph["edges"]:
                if e["target"] == current and e["relation"] == "refined_from":
                    found = e["source"]
                    break
            if found and found not in visited:
                chain.append(self._node_result(found))
                current = found
                visited.add(current)
            else:
                break
        return chain

    def suggest_links(self, exp_id: str, top_k: int = 5) -> list:
        """基于节点属性相似度，建议潜在关联。"""
        self.graph = self._load()
        exp_id = self._resolve_id(exp_id)
        node = self.graph['nodes'].get(exp_id)
        if not node:
            return []
        suggestions = []
        for nid, nd in self.graph["nodes"].items():
            if nid == exp_id:
                continue
            score = 0.0
            if nd.get("category") == node.get("category"):
                score += 0.3
            if nd.get("type") == node.get("type"):
                score += 0.1
            # 条件相似度
            shared_conditions = set(node.get("conditions", {}).keys()) & set(nd.get("conditions", {}).keys())
            if len(shared_conditions) > 0:
                score += 0.1 * len(shared_conditions) / max(len(node.get("conditions", {})), 1)
            suggestions.append({**self._node_result(nid), "score": score})
        suggestions.sort(key=lambda x: x["score"], reverse=True)
        return suggestions[:top_k]

    # ── 分析 ──

    def stats(self) -> dict:
        self.graph = self._load()
        nodes = self.graph["nodes"]
        edges = self.graph["edges"]
        by_cat, by_type, by_rel = {}, {}, {}
        for n in nodes.values():
            by_cat[n.get("category", "?")] = by_cat.get(n.get("category", "?"), 0) + 1
            by_type[n.get("type", "?")] = by_type.get(n.get("type", "?"), 0) + 1
        for e in edges:
            by_rel[e["relation"]] = by_rel.get(e["relation"], 0) + 1
        return {
            "nodes": len(nodes),
            "edges": len(edges),
            "by_category": by_cat,
            "by_type": by_type,
            "by_relation": by_rel,
            "cross_category_edges": sum(
                1 for e in edges
                if nodes.get(e["source"], {}).get("category") != nodes.get(e["target"], {}).get("category")
            )
        }

    def export_dot(self) -> str:
        """导出为 Graphviz DOT 格式（可视化）。"""
        self.graph = self._load()
        lines = ["digraph experience_graph {"]
        lines.append('  rankdir=LR; node [shape=box, style=rounded];')
        for nid, nd in self.graph["nodes"].items():
            color = "green" if nd["type"] == "理性" else "lightblue"
            label = f"{nid}\n[{nd['category']}/{nd['type']}]"
            lines.append(f'  {json.dumps(nid, ensure_ascii=False)} [label={json.dumps(label, ensure_ascii=False)}, fillcolor={color}, style=filled, shape=box];')
        for e in self.graph["edges"]:
            lines.append(f'  {json.dumps(e["source"], ensure_ascii=False)} -> {json.dumps(e["target"], ensure_ascii=False)} [label={json.dumps(e["relation"], ensure_ascii=False)}];')
        lines.append("}")
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="经验图谱引擎")
    subparsers = parser.add_subparsers(dest="command")

    # add-node
    an = subparsers.add_parser("add-node")
    an.add_argument("--id", required=True)
    an.add_argument("--category", required=True)
    an.add_argument("--type", required=True, choices=["感性", "理性"])
    an.add_argument("--signature", default="")
    an.add_argument("--title", default="")
    an.add_argument("--confidence", type=float, default=0.0)
    an.add_argument("--file-path", default=None)

    # add-edge
    ae = subparsers.add_parser("add-edge")
    ae.add_argument("--source", required=True)
    ae.add_argument("--target", required=True)
    ae.add_argument("--relation", required=True, choices=list(RELATION_TYPES.keys()))
    ae.add_argument("--weight", type=float, default=0.5)
    ae.add_argument("--desc", default="")

    # neighbors
    nb = subparsers.add_parser("neighbors")
    nb.add_argument("id")
    nb.add_argument("--depth", type=int, default=2)

    # stats
    subparsers.add_parser("stats")

    # export-dot
    subparsers.add_parser("export-dot")

    args = parser.parse_args()
    g = ExperienceGraph()

    if args.command == "add-node":
        g.add_node(args.id, args.category, args.type, args.signature, args.title, args.confidence, file_path=args.file_path)
        print(json.dumps({"status": "ok"}, ensure_ascii=False))
    elif args.command == "add-edge":
        g.add_edge(args.source, args.target, args.relation, args.weight, args.desc)
        print(json.dumps({"status": "ok"}, ensure_ascii=False))
    elif args.command == "neighbors":
        results = g.get_neighbors(args.id, args.depth)
        print(json.dumps({"node": args.id, "neighbors": results}, ensure_ascii=False, indent=2))
    elif args.command == "stats":
        print(json.dumps(g.stats(), ensure_ascii=False, indent=2))
    elif args.command == "export-dot":
        print(g.export_dot())
    else:
        parser.print_help()