#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys, io, os, re, json, hashlib, argparse
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

"""
AI认识论 v4 - 三层分类器

升级 v4:
  - 语义分组: 解决同一问题不同文本产生不同签名的问题
  - 两级签名: semantic_signature(防碎片) + exact_signature(高精度)
  - Context tags: 提取平台/方法/模式等上下文标签
"""

WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT', str(Path(__file__).resolve().parent.parent)))
MEMORY_DIR = WORKSPACE / 'memory'

# ══════════════════════════════════════════════════════════════
# v4 语义分组 (semantic groups)
# ══════════════════════════════════════════════════════════════
SEMANTIC_GROUPS = {
    'TIMEOUT':     ['timeout', '超时', 'timed out', 'deadline', 'timed-out'],
    'DISCONNECT':  ['disconnect', 'connection lost', 'connection closed', 'ws closed'],
    'PERMISSION':  ['permission denied', 'access denied', '拒绝访问', 'no permission'],
    'NOTFOUND':    ['not found', '找不到', 'missing', '不存在', 'no such file'],
    'RATE_LIMIT':  ['rate limit', '429', '限流', 'too many request'],
    'AUTH':        ['401', 'unauthorized', 'token invalid', 'auth failed'],
    'ENCODING':    ['encoding', 'gbk', 'utf-8', '乱码', 'bom', 'decode error'],
    'PARSE':       ['parse', 'json', 'decode', 'syntax', '语法'],
    'API_ERROR':    ['412', '500', '400', 'server error', 'precondition failed'],
    'CONN_ERR':    ['connection refused', 'connect error', 'etimedout'],
    'UNKNOWN':      [],
}

# ══════════════════════════════════════════════════════════════
# v4 Context Tags 提取
# ══════════════════════════════════════════════════════════════
CONTEXT_PATTERNS = {
    'platform': [
        (r'windows', 'windows'),
        (r'linux', 'linux'),
        (r'macos|darwin', 'macos'),
    ],
    'method': [
        (r'cdp|devtools', 'cdp'),
        (r'playwright', 'playwright'),
        (r'api|http', 'api'),
        (r'exec|powershell|cmd', 'exec'),
    ],
    'mode': [
        (r'headless=false', 'headless=false'),
        (r'headless', 'headless'),
    ],
}

def extract_context_tags(text):
    tags = {}
    for tag_name, patterns in CONTEXT_PATTERNS.items():
        for pattern, value in patterns:
            if re.search(pattern, text, re.I):
                tags[tag_name] = value
                break
    return tags

def extract_semantic_group(text):
    text_lower = text.lower()
    for group_id, keywords in SEMANTIC_GROUPS.items():
        for kw in keywords:
            if kw in text_lower:
                return group_id
    return 'UNKNOWN'

def normalize_for_hash(text):
    text = re.sub(r'0x[0-9a-f]{4,}', 'HEX', text.lower())
    text = re.sub(r'\d{10,}', 'TS', text)
    text = re.sub(r'["\'][^"\']{30,}["\']', 'STRLONG', text)
    text = re.sub(r'["\'][^"\']*["\']', 'STR', text)
    text = re.sub(r'\d+\.\d+\.\d+\.\d+', 'IP', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def semantic_signature(component, group_id, text):
    normalized = normalize_for_hash(text)
    short_hash = hashlib.md5(normalized.encode('utf-8')).hexdigest()[:4]
    return f"{component}_{group_id}_{short_hash}"

def exact_signature(component, group_id, text):
    # 不过滤数字/关键词，获取原始hash
    normalized = re.sub(r'\s+', ' ', text.lower()).strip()
    short_hash = hashlib.md5(normalized.encode('utf-8')).hexdigest()[:4]
    return f"{component}_{group_id}_{short_hash}"

# ══════════════════════════════════════════════════════════════
# Component Map
# ══════════════════════════════════════════════════════════════
COMPONENT_MAP = [
    (['edge', 'msedge', 'cdp', 'devtools', 'playwright', 'websocket'], '01', 'EDGE'),
    (['bilibili', 'bvid', 'api.bilibili'], '02', 'API'),
    (['excel', 'xlsx', 'csv', 'encoding', 'gbk'], '03', 'FS'),
    (['jianying', 'jianYing', 'capcut', '剪映'], '04', 'BROWSER'),
    (['wechat', 'openclaw-weixin', 'wx', '企微', 'message'], '05', 'WX'),
    (['cron', 'schedule', '定时', '提醒'], '06', 'CRON'),
    (['python', 'pip', 'module', 'import'], '07', 'PY'),
    (['node', 'npm', 'npx'], '08', 'NODE'),
    (['gsap', 'ffmpeg', 'video', '动效'], '09', 'MEDIA'),
]

def rule_match(text):
    text_lower = text.lower()
    for kws, cat, comp in COMPONENT_MAP:
        for kw in kws:
            if kw in text_lower:
                return cat, comp, 0.90
    return '99', 'SYS', 0.0

def semantic_match(text):
    COMPONENT_DESC = {
        '01': ['浏览器控制', 'CDP连接', 'WebSocket'],
        '02': ['视频API', '评论抓取', 'BV号'],
        '07': ['模块导入', 'pip安装', '编码'],
    }
    text_lower = text.lower()
    for cat_id, descs in COMPONENT_DESC.items():
        score = sum(1 for d in descs if d.lower() in text_lower)
        if score > 0:
            comp = next((c for kws, c, _ in COMPONENT_MAP if c == cat_id), cat_id)
            return cat_id, comp, min(score / 3.0, 0.75)
    return None, None, 0.0

def classify(error_text, hint=None):
    cat_id, comp, conf1 = rule_match(error_text)
    group_id = extract_semantic_group(error_text)
    sem_sig = semantic_signature(comp, group_id, error_text)
    exa_sig = exact_signature(comp, group_id, error_text)
    ctx_tags = extract_context_tags(error_text)

    result = {
        'semantic_signature': sem_sig,
        'exact_signature': exa_sig,
        'semantic_group': group_id,
        'component': comp,
        'context_tags': ctx_tags,
        'confidence': conf1,
    }

    if hint:
        result['hint'] = hint.zfill(2)
        result['confidence'] = 1.0

    return result

def main():
    if len(sys.argv) < 2:
        print("用法: classify_error.py <错误描述> [大类提示]")
        print("示例: classify_error.py 'CDP connection timeout'")
        print("      classify_error.py 'ModuleNotFoundError: requests' 07")
        sys.exit(1)

    error_text = sys.argv[1]
    hint = sys.argv[2] if len(sys.argv) > 2 else None

    r = classify(error_text, hint)
    print(f"语义签名: {r['semantic_signature']}  (防碎片分组)")
    print(f"精确签名: {r['exact_signature']}  (高精度)")
    print(f"语义分组: {r['semantic_group']}")
    print(f"组件: {r['component']}")
    print(f"上下文标签: {r['context_tags'] or '无'}")
    print(f"置信度: {r['confidence']:.2f}")

if __name__ == '__main__':
    main()
