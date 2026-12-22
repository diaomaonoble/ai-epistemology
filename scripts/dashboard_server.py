#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
交互式经验仪表盘后端服务器
提供 HTML 页面 + REST API (增删改查)

用法:
  python dashboard_server.py          # 默认 8080
  python dashboard_server.py 9090     # 自定义端口
"""
import json
import sys
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import shutil
from datetime import datetime

SKILL_DIR = Path(__file__).parent.parent
MEMORY_DIR = SKILL_DIR / 'memory'
GRAPH_FILE = MEMORY_DIR / 'experience_graph.json'
VECTOR_INDEX = MEMORY_DIR / 'vectors' / 'index.json'
EXPERIENCES_DIR = SKILL_DIR / 'experiences'
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8080


def load_graph():
    if GRAPH_FILE.exists():
        return json.loads(GRAPH_FILE.read_text(encoding='utf-8'))
    return {'nodes': {}, 'edges': []}


def save_graph(data):
    GRAPH_FILE.parent.mkdir(parents=True, exist_ok=True)
    # backup
    backup = GRAPH_FILE.with_suffix('.json.bak')
    if GRAPH_FILE.exists():
        shutil.copy2(GRAPH_FILE, backup)
    GRAPH_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


# ===== API handlers =====

def api_stats():
    g = load_graph()
    nodes = g.get('nodes', {})
    sensory = sum(1 for n in nodes.values() if n.get('type') == '感性')
    rational = sum(1 for n in nodes.values() if n.get('type') == '理性')
    cats = set(n.get('category', '') for n in nodes.values())
    return {'total': len(nodes), 'edges': len(g.get('edges', [])),
            'categories': len(cats), 'sensory': sensory, 'rational': rational}


def api_list():
    g = load_graph()
    nodes = g.get('nodes', {})
    result = []
    for eid, nd in nodes.items():
        # 尝试读 MD 内容
        cat = nd.get('category', '')
        typ = nd.get('type', '')
        content = ''
        if cat and typ:
            md_path = EXPERIENCES_DIR / cat / f'{typ}.md'
            if md_path.exists():
                text = md_path.read_text(encoding='utf-8')
                # 找对应条目的内容
                for block in text.split('\n\n'):
                    if eid in block:
                        content = block.strip()
                        break
        result.append({
            'id': eid,
            'type': nd.get('type', ''),
            'category': cat,
            'title': nd.get('title', ''),
            'signature': nd.get('signature', ''),
            'confidence': nd.get('confidence', 0),
            'conditions': nd.get('conditions', {}),
            'content': content,
            'added': nd.get('added', ''),
        })
    return result


def api_get(eid):
    g = load_graph()
    nd = g.get('nodes', {}).get(eid)
    if not nd:
        return None
    cat = nd.get('category', '')
    typ = nd.get('type', '')
    content = ''
    if cat and typ:
        md_path = EXPERIENCES_DIR / cat / f'{typ}.md'
        if md_path.exists():
            text = md_path.read_text(encoding='utf-8')
            for block in text.split('\n\n'):
                if eid in block:
                    content = block.strip()
                    break
    return {
        'id': eid,
        'type': typ,
        'category': cat,
        'title': nd.get('title', ''),
        'signature': nd.get('signature', ''),
        'confidence': nd.get('confidence', 0),
        'conditions': nd.get('conditions', {}),
        'content': content,
        'added': nd.get('added', ''),
    }


def api_update(eid, body):
    g = load_graph()
    if eid not in g.get('nodes', {}):
        return None
    nd = g['nodes'][eid]
    # 更新字段
    for key in ('title', 'signature', 'confidence', 'conditions', 'category', 'type'):
        if key in body:
            nd[key] = body[key]

    # 也写回 MD 文件
    cat = nd.get('category', '')
    typ = nd.get('type', '')
    new_content = body.get('content', '')
    if cat and typ and new_content:
        md_path = EXPERIENCES_DIR / cat / f'{typ}.md'
        if md_path.exists():
            text = md_path.read_text(encoding='utf-8')
            # 替换对应条目
            blocks = text.split('\n\n')
            new_blocks = []
            replaced = False
            for block in blocks:
                if eid in block:
                    new_blocks.append(new_content)
                    replaced = True
                else:
                    new_blocks.append(block)
            if replaced:
                md_path.write_text('\n\n'.join(new_blocks), encoding='utf-8')

    save_graph(g)
    return api_get(eid)


def api_delete(eid):
    g = load_graph()
    if eid not in g.get('nodes', {}):
        return None
    nd = g['nodes'].pop(eid)
    # 关联边也删
    g['edges'] = [e for e in g.get('edges', []) if e.get('source') != eid and e.get('target') != eid]
    save_graph(g)
    return {'deleted': eid, 'type': nd.get('type'), 'category': nd.get('category')}


def api_create(body):
    g = load_graph()
    eid = body.get('id', '')
    if not eid:
        return {'error': 'id required'}
    if eid in g.get('nodes', {}):
        return {'error': 'already exists'}
    cat = body.get('category', '')
    typ = body.get('type', '感性')
    nd = {
        'exp_id': eid,
        'category': cat,
        'type': typ,
        'signature': body.get('signature', eid),
        'title': body.get('title', ''),
        'confidence': body.get('confidence', 0),
        'conditions': body.get('conditions', {}),
        'added': datetime.now().isoformat()
    }
    g.setdefault('nodes', {})[eid] = nd

    # 写到 MD 文件
    content = body.get('content', '')
    if cat and typ and content:
        md_path = EXPERIENCES_DIR / cat / f'{typ}.md'
        md_path.parent.mkdir(parents=True, exist_ok=True)
        existing = md_path.read_text(encoding='utf-8') if md_path.exists() else ''
        md_path.write_text(existing + '\n\n' + content, encoding='utf-8')

    save_graph(g)
    return api_get(eid)


def api_graph():
    g = load_graph()
    return g


def api_search(q):
    """简单关键词搜索"""
    g = load_graph()
    results = []
    for eid, nd in g.get('nodes', {}).items():
        text = f"{eid} {nd.get('title','')} {nd.get('signature','')} {nd.get('category','')}"
        if q.lower() in text.lower():
            results.append(api_get(eid))
    return results


# ===== HTTP Server =====

class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SKILL_DIR), **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET,POST,PUT,DELETE,OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type,Authorization')
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def _json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False, indent=2)
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.end_headers()
        self.wfile.write(body.encode('utf-8'))

    def _read_body(self):
        length = int(self.headers.get('Content-Length', 0))
        if length > 0:
            raw = self.rfile.read(length)
            return json.loads(raw.decode('utf-8'))
        return {}

    def do_GET(self):
        path = urlparse(self.path).path
        qs = parse_qs(urlparse(self.path).query)

        if path == '/api/stats':
            return self._json(api_stats())
        elif path == '/api/experiences':
            q = qs.get('q', [None])[0]
            if q:
                return self._json(api_search(q))
            return self._json(api_list())
        elif path.startswith('/api/experiences/'):
            eid = path.split('/api/experiences/')[1]
            data = api_get(eid)
            if data is None:
                return self._json({'error': 'not found'}, 404)
            return self._json(data)
        elif path == '/api/graph':
            return self._json(api_graph())
        else:
            super().do_GET()

    def do_POST(self):
        if self.path == '/api/experiences':
            body = self._read_body()
            result = api_create(body)
            if 'error' in result:
                return self._json(result, 400)
            return self._json(result, 201)
        return self._json({'error': 'not found'}, 404)

    def do_PUT(self):
        path = urlparse(self.path).path
        if path.startswith('/api/experiences/'):
            eid = path.split('/api/experiences/')[1]
            body = self._read_body()
            result = api_update(eid, body)
            if result is None:
                return self._json({'error': 'not found'}, 404)
            return self._json(result)
        return self._json({'error': 'not found'}, 404)

    def do_DELETE(self):
        path = urlparse(self.path).path
        if path.startswith('/api/experiences/'):
            eid = path.split('/api/experiences/')[1]
            result = api_delete(eid)
            if result is None:
                return self._json({'error': 'not found'}, 404)
            return self._json(result)
        return self._json({'error': 'not found'}, 404)


if __name__ == '__main__':
    bind_host = os.environ.get("EPISTEMOLOGY_BIND_HOST", "127.0.0.1")
    server = HTTPServer((bind_host, PORT), DashboardHandler)
    print(f'仪表盘服务已启动: http://127.0.0.1:{PORT}')
    print(f'  页面: http://127.0.0.1:{PORT}/experience_dashboard.html')
    print(f'  API:  http://127.0.0.1:{PORT}/api/stats')
    print(f'按 Ctrl+C 停止')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n已停止')
        server.shutdown()