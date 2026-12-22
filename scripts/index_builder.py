#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
index_builder.py -- P0 JSON 级别经验数据索引构建器 (P0 混合存储 · 方向6)
从 experiences/ 目录的 JSON 文件中批量构建向量索引和图谱索引。

输入: experiences/{category_1}/{category_2}/*.json
输出: memory/vectors/ (向量索引)
      memory/experience_graph.json (图谱索引)
"""

import json
import re
import sys
import hashlib
from pathlib import Path
from datetime import datetime

SCRIPTS_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPTS_DIR))

from vector_store import add_experience, stats as vec_stats
from graph_store import ExperienceGraph

SKILL_DIR = SCRIPTS_DIR.parent
EXPERIENCES_DIR = SKILL_DIR / "experiences"


# ═══════════════════════════════════════════════════════════════════════════
# 1. 构建纯 JSON 的经验索引
# ═══════════════════════════════════════════════════════════════════════════

def parse_sensory_record(filepath: Path) -> list:
    """
    解析感性记录 MD 文件。
    支持两种格式：
      - ## [SIGNATURE] Title  （标准格式）
      - ## 教训 #N：Title      （Hermes-Kanban 格式，签名在正文 - **签名**: `SIG` 中）
    """
    if not filepath.exists():
        return []

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    records = []
    # 按 ## 分割（记录块），不按 ### 分割（子标题）
    blocks = re.split(r'\n(?=## )', content)

    for block in blocks:
        block = block.strip()
        if not block:
            continue

        # 格式1: ## [SIGNATURE] Title
        title_match = re.search(r'^##\s+\[([^\]]+)\]\s*(.+)', block, re.MULTILINE)
        if title_match:
            sig = title_match.group(1).strip()
            title = title_match.group(2).strip()
        else:
            # 格式2: ## 教训 #N：Title  或  ## 任意标题
            heading_match = re.search(r'^##\s+(.+)', block, re.MULTILINE)
            if not heading_match:
                continue
            title = heading_match.group(1).strip()
            # 尝试从正文中提取签名: - **签名**: `SIG`
            sig_match = re.search(r'\*\*签名\*\*:\s*`([^`]+)`', block)
            if sig_match:
                sig = sig_match.group(1).strip()
            else:
                # 无签名则用标题哈希生成
                sig = hashlib.md5(title.encode()).hexdigest()[:12].upper()

        record_id = sig
        conditions = _extract_conditions(block)

        records.append({
            "id": record_id,
            "title": title,
            "content": block,
            "conditions": conditions,
            "file": str(filepath),
        })

    return records


def parse_rational_rules(filepath: Path) -> list:
    """解析理性规则 MD 文件。支持 ## [SIG] 和 ## 任意标题 两种格式。"""
    if not filepath.exists():
        return []

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    rules = []
    blocks = re.split(r'\n(?=## )', content)

    for block in blocks:
        block = block.strip()
        if not block:
            continue

        title_match = re.search(r'^##\s+\[([^\]]+)\]\s*(.+)', block, re.MULTILINE)
        if title_match:
            sig = title_match.group(1).strip()
            title = title_match.group(2).strip()
        else:
            heading_match = re.search(r'^##\s+(.+)', block, re.MULTILINE)
            if not heading_match:
                continue
            title = heading_match.group(1).strip()
            sig_match = re.search(r'\*\*签名\*\*:\s*`([^`]+)`', block)
            if sig_match:
                sig = sig_match.group(1).strip()
            else:
                sig = hashlib.md5(title.encode()).hexdigest()[:12].upper()

        rule_id = sig
        conditions = _extract_conditions(block)

        rules.append({
            "id": rule_id,
            "title": title,
            "content": block,
            "conditions": conditions,
            "file": str(filepath),
        })

    return rules


def _extract_conditions(block: str) -> dict:
    """从记录文本中提取条件标签。"""
    conditions = {}
    patterns = {
        "platform": r'platform[:\s]*([\w-]+)',
        "method": r'method[:\s]*([\w\+]+)',
        "headless": r'headless[:\s]*(\w+)',
        "browser": r'browser[:\s]*([\w\s]+)',
        "error": r'error[:\s]*([\w_]+)',
        "issue": r'issue[:\s]*([\w_]+)',
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, block, re.IGNORECASE)
        if match:
            conditions[key] = match.group(1).strip()
    return conditions


# ═══════════════════════════════════════════════════════════════════════════
# 2. 主构建流程
# ═══════════════════════════════════════════════════════════════════════════

def build_all(rebuild: bool = True):
    """从 MD 文件构建全部索引。"""
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

    print("=" * 60)
    print("AI认识论 P0 索引构建器")
    print("=" * 60)

    categories = sorted([d for d in EXPERIENCES_DIR.iterdir() if d.is_dir()])
    if not categories:
        print("WARNING: 未找到任何分类目录")
        return

    print(f"发现 {len(categories)} 个分类: {[d.name for d in categories]}")
    print()

    total_sensory = 0
    total_rational = 0
    g = ExperienceGraph()

    for cat_dir in categories:
        category = cat_dir.name
        sensory_file = cat_dir / "感性.md"
        rational_file = cat_dir / "理性.md"

        print(f"-- [{category}] --")

        # 感性记录
        if sensory_file.exists():
            records = parse_sensory_record(sensory_file)
            print(f"  感性记录: {len(records)} 条")
            for r in records:
                try:
                    embed_text = f"{r['title']}\n{r['content'][:2000]}"
                    add_experience(r["id"], embed_text, category, "感性", str(datetime.now()))
                    g.add_node(r["id"], category, "感性", r["id"], r["title"],
                              conditions=r.get("conditions", {}))
                    total_sensory += 1
                    print(f"    [OK] {r['id']}")
                except Exception as e:
                    print(f"    [ERR] {r['id']}: {e}")

        # 理性规则
        if rational_file.exists():
            rules = parse_rational_rules(rational_file)
            print(f"  理性规则: {len(rules)} 条")
            for r in rules:
                try:
                    embed_text = f"{r['title']}\n{r['content'][:2000]}"
                    add_experience(r["id"], embed_text, category, "理性", str(datetime.now()))
                    g.add_node(r["id"], category, "理性", r["id"], r["title"],
                              conditions=r.get("conditions", {}))
                    total_rational += 1
                    print(f"    [OK] {r['id']}")
                except Exception as e:
                    print(f"    [ERR] {r['id']}: {e}")

        # 自动推断关系边
        records = parse_sensory_record(sensory_file) if sensory_file.exists() else []
        rules = parse_rational_rules(rational_file) if rational_file.exists() else []
        _infer_refinement_edges(g, records, rules, category)
        _infer_similarity_edges(g)

        print()

    print("=" * 60)
    print("构建完成！")
    vs = vec_stats()
    gs = g.stats()
    print(f"  感性经验: {total_sensory}")
    print(f"  理性规则: {total_rational}")
    print(f"  向量总数: {vs['total_vectors']}")
    print(f"  图谱节点: {gs['nodes']}")
    print(f"  图谱边数: {gs['edges']} (跨分类: {gs['cross_category_edges']})")
    print(f"  关系分布: {gs['by_relation']}")
    print("=" * 60)


def _infer_refinement_edges(g: ExperienceGraph, records: list, rules: list, category: str):
    """自动推断感性->理性提炼关系。"""
    for rule in rules:
        rid = rule["id"]
        for rec in records:
            rec_id = rec["id"]
            rid_prefix = rid.split("_")[0] if "_" in rid else ""
            rec_prefix = rec_id.split("_")[0] if "_" in rec_id else ""
            if rid_prefix and rec_prefix and rid_prefix == rec_prefix:
                g.add_edge(rid, rec_id, "refined_from", 0.8,
                          f"理性规则提炼自感性记录")


def _infer_similarity_edges(g: ExperienceGraph):
    """推断相似关系：基于条件标签相似度连接跨分类经验。"""
    nodes = list(g.graph["nodes"].items())
    for i, (id_a, nd_a) in enumerate(nodes):
        for id_b, nd_b in nodes[i + 1:]:
            if nd_a.get("type") == "感性" and nd_b.get("type") == "感性":
                cond_a = nd_a.get("conditions", {})
                cond_b = nd_b.get("conditions", {})
                common = set(cond_a.keys()) & set(cond_b.keys())
                if len(common) >= 1:
                    matching = sum(1 for k in common if cond_a.get(k) == cond_b.get(k))
                    if matching >= 1 and nd_a.get("category") != nd_b.get("category"):
                        g.add_edge(id_a, id_b, "similar_to", matching / len(common),
                                  f"相似条件: {', '.join(common)}")


# ═══════════════════════════════════════════════════════════════════════════
# 3. 统计
# ═══════════════════════════════════════════════════════════════════════════

def stats():
    vs = vec_stats()
    g = ExperienceGraph()
    gs = g.stats()

    print("=" * 60)
    print("AI认识论 P0 混合存储 - 统计")
    print("=" * 60)
    print(f"\n向量库:")
    print(f"  向量总数: {vs['total_vectors']}")
    print(f"  活跃条目: {vs['active_entries']}")
    print(f"  嵌入维度: {vs['embedding_dim']}")
    print(f"  按类型: {vs['by_type']}")
    print(f"  按分类: {vs['by_category']}")
    print(f"\n经验图谱:")
    print(f"  节点数: {gs['nodes']}")
    print(f"  边数: {gs['edges']}")
    print(f"  跨分类关联: {gs['cross_category_edges']}")
    print(f"  按类型: {gs['by_type']}")
    print(f"  按关系: {gs['by_relation']}")
    print("=" * 60)


# ═══════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="P0 索引构建器")
    parser.add_argument("command", choices=["build", "stats", "rebuild"],
                       help="build=增量构建, rebuild=全量重建, stats=统计")
    args = parser.parse_args()

    if args.command in ("build", "rebuild"):
        build_all(rebuild=(args.command == "rebuild"))
    elif args.command == "stats":
        stats()