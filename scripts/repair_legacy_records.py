"""Conservative legacy repair. Dry-run default; apply requires new backup directory.
Only exact five-argument shifts are repaired. Original bytes are backed up and
read back before writes. Invalid UTF-8 is explicitly marked, never guessed.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from store_io import atomic_write, file_lock

HEADER = re.compile(r'(?=^## (?:错误记录 )?\[E[^\]]+\])', re.M)
FIELD = re.compile(r'^- \*\*([^*\r\n]+)\*\*: ?([^\r\n]*)(\r?\n|$)', re.M)
BAD = re.compile(r'[\udc80-\udcff]+')
CORE = ('小类', '错误类型', '触发条件', '解决方案', '结果')
STATUS = {'success':'success','成功':'success','fail':'fail','失败':'fail'}

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def transform(raw):
    text = raw.decode('utf-8', errors='surrogateescape')
    actions = []
    def bad_bytes(match):
        broken = match[0].encode('utf-8', errors='surrogateescape').hex()
        actions.append({'kind':'invalid_utf8_marked','original_hex':broken,'character_offset':match.start()})
        return '[原文损坏字节:' + broken + ']'
    text = BAD.sub(bad_bytes, text)
    blocks = HEADER.split(text)
    for i, block in enumerate(blocks):
        ident = re.match(r'^## (?:错误记录 )?\[(E[^\]]+)\]', block)
        if not ident:
            continue
        matches = list(FIELD.finditer(block))
        counts = Counter(m[1] for m in matches)
        fields = {m[1]:m for m in matches}
        if any(counts[k] != 1 for k in CORE):
            continue
        if any(k in fields for k in ('trigger','action','result','solution','字段修复')):
            continue
        if not all(fields[k][2].strip() for k in CORE):
            continue
        outcome = STATUS.get(fields['解决方案'][2].strip())
        if not outcome or fields['结果'][2].strip() not in ('未知','unknown'):
            continue
        if [fields[k].start() for k in CORE] != sorted(fields[k].start() for k in CORE):
            continue
        sub = fields['小类']
        newline = sub[3] or '\n'
        edits = [(sub.end(),sub.end(),'- **错误类型**: '+sub[2]+newline)]
        labels = {'错误类型':'触发条件','触发条件':'解决方案','解决方案':'结果','结果':'旧结果（字段错位）'}
        for old,new in labels.items():
            match = fields[old]
            value = outcome if old == '解决方案' else match[2]
            line = '- **'+new+'**: '+value+match[3]
            if old == '结果':
                line += '- **字段修复**: legacy-five-args-v1；原编号、签名与内容保留；还原字段不等于重新验证方案。'+newline
            edits.append((match.start(),match.end(),line))
        new_block = block
        for start,end,replacement in sorted(edits,reverse=True):
            new_block = new_block[:start]+replacement+new_block[end:]
        actions.append({'kind':'five_arg_shift','id':ident[1],
                        'before_sha256':digest(block.encode('utf-8')),
                        'after_sha256':digest(new_block.encode('utf-8'))})
        blocks[i] = new_block
    return ''.join(blocks).encode('utf-8'), actions

def audit(root,backup,report_path,apply=False):
    root = Path(root).resolve()
    report_path = Path(report_path).resolve()
    if apply:
        if not backup:
            raise ValueError('--apply requires --backup-dir')
        backup = Path(backup).resolve()
        if backup.exists():
            raise ValueError('Backup directory must be new')
        backup.mkdir(parents=True)
    report = {'root':str(root),'apply':apply,'time':datetime.now().isoformat(),
              'backup':str(backup) if backup else None,'files':[],'counts':{}}
    totals = Counter()
    for folder in ('memory','experiences'):
        for path in sorted((root/folder).rglob('*.md')):
            if 'backups' in path.relative_to(root).parts:
                continue
            with file_lock(path):
                before = path.read_bytes()
                after,actions = transform(before)
                totals['files_scanned'] += 1
                totals.update(x['kind'] for x in actions)
                if not actions:
                    continue
                entry = {'path':str(path),'before_sha256':digest(before),
                         'after_sha256':digest(after),'actions':actions}
                if apply:
                    dest = backup/path.relative_to(root)
                    atomic_write(dest,before)
                    if digest(dest.read_bytes()) != entry['before_sha256']:
                        raise RuntimeError('Backup read-back mismatch: '+str(dest))
                    atomic_write(path,after)
                    if path.read_bytes() != after:
                        raise RuntimeError('Migration read-back mismatch: '+str(path))
                    entry['backup'] = str(dest)
                report['files'].append(entry)
            report['counts'] = dict(totals)
            atomic_write(report_path,json.dumps(report,ensure_ascii=False,indent=2).encode('utf-8'))
    report['counts'] = dict(totals)
    report['changed_files'] = len(report['files'])
    atomic_write(report_path,json.dumps(report,ensure_ascii=False,indent=2).encode('utf-8'))
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',required=True)
    parser.add_argument('--report',required=True)
    parser.add_argument('--backup-dir')
    parser.add_argument('--apply',action='store_true')
    args = parser.parse_args()
    result = audit(args.root,args.backup_dir,args.report,args.apply)
    print(json.dumps({k:v for k,v in result.items() if k!='files'},ensure_ascii=False))

if __name__ == '__main__':
    main()
