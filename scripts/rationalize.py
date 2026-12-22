#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys
import io
# 强制 UTF-8 输出（修复 Windows GBK 终端 emoji 报错）
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

"""
感性→理性 自动提炼脚本

触发条件（三条件晋升模型）：
  1. 同一 Error Signature 出现 ≥ N 次（默认3）
  2. 成功率 ≥ S（默认80%）
  3. 时间跨度 ≥ T 天（默认7天）

用法:
  # 扫描所有大类，输出待提炼列表
  python rationalize.py --scan

  # 对指定大类执行提炼
  python rationalize.py --promote 01

  # 自动提炼所有满足条件的规则
  python rationalize.py --auto
"""
import os
import re
import json
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict
from typing import Optional, Tuple

WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT', str(Path(__file__).resolve().parent.parent)))
MEMORY_DIR = WORKSPACE / 'memory'

# 提炼阈值（可配置）
THRESHOLD_N = 3        # 触发次数
THRESHOLD_S = 0.8     # 成功率
THRESHOLD_T = 7       # 时间跨度（天）
ARCHIVE_AGE_DAYS = 180  # 归档阈值（天）


# ─────────────────────────────────────────
# 工具函数
# ─────────────────────────────────────────

def error_signature(text: str) -> str:
    """生成 Error Signature"""
    text = text.lower()
    text = re.sub(r'0x[0-9a-f]{4,}', '0xHEX', text)
    text = re.sub(r'pid\s+\d+', 'pid PID', text)
    text = re.sub(r'\d{10,}', 'TIMESTAMP', text)
    text = re.sub(r'["\'][^"\']*["\']', 'STR', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return hashlib.md5(text.encode('utf-8')).hexdigest()[:12]


def parse_date(date_str: str) -> Optional[datetime]:
    """从日期字符串解析日期"""
    formats = ['%Y-%m-%d', '%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S', '%Y/%m/%d']
    date_str = date_str.strip()
    for fmt in formats:
        try:
            return datetime.strptime(date_str[:len(fmt)], fmt)
        except ValueError:
            pass
    return None


# ─────────────────────────────────────────
# 扫描感性.md，按 Error Signature 聚类
# ─────────────────────────────────────────

def scan_sensual(category_code: str) -> dict:
    """
    扫描指定大类的感性.md，按 Error Signature 聚类。
    返回 {signature: {count, successes, failures, first_date, last_date, records}}
    """
    cat_name = f'{category_code.zfill(2)}-*/感性.md'
    clusters = defaultdict(lambda: {
        'count': 0, 'successes': 0, 'failures': 0,
        'first_date': None, 'last_date': None,
        'records': []
    })

    for sf in MEMORY_DIR.glob(cat_name):
        try:
            content = sf.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue

        # 提取所有错误记录块
        # 格式：## 错误记录 [Exxxx] ... - **时间**: YYYY-MM-DD HH:MM ...
        blocks = re.split(r'\n(?=## 错误记录)', content)

        for block in blocks:
            if not block.strip():
                continue

            # 提取时间
            date_match = re.search(r'\*\*时间\*\*[:\s]*(\d{4}[-/]\d{2}[-/]\d{2}[^\n]*?)\n', block)
            if not date_match:
                continue
            record_date = parse_date(date_match.group(1))
            if not record_date:
                continue

            # 提取 Error Signature（从 [sig: xxxx] 或从错误文本生成）
            sig_match = re.search(r'\[sig:\s*([a-f0-9]{8,})\]', block)
            if sig_match:
                sig = sig_match.group(1)
            else:
                # 从错误文本生成
                err_match = re.search(r'\*\*触发条件\*\*[:\s]*([^\n]+)', block)
                if err_match:
                    sig = error_signature(err_match.group(1))
                else:
                    sig = 'unknown'

            # 提取结果
            result_match = re.search(r'\*\*结果\*\*[:\s]*([^\n]+)', block)
            result = result_match.group(1).strip().lower() if result_match else ''

            is_success = '成功' in result or 'pass' in result.lower()

            # 更新聚类
            c = clusters[sig]
            c['count'] += 1
            if is_success:
                c['successes'] += 1
            else:
                c['failures'] += 1

            if c['first_date'] is None or record_date < c['first_date']:
                c['first_date'] = record_date
            if c['last_date'] is None or record_date > c['last_date']:
                c['last_date'] = record_date

            c['records'].append({
                'date': record_date,
                'result': result,
                'solution': re.search(r'\*\*解决方案\*\*[:\s]*([^\n]+)', block),
                'block': block[:200]
            })

    return dict(clusters)


def check_promotion(cluster: dict) -> Tuple[bool, str]:
    """
    检查聚类是否满足提炼条件。
    返回 (是否可提炼, 原因)
    """
    if cluster['count'] < THRESHOLD_N:
        return False, f"触发次数 {cluster['count']} < {THRESHOLD_N}"

    success_rate = cluster['successes'] / cluster['count']
    if success_rate < THRESHOLD_S:
        return False, f"成功率 {success_rate:.0%} < {THRESHOLD_S:.0%}"

    if cluster['first_date'] and cluster['last_date']:
        span = (cluster['last_date'] - cluster['first_date']).days
        if span < THRESHOLD_T:
            return False, f"时间跨度 {span}天 < {THRESHOLD_T}天"

    return True, f"✓ 触发{cluster['count']}次, 成功率{success_rate:.0%}, 跨度{(cluster['last_date']-cluster['first_date']).days}天"


# ─────────────────────────────────────────
# 执行提炼：写入理性.md + 归档感性记录
# ─────────────────────────────────────────

def promote_to_rational(category_code: str, sig: str, cluster: dict) -> dict:
    """将满足条件的聚类提炼到理性.md"""
    cat_dirs = list(MEMORY_DIR.glob(f'{category_code.zfill(2)}-*/'))
    if not cat_dirs:
        return {'error': f'未找到大类目录: {category_code}'}

    cat_dir = cat_dirs[0]
    rational_file = cat_dir / '理性.md'
    archive_file = cat_dir / '感性_archive.md'

    # 生成理性规则
    today = datetime.now().strftime('%Y-%m-%d')
    success_rate = cluster['successes'] / cluster['count']
    span_days = (cluster['last_date'] - cluster['first_date']).days

    # 找最佳解决方案（最常见的成功解决方案）
    sol_map = defaultdict(int)
    for rec in cluster['records']:
        if '成功' in rec['result'] or 'pass' in rec['result'].lower():
            sol_text = rec.get('solution', '')
            if sol_text:
                sol_map[sol_text.group(1)] += 1
    best_solution = max(sol_map, key=sol_map.get) if sol_map else '(见感性记录)'

    rule_entry = f"""
### [规则] {cluster['records'][0]['block'].split('**小类**')[1].split('**')[0].strip() if '**小类**' in cluster['records'][0]['block'] else '同类错误'}

- **Error Signature**: `{sig}`
- **触发次数**: {cluster['count']}次
- **成功率**: {success_rate:.0%}
- **时间跨度**: {span_days}天（{cluster['first_date'].strftime('%Y-%m-%d')} ~ {cluster['last_date'].strftime('%Y-%m-%d')}）
- **最佳解决方案**: {best_solution}
- **提炼日期**: {today}
- **提炼条件**: 触发{cluster['count']}次，成功{cluster['successes']}次，失败{cluster['failures']}次

"""

    # 写入理性.md
    if rational_file.exists():
        existing = rational_file.read_text(encoding='utf-8', errors='ignore')
    else:
        existing = f"# {cat_dir.name} - 理性规律\n\n"

    # 检查是否已有同名规则
    if f'`{sig}`' in existing:
        return {'skipped': True, 'reason': '规则已存在', 'signature': sig}

    # 在 ## 更新记录 之前插入
    marker = '## 更新记录'
    if marker in existing:
        idx = existing.index(marker)
        new_content = existing[:idx] + rule_entry + '\n' + existing[idx:]
    else:
        new_content = existing.rstrip() + '\n' + rule_entry

    rational_file.write_text(new_content, encoding='utf-8', errors='ignore')

    # 归档感性记录
    archive_note = f"\n## [已提炼] {sig} → 理性.md @ {today}\n"
    if archive_file.exists():
        archive_content = archive_file.read_text(encoding='utf-8', errors='ignore')
        archive_file.write_text(archive_content + archive_note, encoding='utf-8', errors='ignore')
    else:
        archive_file.write_text(f"# {cat_dir.name} - 感性归档\n{archive_note}", encoding='utf-8', errors='ignore')

    return {
        'promoted': True,
        'signature': sig,
        'file': str(rational_file.relative_to(WORKSPACE)),
        'success_rate': f'{success_rate:.0%}',
        'count': cluster['count']
    }


# ─────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────

def scan_all() -> list:
    """扫描所有大类，返回待提炼列表"""
    pending = []
    for i in range(10):
        code = f'0{i}'
        clusters = scan_sensual(code)
        for sig, cluster in clusters.items():
            can_promote, reason = check_promotion(cluster)
            if can_promote:
                pending.append({
                    'category': code,
                    'signature': sig,
                    'cluster': cluster,
                    'reason': reason
                })
    return pending


def main():
    args = sys.argv[1:]

    if '--scan' in args or len(args) == 0:
        # 扫描所有大类
        pending = scan_all()
        print(json.dumps({
            'action': 'scan',
            'pending_count': len(pending),
            'pending': [{
                'category': p['category'],
                'signature': p['signature'],
                'reason': p['reason'],
                'count': p['cluster']['count'],
                'success_rate': f"{p['cluster']['successes']/p['cluster']['count']:.0%}"
            } for p in pending]
        }, ensure_ascii=False, indent=2))

    elif '--auto' in args:
        # 自动提炼所有满足条件的规则
        pending = scan_all()
        promoted = []
        for p in pending:
            r = promote_to_rational(p['category'], p['signature'], p['cluster'])
            promoted.append(r)

        succeeded = [r for r in promoted if r.get('promoted')]
        skipped = [r for r in promoted if r.get('skipped')]
        print(json.dumps({
            'action': 'auto',
            'total_pending': len(pending),
            'promoted': len(succeeded),
            'skipped': len(skipped),
            'results': promoted
        }, ensure_ascii=False, indent=2))

    elif '--promote' in args:
        idx = args.index('--promote')
        cat_code = args[idx + 1] if idx + 1 < len(args) else '01'
        clusters = scan_sensual(cat_code)

        results = []
        for sig, cluster in clusters.items():
            can_promote, reason = check_promotion(cluster)
            results.append({
                'signature': sig,
                'can_promote': can_promote,
                'reason': reason,
                'count': cluster['count'],
                'successes': cluster['successes'],
                'failures': cluster['failures'],
                'first': cluster['first_date'].strftime('%Y-%m-%d') if cluster['first_date'] else None,
                'last': cluster['last_date'].strftime('%Y-%m-%d') if cluster['last_date'] else None,
            })

        # 过滤可提炼的
        actionable = [r for r in results if r['can_promote']]
        for item in actionable:
            r = promote_to_rational(cat_code, item['signature'], {
                k: v for k, v in scan_sensual(cat_code).get(item['signature'], {}).items()
            })
            item['result'] = r

        print(json.dumps({
            'action': 'promote',
            'category': cat_code,
            'all_clusters': len(results),
            'actionable': len(actionable),
            'clusters': results
        }, ensure_ascii=False, indent=2))

    else:
        print("用法:")
        print("  --scan    扫描所有大类，输出待提炼列表")
        print("  --auto    自动提炼所有满足条件的规则")
        print("  --promote <大类>  对指定大类执行提炼")


if __name__ == '__main__':
    import sys
    main()
