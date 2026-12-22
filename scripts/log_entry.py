#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validated concurrent-safe Markdown writer; old five/six arguments supported."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from store_io import atomic_write, file_lock
WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT') or Path(__file__).resolve().parent.parent).expanduser().resolve()
MEMORY_DIR = WORKSPACE / 'memory'
CATEGORY_MAPPING = {'00':'00-认识论','01':'01-Edge浏览器','02':'02-B站API','03':'03-文件处理','04':'04-剪映','05':'05-微信消息','06':'06-定时任务','07':'07-Python环境','08':'08-Node.js环境','09':'09-动效生成','10':'10-多信源采集','11':'11-Hermes-Kanban','12':'12-NapCatQQ','13':'13-RAGFlow','14':'14-Antigravity协作','99':'99-其他'}
RESULTS = {'success':'success','成功':'success','pass':'success','fail':'fail','failure':'fail','失败':'fail','unknown':'unknown','未知':'unknown'}


def category_name(code):
    if not isinstance(code,str) or not re.fullmatch(r'[\w\-]+',code) or code.startswith('-'):
        raise ValueError('Invalid category: numeric code or safe category name required')
    if code.isdigit() and len(code)<=2:
        code=code.zfill(2)
        return CATEGORY_MAPPING.get(code,f'{code}-其他')
    if re.match(r'^(?:\d{2}|XX)-',code):
        return code
    raise ValueError('Invalid category code')


def checked_target(path):
    path = Path(path)
    memory = MEMORY_DIR.resolve()
    if not memory.is_relative_to(WORKSPACE):
        raise ValueError('Memory directory escapes WORKSPACE_ROOT')
    for candidate in (path, Path(str(path)+'.lock')):
        if not candidate.resolve().is_relative_to(memory):
            raise ValueError('Recording target or lock escapes WORKSPACE_ROOT')
    return path


def get_category_dir(code):
    path=MEMORY_DIR/category_name(code)
    checked_target(path)
    path.mkdir(parents=True,exist_ok=True)
    return path


def error_signature(error_text):
    text=error_text.lower()
    text=re.sub(r'0x[0-9a-f]{4,}','0xHEX',text)
    text=re.sub(r'pid\s+\d+','pid PID',text)
    text=re.sub(r'\d{10,}','TIMESTAMP',text)
    text=re.sub(r'["\'][^"\']*["\']','STR',text)
    text=re.sub(r'\s+',' ',text).strip()
    return hashlib.md5(text.encode('utf-8')).hexdigest()[:12]


def md_value(value):
    return str(value).replace(chr(13)+chr(10),chr(10)).replace(chr(13),chr(10)).replace(chr(10),chr(10)+'  ')


def append_sensual(code,subcategory,error_type,condition,solution,result,signature=None):
    category_name(code)
    if not all(isinstance(x,str) and x.strip() for x in (error_type,condition,solution,result)):
        raise ValueError('error_type, condition, solution and result must be nonempty strings')
    normalized=RESULTS.get(result.strip().lower())
    if normalized is None:
        raise ValueError('result must be success, fail or unknown')
    if subcategory=='自动记录' and solution.strip()=='待处理':
        raise ValueError('Unverified automatic records must not enter the experience library')
    if signature and not re.fullmatch(r'[A-Za-z0-9_\-]{1,128}',signature):
        raise ValueError('Invalid signature')
    sig=signature or error_signature(condition)
    cat_dir=get_category_dir(code)
    target=checked_target(cat_dir/'感性.md')
    with file_lock(target):
        checked_target(target)
        old=target.read_bytes() if target.exists() else f'# {cat_dir.name} - 操作记录\n\n'.encode('utf-8')
        old.decode('utf-8')
        today=datetime.now()
        eid='E'+today.strftime('%Y%m%d%H%M%S%f')+f'{secrets.randbelow(100000000):08d}'
        entry=(f'\n## 错误记录 [{eid}] [sig: {sig}]\n'
               f'- **时间**: {today.isoformat(timespec="seconds")}\n'
               f'- **小类**: {md_value(subcategory or error_type)}\n'
               f'- **错误类型**: {md_value(error_type)}\n'
               f'- **触发条件**: {md_value(condition)}\n'
               f'- **解决方案**: {md_value(solution)}\n'
               f'- **结果**: {normalized}\n')
        atomic_write(target,old+entry.encode('utf-8'))
    return {'error_id':eid,'signature':sig,'file':str(target.relative_to(WORKSPACE)),'path':str(target),'result':normalized,'verified':True,'schema_version':2}


