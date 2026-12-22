#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only category searches; all category directories and both record headers."""
import sys
import os
import re
import json
import warnings
from pathlib import Path

WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT') or Path(__file__).resolve().parent.parent).expanduser().resolve()
MEMORY_DIR = WORKSPACE / 'memory'
HEADER = re.compile(r'^##(?: 错误记录)?\s+\[(E\d{8,})\](?:\s*\[sig:\s*([^\]]+)\])?', re.MULTILINE)
CATEGORY_MAPPING = {
    '00': '00-认识论', '01': '01-Edge浏览器', '02': '02-B站API',
    '03': '03-文件处理', '04': '04-剪映', '05': '05-微信消息',
    '06': '06-定时任务', '07': '07-Python环境', '08': '08-Node.js环境',
    '09': '09-动效生成', '99': '99-其他',
}


def read_source(path):
    try:
        return path.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError) as exc:
        warnings.warn(f'Cannot read {path}: {exc}', RuntimeWarning)
        return ''


def records(text):
    headers = list(HEADER.finditer(text))
    for i, match in enumerate(headers):
        yield match.group(1), match.group(2) or '', text[match.start():headers[i+1].start() if i+1<len(headers) else len(text)]


def text_similarity(a, b):
    words = a.lower().split()
    return sum(word in b.lower() for word in words) / len(words) if words else 0.0


def contextual_score(query, context, item_content):
    return text_similarity(query, item_content) * .7


def search_contextual(query, keywords, context=None, k=5):
    results = []
    for source in sorted(MEMORY_DIR.glob('*/感性.md')):
        for eid, sig, block in records(read_source(source)):
            score = contextual_score(query, context or {}, block)
            if score > 0 and (not keywords or any(kw.lower() in block.lower() for kw in keywords)):
                results.append({'score': round(score, 4), 'file': str(source.relative_to(WORKSPACE)),
                                'file_path': str(source), 'exp_id': eid, 'sig': sig,
                                'category': source.parent.name, 'preview': ' '.join(block.split())[:500]})
    return sorted(results, key=lambda item: item['score'], reverse=True)[:max(0, k)]


def do_contextual(args):
    args = list(args)
    k = 5
    if '--top' in args:
        i = args.index('--top')
        if i+1 < len(args):
            try: k = int(args[i+1])
            except ValueError: pass
            del args[i:i+2]
    for flag in ('--ctx', '--contextual'):
        if flag in args:
            query = ' '.join(args[args.index(flag)+1:])
            results = search_contextual(query, query.split(), {}, k)
            return {'action': 'contextual_search', 'query': query, 'found': len(results), 'results': results}
    return None


def get_category_name(code):
    code = code.zfill(2)
    return CATEGORY_MAPPING.get(code, f'XX-{code}')


def search_file(filepath, keywords, sig_filter=None):
    if not filepath.is_file(): return None
    content = read_source(filepath)
    results = []
    for eid, sig, block in records(content):
        if (sig_filter and sig.casefold() == sig_filter.casefold()):
            results.append(block.strip()[:2000])
        elif not sig_filter and any(kw and kw.casefold() in block.casefold() for kw in keywords):
            results.append({'exp_id': eid, 'sig': sig, 'context': block.strip()[:1000]})
    if sig_filter and not results and filepath.name == '理性.md':
        # Rational rules have no E id: explicit field only, never an arbitrary substring.
        for block in re.split(r'(?=^###? )', content, flags=re.MULTILINE):
            sigs = re.findall(r'(?:Error Signature|semantic_signature|sig)\*?\*?\s*[:：]\s*[`\s]*([\w-]+)', block)
            if sig_filter.casefold() in {s.casefold() for s in sigs}: results.append(block[:2000])
    if not sig_filter and not results:
        for kw in keywords:
            if not kw: continue
            match = re.search(re.escape(kw), content, re.IGNORECASE)
            if match: results.append({'keyword': kw, 'context': content[max(0, match.start()-80):match.end()+300].strip()})
    return {'file': str(filepath.relative_to(WORKSPACE)), 'matches': results} if results else None


def search_category(code, keywords, file_type=None):
    # Codes are selectors, not a hardcoded enumeration of all existing categories.
    dirs = [p for p in sorted(MEMORY_DIR.iterdir()) if p.is_dir() and
            (p.name == code or p.name.startswith(code.zfill(2)+'-') or p.name == get_category_name(code))] if MEMORY_DIR.is_dir() else []
    return [r for p in dirs for name in ('感性', '理性') if not file_type or file_type == name
            if (r := search_file(p / (name+'.md'), keywords))]


def search_all_rational(keywords):
    return [r for p in sorted(MEMORY_DIR.glob('*/理性.md')) if (r := search_file(p, keywords))]


def search_by_sig(sig):
    if not sig: return []
    return [r for name in ('感性.md','理性.md') for p in sorted(MEMORY_DIR.glob('*/'+name))
            if (r := search_file(p, [], sig_filter=sig))]


def main():
    args = sys.argv[1:]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        if any(f in args for f in ('--ctx','--contextual')):
            result = do_contextual(args)
        elif not args:
            raise SystemExit('用法: category_search.py [--ctx query] [01|all|--sig|--global] [关键词...]')
        else:
            arg, keywords = args[0], args[1:]
            if arg == '--sig':
                rows, action = search_by_sig(keywords[0] if keywords else ''), 'sig_search'
            elif arg == '--global':
                rows = [r for name in ('感性.md','理性.md') for p in sorted(MEMORY_DIR.glob('*/'+name))
                        if (r := search_file(p, keywords))]
                action = 'global'
            elif arg == 'all':
                rows, action = search_all_rational(keywords), 'all_rational'
            else:
                ftype = '理性' if arg.endswith('理性') else '感性' if arg.endswith('感性') else None
                rows, action = search_category(arg[:-2] if ftype else arg, keywords, ftype), ftype or 'category'
            result = {'action': action, 'found': bool(rows), 'results': rows}
        result['warnings'] = list(dict.fromkeys(str(w.message) for w in caught))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
