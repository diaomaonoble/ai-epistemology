#!/usr/bin/env python3
"""
记忆清理脚本：三层生命周期管理
用法:
  python memory_cleanup.py --scan          # 扫描所有大类的记忆状态
  python memory_cleanup.py --archive 01    # 归档指定大类的超期记录
  python memory_cleanup.py --compress 01   # 压缩指定大类的重复记录
  python memory_cleanup.py --all           # 执行全部清理
"""
import os, sys, re, json
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict
from typing import Optional

WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT', str(Path(__file__).resolve().parent.parent)))
MEMORY_DIR = WORKSPACE / 'memory'

THRESHOLD_ARCHIVE_DAYS = 90    # 超过90天 → 归档
THRESHOLD_COMPRESS_DUPLICATES = 10  # 同一signature出现10次+ → 压缩
MAX_ENTRIES_PER_SIG = 5        # 压缩后每个signature最多保留5条


def parse_date(date_str: str) -> Optional[datetime]:
    formats = ['%Y-%m-%d', '%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S']
    for fmt in formats:
        try:
            return datetime.strptime(date_str.strip()[:len(fmt)], fmt)
        except ValueError:
            pass
    return None


def error_signature_from_text(text: str) -> str:
    """从文本生成 signature（简化版）"""
    import hashlib
    text = text.lower()
    text = re.sub(r'0x[0-9a-f]{4,}', '0xHEX', text)
    text = re.sub(r'\d{10,}', 'TIMESTAMP', text)
    text = re.sub(r'["\'][^"\']*["\']', 'STR', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return hashlib.md5(text.encode('utf-8')).hexdigest()[:12]


def scan_category(category_code: str) -> dict:
    """扫描指定大类，返回各文件的统计信息"""
    cat_glob = f'{category_code.zfill(2)}-*/感性.md'
    sensual_files = list(MEMORY_DIR.glob(cat_glob))

    stats = {
        'total_records': 0,
        'old_records': [],      # 超90天
        'duplicate_sigs': defaultdict(list),  # sig → [records]
        'files': []
    }

    for sf in sensual_files:
        try:
            content = sf.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue

        today = datetime.now()
        records = re.split(r'\n(?=## )', content)

        for rec in records:
            if not rec.strip():
                continue

            # 提取时间和 signature
            date_m = re.search(r'\*\*时间\*\*[:\s]*(\d{4}[-/]\d{2}[-/]\d{2}[^\n]*)', rec)
            sig_m = re.search(r'\[sig:\s*([a-f0-9]{8,})\]', rec)

            sig = sig_m.group(1) if sig_m else error_signature_from_text(rec[:200])
            date = parse_date(date_m.group(1)) if date_m else None

            if date:
                days_old = (today - date).days
                is_success = '**结果**: 成功' in rec or '**结果**: ✅' in rec

                stats['total_records'] += 1
                stats['duplicate_sigs'][sig].append({
                    'date': date.strftime('%Y-%m-%d'),
                    'days_old': days_old,
                    'is_success': is_success,
                    'snippet': rec[:100]
                })

                if days_old > THRESHOLD_ARCHIVE_DAYS:
                    stats['old_records'].append({
                        'sig': sig,
                        'days_old': days_old,
                        'date': date.strftime('%Y-%m-%d')
                    })

        stats['files'].append(str(sf.relative_to(WORKSPACE)))

    # 找重复
    duplicates = {sig: recs for sig, recs in stats['duplicate_sigs'].items()
                  if len(recs) >= THRESHOLD_COMPRESS_DUPLICATES}

    stats['duplicate_sigs'] = {sig: recs for sig, recs in duplicates.items()}
    return stats


def archive_old_records(category_code: str) -> dict:
    """将超期记录归档到感性_archive.md"""
    stats = scan_category(category_code)
    cat_dirs = list(MEMORY_DIR.glob(f'{category_code.zfill(2)}-*/'))
    if not cat_dirs:
        return {'error': '大类目录不存在'}

    cat_dir = cat_dirs[0]
    sensual_file = cat_dir / '感性.md'
    archive_file = cat_dir / '感性_archive.md'
    today_str = datetime.now().strftime('%Y-%m-%d')

    if not stats['old_records']:
        return {'archived': 0, 'message': '无超期记录'}

    # 生成归档内容
    archive_entries = []
    new_sensual_content = None

    if sensual_file.exists():
        content = sensual_file.read_text(encoding='utf-8', errors='ignore')

        for old in stats['old_records']:
            sig = old['sig']
            # 找到并移除该记录块
            sig_marker = f'`{sig}`'
            if sig_marker not in content and sig not in content:
                continue

            # 提取该记录块
            start = max(0, content.find(f'`{sig}`') - 1)
            if f'`{sig}`' not in content:
                start = content.find(sig)
            start = max(0, content.rfind('##', 0, start) - 1)

            end = content.find('##', start + 1)
            if end == -1:
                end = len(content)

            block = content[start:end]
            archive_entries.append(block)
            content = content[:start] + content[end:]

        new_sensual_content = content
        sensual_file.write_text(new_sensual_content, encoding='utf-8', errors='ignore')

    # 写入归档文件
    archive_note = f"\n## [归档] {today_str} — {len(archive_entries)}条记录\n"
    for entry in archive_entries:
        archive_note += entry + '\n'

    if archive_file.exists():
        ac = archive_file.read_text(encoding='utf-8', errors='ignore')
        archive_file.write_text(ac + archive_note, encoding='utf-8', errors='ignore')
    else:
        archive_file.write_text(f"# {cat_dir.name} - 感性归档\n{archive_note}", encoding='utf-8', errors='ignore')

    return {
        'archived': len(archive_entries),
        'file': str(archive_file.relative_to(WORKSPACE))
    }


def compress_duplicates(category_code: str) -> dict:
    """压缩重复的 Error Signature 记录"""
    stats = scan_category(category_code)
    cat_dirs = list(MEMORY_DIR.glob(f'{category_code.zfill(2)}-*/'))
    if not cat_dirs:
        return {'error': '大类目录不存在'}

    if not stats['duplicate_sigs']:
        return {'compressed': 0, 'message': '无重复记录需压缩'}

    cat_dir = cat_dirs[0]
    sensual_file = cat_dir / '感性.md'

    if not sensual_file.exists():
        return {'compressed': 0, 'message': '感性.md不存在'}

    content = sensual_file.read_text(encoding='utf-8', errors='ignore')
    total_compressed = 0

    for sig, recs in stats['duplicate_sigs'].items():
        keep = recs[-MAX_ENTRIES_PER_SIG:]  # 保留最近的N条
        remove = recs[:-MAX_ENTRIES_PER_SIG]  # 删除多余的

        for rem_rec in remove:
            # 在文件中找到并移除该块
            date_str = rem_rec['date']
            # 找包含该日期的记录块
            pattern = re.compile(r'\n## [^\n]+\n.*?' + re.escape(date_str) + r'.*?(?=\n## |\Z)', re.DOTALL)
            # 简化：直接找包含 [sig: sig] 的块
            sig_marker = f'`{sig}`'
            if sig_marker not in content:
                continue

            pos = content.find(sig_marker)
            start = max(0, content.rfind('##', 0, pos) - 1)
            end = content.find('##', pos)
            if end == -1:
                end = len(content)

            content = content[:start] + content[end:]
            total_compressed += 1

    if total_compressed > 0:
        sensual_file.write_text(content, encoding='utf-8', errors='ignore')

    return {
        'compressed': total_compressed,
        'signatures_compressed': len(stats['duplicate_sigs'])
    }


def main():
    args = sys.argv[1:]

    if not args or '--help' in args:
        print("用法:")
        print("  --scan     扫描所有大类记忆状态")
        print("  --archive  <大类>  归档超期记录（>90天）")
        print("  --compress <大类>  压缩重复记录")
        print("  --all      执行全部清理")
        sys.exit(0)

    if '--scan' in args or len(args) == 1 and args[0] not in ['--all', '--archive', '--compress']:
        results = {}
        for i in range(10):
            code = f'0{i}'
            stats = scan_category(code)
            if stats['total_records'] > 0:
                results[code] = {
                    'total_records': stats['total_records'],
                    'old_records': len(stats['old_records']),
                    'duplicate_signatures': len(stats['duplicate_sigs']),
                    'files': len(stats['files'])
                }

        print(json.dumps({
            'action': 'scan',
            'threshold_archive_days': THRESHOLD_ARCHIVE_DAYS,
            'threshold_compress_duplicates': THRESHOLD_COMPRESS_DUPLICATES,
            'results': results,
            'total_categories': len(results)
        }, ensure_ascii=False, indent=2))

    elif '--all' in args:
        all_results = {}
        for i in range(10):
            code = f'0{i}'
            stats = scan_category(code)
            if stats['total_records'] > 0:
                r1 = archive_old_records(code)
                r2 = compress_duplicates(code)
                all_results[code] = {'archive': r1, 'compress': r2}

        print(json.dumps({'action': 'all', 'results': all_results}, ensure_ascii=False, indent=2))

    elif '--archive' in args:
        idx = args.index('--archive')
        code = args[idx + 1] if idx + 1 < len(args) else '01'
        result = archive_old_records(code)
        print(json.dumps({'action': 'archive', 'category': code, **result}, ensure_ascii=False, indent=2))

    elif '--compress' in args:
        idx = args.index('--compress')
        code = args[idx + 1] if idx + 1 < len(args) else '01'
        result = compress_duplicates(code)
        print(json.dumps({'action': 'compress', 'category': code, **result}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
