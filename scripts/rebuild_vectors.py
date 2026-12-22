#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
rebuild_vectors.py — 向量索引全量重建脚本
用法: python rebuild_vectors.py [--model MODEL] [--dry-run]

策略：
1. 备份现有 vectors.npy 和 index.json
2. 扫描 memory/ 下所有 .md 文件
3. 用指定 embedding 模型重新生成向量
4. 写入新的 vectors.npy 和 index.json

如果 Ollama embedding 不可用，自动跳过向量重建，
仅清理旧的不一致索引（让 fulltext_grep 通路接管检索）。
"""

import json
import os
import shutil
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

CST = timezone(timedelta(hours=8))

SKILL_DIR = Path(__file__).parent.parent
VECTOR_DIR = SKILL_DIR / "memory" / "vectors"
MEMORY_DIR = SKILL_DIR / "memory"

VEC_NPY = VECTOR_DIR / "vectors.npy"
VEC_IDX = VECTOR_DIR / "index.json"
BACKUP_DIR = VECTOR_DIR / "backups"


def now_iso():
    return datetime.now(CST).isoformat()


def backup_existing():
    """备份现有向量文件"""
    if not BACKUP_DIR.exists():
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    
    ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
    
    if VEC_NPY.exists():
        dst = BACKUP_DIR / f"vectors_{ts}.npy"
        shutil.copy2(VEC_NPY, dst)
        print(f"[BACKUP] {VEC_NPY.name} -> {dst}")
    
    if VEC_IDX.exists():
        dst = BACKUP_DIR / f"index_{ts}.json"
        shutil.copy2(VEC_IDX, dst)
        print(f"[BACKUP] {VEC_IDX.name} -> {dst}")


def scan_md_files():
    """扫描 memory/ 下所有 .md 文件"""
    files = []
    for root, dirs, fnames in os.walk(MEMORY_DIR):
        # 跳过 vectors 目录
        if "vectors" in root:
            continue
        for fn in fnames:
            if fn.endswith(".md"):
                fpath = os.path.join(root, fnames[fnames.index(fn)])
                files.append(fpath)
    # 重新扫描（上面的逻辑有bug）
    files = []
    for root, dirs, fnames in os.walk(MEMORY_DIR):
        if "vectors" in root:
            continue
        for fn in fnames:
            if fn.endswith(".md"):
                files.append(os.path.join(root, fn))
    return files


def clear_vectors(dry_run=False):
    """清空现有不一致的向量索引"""
    if dry_run:
        print(f"[DRY-RUN] Would delete {VEC_NPY}")
        print(f"[DRY-RUN] Would delete {VEC_IDX}")
        return
    
    for f in [VEC_NPY, VEC_IDX]:
        if f.exists():
            f.unlink()
            print(f"[CLEAR] Deleted {f}")


def test_ollama_embedding(model="qwen3-embedding:0.6b"):
    """测试 Ollama embedding 是否可用"""
    import requests
    os.environ['NO_PROXY'] = 'localhost,127.0.0.1'
    os.environ['no_proxy'] = 'localhost,127.0.0.1'
    try:
        resp = requests.post(
            "http://localhost:11434/api/embed",
            json={"model": model, "input": "test"},
            timeout=30
        )
        resp.raise_for_status()
        data = resp.json()
        emb = data.get("embeddings", [[data.get("embedding", [])]])[0]
        print(f"[OK] {model} 可用，维度={len(emb)}")
        return True, len(emb)
    except Exception as e:
        print(f"[FAIL] {model} 不可用: {type(e).__name__}: {e}")
        return False, 0


def rebuild(model="qwen3-embedding:0.6b", dry_run=False):
    """全量重建向量索引"""
    print(f"\n{'='*60}")
    print(f"向量索引全量重建 | model={model} | dry_run={dry_run}")
    print(f"{'='*60}\n")
    
    # 1. 备份
    print("[1/5] 备份现有文件...")
    backup_existing()
    
    # 2. 测试 embedding
    print("\n[2/5] 测试 Ollama embedding...")
    ok, dim = test_ollama_embedding(model)
    
    if not ok:
        print("\n[!] Ollama embedding 不可用，跳过重建。")
        print("    - 保留现有向量索引不变")
        print("    - 等 Ollama 恢复后重新运行本脚本重建")
        print("    - unified_search.py 的 fulltext_grep 通路仍可工作\n")
        print("\n[跳过] 向量索引未修改。")
        return False
    
    # 3. 扫描 MD 文件
    print("\n[3/5] 扫描经验文件...")
    md_files = scan_md_files()
    print(f"    找到 {len(md_files)} 个 .md 文件")
    
    # 4. 重建向量
    print(f"\n[4/5] 用 {model} 重建向量...")
    import numpy as np
    from vector_store import add_experience
    
    if dry_run:
        print(f"[DRY-RUN] Would process {len(md_files)} files")
        return True
    
    # 先清空旧索引
    clear_vectors()
    
    success = 0
    failed = 0
    for fpath in md_files:
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                content = f.read()
            
            # 提取 exp_id 和 category
            rel = os.path.relpath(fpath, str(MEMORY_DIR))
            parts = rel.replace("\\", "/").split("/")
            category = parts[0] if len(parts) > 1 else "99-其他"
            exp_type = os.path.splitext(parts[-1])[0]  # 感性/理性
            exp_id = rel.replace("\\", "/")
            
            add_experience(exp_id, content[:2000], category, exp_type)
            success += 1
            if success % 5 == 0:
                print(f"    已处理 {success}/{len(md_files)}")
        except Exception as e:
            print(f"    [WARN] {fpath}: {e}")
            failed += 1
    
    # 5. 验证
    print(f"\n[5/5] 验证...")
    from vector_store import stats as vec_stats
    s = vec_stats()
    print(f"    向量数: {s['total_vectors']}")
    print(f"    活跃条目: {s['active_entries']}")
    print(f"    维度: {s['embedding_dim']}")
    print(f"    成功: {success}, 失败: {failed}")
    
    print(f"\n[完成] 向量索引重建完毕！")
    return True


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="向量索引全量重建")
    parser.add_argument("--model", default="qwen3-embedding:0.6b", help="Embedding 模型")
    parser.add_argument("--dry-run", action="store_true", help="只看不改")
    args = parser.parse_args()
    
    rebuild(model=args.model, dry_run=args.dry_run)
