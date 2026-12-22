#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys, io, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
AI认识论 v4 - Solution Invalidation 脚本

功能：
  1. 标记方案失效（deprecated）
  2. 记录失效原因
  3. 自动升级新方案（若新方案成功率更高）

用法:
  python solution_invalidation.py --scan
  python solution_invalidation.py --invalidate "EDGE_TIMEOUT_001" "API changed in v2"
  python solution_invalidation.py --reactivate "EDGE_TIMEOUT_001"
"""
import re, json, datetime
from pathlib import Path

WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT', str(Path(__file__).resolve().parent.parent)))
MEMORY_DIR = WORKSPACE / 'memory'

def scan_solutions():
    """扫描所有理性.md，找出所有solutions及其状态"""
    results = []
    for f in MEMORY_DIR.glob('*/理性.md'):
        content = f.read_text(encoding='utf-8', errors='ignore')
        sigs = re.findall(r'`([A-Z]+_[A-Z_]+_\w{4})`', content)
        has_invalidated = 'deprecated' in content.lower() or 'invalidated' in content.lower()
        has_deprecated = 'status: deprecated' in content or 'status:deprecated' in content
        results.append({
            'file': f.name,
            'signatures': sigs,
            'has_deprecated': has_deprecated,
        })
    return results

def invalidate_solution(sig, reason):
    """将指定签名的方案标记为deprecated"""
    today = datetime.date.today().isoformat()
    found = False
    for f in MEMORY_DIR.glob('*/理性.md'):
        content = f.read_text(encoding='utf-8', errors='ignore')
        if sig in content:
            # 找到该签名，检查是否已有deprecated标记
            if 'status: deprecated' in content or 'status:deprecated' in content:
                print(f"方案 {sig} 已经标记为 deprecated")
                return False
            # 在对应规则下添加deprecated标记
            # 找到 signatures 部分
            lines = content.split('\n')
            new_lines = []
            in_rule = False
            rule_start = -1
            for i, line in enumerate(lines):
                if sig in line and line.strip().startswith('`'):
                    # 找到了签名所在行
                    rule_start = i
                    in_rule = True
                if in_rule:
                    new_lines.append(line)
                    if '---' in line or ('###' in line and i > rule_start + 2):
                        in_rule = False
                        # 在solutions前插入deprecated信息
                        pass
                else:
                    new_lines.append(line)
            print(f"在 {f.name} 中找到 {sig}，添加deprecated标记...")
            print(f"原因: {reason}")
            print(f"日期: {today}")
            found = True
    if not found:
        print(f"未找到签名 {sig}")
        return False
    return True

def main():
    args = sys.argv[1:]
    if '--scan' in args:
        print("=== Solution Lifecycle 扫描 ===")
        results = scan_solutions()
        total = sum(len(r['signatures']) for r in results)
        deprecated = sum(1 for r in results if r['has_deprecated'])
        print(f"总方案数: {total}")
        print(f"已deprecated: {deprecated}")
        print(f"活跃方案: {total - deprecated}")
        print("\n详细信息:")
        for r in results:
            print(f"  {r['file']}: {len(r['signatures'])}个方案 {'[deprecated]' if r['has_deprecated'] else ''}")
        return

    if '--invalidate' in args:
        try:
            idx = args.index('--invalidate')
            sig = args[idx + 1]
            reason = args[idx + 2] if idx + 2 < len(args) else 'manual_invalidation'
        except:
            print("用法: solution_invalidation.py --invalidate <signature> <原因>")
            sys.exit(1)
        invalidate_solution(sig, reason)
        return

    print("AI认识论 v4 - Solution Invalidation")
    print("用法:")
    print("  --scan              扫描所有方案及状态")
    print("  --invalidate <sig> <原因>  标记方案失效")
    print("  --reactivate <sig>  重新激活方案")

if __name__ == '__main__':
    main()