def append_rational(code,title,content_text,error_sig=None,reason='',solution='',trigger=''):
    category_name(code)
    if not all(isinstance(x,str) and x.strip() for x in (title,content_text)):
        raise ValueError('Rational title and content must both be nonempty')
    if error_sig and not re.fullmatch(r'[A-Za-z0-9_\-]{1,128}',error_sig):
        raise ValueError('Invalid signature')
    target=checked_target(get_category_dir(code)/'理性.md')
    entry=(f'\n### {md_value(title)}\n\n'
           f'- **Error Signature**: `{error_sig or "N/A"}`\n'
           f'- **原因**: {md_value(reason)}\n- **触发条件**: {md_value(trigger)}\n'
           f'- **解决方案**: {md_value(solution)}\n'
           f'- **提炼日期**: {datetime.now().date()}\n- **内容**:\n{content_text}\n')
    with file_lock(target):
        old=target.read_text(encoding='utf-8') if target.exists() else f'# {target.parent.name} - 理性规律\n'
        if '## 更新记录' in old:
            index=old.index('## 更新记录')
            value=old[:index]+entry+'\n'+old[index:]
        else:
            value=old.rstrip()+'\n'+entry
        atomic_write(target,value.encode('utf-8'))
    return {'file':str(target.relative_to(WORKSPACE)),'path':str(target),'verified':True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('code',nargs='?')
    parser.add_argument('--component','-c')
    for name in ('subcategory','error-type','condition','solution','result','signature','category','title','content'):
        parser.add_argument('--'+name)
    parser.add_argument('--rational',nargs='?',const='__FLAG__')
    parser.add_argument('--success',action='store_true')
    parser.add_argument('--no-broadcast',action='store_true')
    args,remaining=parser.parse_known_args()
    code=args.component or args.code
    try:
        category_name(code)
        if any(x.startswith('--') for x in remaining):
            raise ValueError('Unknown option; use --condition=VALUE for values starting with --')
        if args.rational is not None and (args.success or args.category=='success'):
            raise ValueError('Conflicting rational/success modes')
        if (args.success or args.category=='success') and args.result is not None and RESULTS.get(args.result.strip().lower())!='success':
            raise ValueError('Success mode conflicts with explicit result')
        if args.rational is not None:
            title=args.title or (args.rational if args.rational!='__FLAG__' else (remaining.pop(0) if remaining else ''))
            content=args.content or ' '.join(remaining)
            result={'mode':'rational',**append_rational(code,title,content,error_sig=args.signature,trigger=args.condition or '',solution=args.solution or '')}
        elif args.success or args.category=='success':
            sub=args.subcategory or (remaining[0] if remaining else '')
            condition=args.condition or (remaining[1] if len(remaining)>1 else '')
            solution=args.solution or (remaining[2] if len(remaining)>2 else '')
            result={'mode':'sensual_success',**append_sensual(code,sub,'成功记录',condition,solution,'success',args.signature)}
        else:
            named=any(x is not None for x in (args.subcategory,args.error_type,args.condition,args.solution,args.result))
            if remaining and named:
                raise ValueError('Do not mix legacy positional values with named record fields')
            if named:
                sub,error,condition,solution,outcome=args.subcategory,args.error_type,args.condition,args.solution,args.result
            elif len(remaining)==4:
                error,condition,solution,outcome=remaining
                sub=error
            elif len(remaining)==5:
                sub,error,condition,solution,outcome=remaining
            else:
                raise ValueError('Expected code + four plugin values, or code + five legacy values')
            result={'mode':'sensual',**append_sensual(code,sub,error,condition,solution,outcome,args.signature)}
    except (ValueError,TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False))
    return not args.no_broadcast


def _auto_broadcast():
    if os.environ.get('EPISTEMOLOGY_BROADCAST')!='1':
        return
    bridge=Path(__file__).resolve().parent/'experience_bridge.py'
    if bridge.exists():
        r=subprocess.run([sys.executable,str(bridge),'sync'],capture_output=True,timeout=15,cwd=str(bridge.parent),env=os.environ.copy(),creationflags=134217728 if sys.platform=='win32' else 0)
        if r.returncode:
            print('[广播] failed: '+r.stderr.decode('utf-8',errors='replace')[:200],file=sys.stderr)


if __name__=='__main__':
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):
            stream.reconfigure(encoding='utf-8',errors='strict')
    if main():
        _auto_broadcast()
