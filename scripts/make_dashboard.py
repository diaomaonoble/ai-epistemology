#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 AI 认识论 v6 可视化仪表盘 HTML"""
import json
from pathlib import Path

SKILL_DIR = Path(os.environ.get('WORKSPACE_ROOT', str(Path(__file__).resolve().parent.parent)))
OUT_FILE = SKILL_DIR / 'experience_dashboard.html'

# 加载数据
graph = json.loads((SKILL_DIR / 'memory' / 'experience_graph.json').read_text(encoding='utf-8'))
vec_idx = json.loads((SKILL_DIR / 'memory' / 'vectors' / 'index.json').read_text(encoding='utf-8'))

nodes = graph.get('nodes', {})
edges = graph.get('edges', [])

sensory = [eid for eid, nd in nodes.items() if nd.get('type') == '感性']
rational = [eid for eid, nd in nodes.items() if nd.get('type') == '理性']
categories = list({nd.get('category', '') for nd in nodes.values()})

# 生成图谱 JSON
graph_json = json.dumps({
    'nodes': [{'id': eid, 'category': nd.get('category', ''), 'type': nd.get('type', '')}
              for eid, nd in nodes.items()],
    'edges': edges,
}, ensure_ascii=False)

# 生成列表
sensory_html = ''.join(
    f'<li><span class="type type-sensory">感性</span>'
    f'<span class="content"><b>{eid}</b></span>'
    f'<span class="conf">{nodes[eid].get("category","")}</span></li>'
    for eid in sensory
)
rational_html = ''.join(
    f'<li><span class="type type-rational">理性</span>'
    f'<span class="content"><b>{eid}</b></span>'
    f'<span class="conf">{nodes[eid].get("category","")}</span></li>'
    for eid in rational
)

html = f'''<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>AI认识论 v6 经验仪表盘</title>
<style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f7fa; padding: 24px; color: #1f2937; }}
.container {{ max-width: 1100px; margin: 0 auto; }}
h1 {{ color: #1a1a2e; margin-bottom: 24px; font-size: 24px; }}
h1 span {{ font-size: 28px; }}
.stats {{ display: flex; gap: 16px; margin-bottom: 28px; }}
.stat-card {{ background: white; padding: 20px 24px; border-radius: 12px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); flex: 1; text-align: center; border-top: 3px solid #4f46e5; }}
.stat-num {{ font-size: 40px; font-weight: 800; color: #4f46e5; }}
.stat-label {{ color: #6b7280; margin-top: 4px; font-size: 13px; }}
.section {{ background: white; padding: 24px; border-radius: 12px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); margin-bottom: 20px; }}
.section h2 {{ color: #1f2937; margin-bottom: 16px; font-size: 16px; font-weight: 600; display: flex; align-items: center; gap: 8px; }}
ul {{ list-style: none; }}
li {{ padding: 12px 0; border-bottom: 1px solid #f3f4f6; display: flex; align-items: center; gap: 12px; }}
li:last-child {{ border-bottom: none; }}
.type {{ font-size: 12px; padding: 3px 10px; border-radius: 20px; font-weight: 600; min-width: 52px; text-align: center; }}
.type-sensory {{ background: #dbeafe; color: #1d4ed8; }}
.type-rational {{ background: #d1fae5; color: #059669; }}
.content {{ flex: 1; font-size: 14px; }}
.conf {{ font-size: 12px; color: #9ca3af; background: #f9fafb; padding: 2px 8px; border-radius: 4px; }}
#graph-wrap {{ background: #fafbfc; border-radius: 10px; height: 420px; position: relative; overflow: hidden; border: 1px solid #e5e7eb; }}
canvas {{ width: 100%; height: 100%; display: block; }}
.legend {{ position: absolute; bottom: 12px; right: 16px; background: rgba(255,255,255,0.9); padding: 8px 12px; border-radius: 6px; font-size: 12px; display: flex; gap: 12px; }}
.legend span {{ display: flex; align-items: center; gap: 4px; }}
.dot {{ width: 10px; height: 10px; border-radius: 50%; }}
.dot-blue {{ background: #3b82f6; }}
.dot-green {{ background: #10b981; }}
.empty {{ text-align: center; color: #9ca3af; padding: 40px; font-size: 14px; }}
.relation-info {{ margin-top: 12px; font-size: 13px; color: #6b7280; }}
.relation-info strong {{ color: #374151; }}
</style>
</head>
<body>
<div class="container">

<h1><span>🧠</span> AI认识论 v6 经验仪表盘</h1>

<div class="stats">
  <div class="stat-card">
    <div class="stat-num">{len(nodes)}</div>
    <div class="stat-label">经验总数</div>
  </div>
  <div class="stat-card">
    <div class="stat-num">{len(edges)}</div>
    <div class="stat-label">关联边数</div>
  </div>
  <div class="stat-card">
    <div class="stat-num">{len(categories)}</div>
    <div class="stat-label">知识分类</div>
  </div>
  <div class="stat-card">
    <div class="stat-num">{len(sensory)}</div>
    <div class="stat-label">感性记录</div>
  </div>
  <div class="stat-card">
    <div class="stat-num">{len(rational)}</div>
    <div class="stat-label">理性规则</div>
  </div>
</div>

<div class="section">
  <h2>📋 感性经验 (认识的起点)</h2>
  {f'<ul>{sensory_html}</ul>' if sensory else '<div class="empty">暂无感性记录</div>'}
  <div class="relation-info">→ 来自实践的初始感知，等待验证与提炼</div>
</div>

<div class="section">
  <h2>📐 理性规则 (认识的升华)</h2>
  {f'<ul>{rational_html}</ul>' if rational else '<div class="empty">暂无理性规则</div>'}
  <div class="relation-info">→ 通过实践检验的规律，可直接指导未来决策</div>
</div>

<div class="section">
  <h2>🕸️ 经验关联图谱</h2>
  <div id="graph-wrap">
    <canvas id="canvas"></canvas>
    <div class="legend">
      <span><span class="dot dot-blue"></span> 感性</span>
      <span><span class="dot dot-green"></span> 理性</span>
    </div>
  </div>
  <div class="relation-info">线条颜色: <strong>蓝=提炼(感性→理性)</strong>，<strong>灰=相似(跨分类关联)</strong></div>
</div>

</div>

<script>
const G = {nodes}, edges: {edges}
const canvas = document.getElementById('canvas');
const ctx = canvas.getContext('2d');

function resize() {{
  canvas.width = canvas.offsetWidth;
  canvas.height = canvas.offsetHeight;
  draw();
}}
window.addEventListener('resize', resize);

// 布局
const pos = {{}};
const nc = G.nodes.length;
if (nc > 0) {{
  const cx = canvas.width / 2, cy = canvas.height / 2;
  const r = Math.min(cx, cy) * 0.72;
  G.nodes.forEach((n, i) => {{
    const a = (i / nc) * Math.PI * 2 - Math.PI / 2;
    pos[n.id] = {{ x: cx + Math.cos(a) * r, y: cy + Math.sin(a) * r }};
  }});
}}

function draw() {{
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  // 画边
  G.edges.forEach(e => {{
    const f = pos[e.from], t = pos[e.to];
    if (!f || !t) return;
    ctx.strokeStyle = e.relation === 'refined_from' ? '#93c5fd' : '#d1d5db';
    ctx.lineWidth = e.relation === 'refined_from' ? 1.5 : 1;
    ctx.beginPath();
    ctx.moveTo(f.x, f.y);
    ctx.lineTo(t.x, t.y);
    ctx.stroke();

    // 箭头
    const mx = (f.x + t.x) / 2, my = (f.y + t.y) / 2;
    ctx.fillStyle = ctx.strokeStyle;
    ctx.font = '11px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(e.relation === 'refined_from' ? '提炼' : '相似', mx, my - 8);
  }});

  // 画节点
  G.nodes.forEach(n => {{
    const p = pos[n.id];
    if (!p) return;
    ctx.fillStyle = n.type === '感性' ? '#3b82f6' : '#10b981';
    ctx.beginPath();
    ctx.arc(p.x, p.y, 14, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = 'white';
    ctx.font = 'bold 10px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const shortId = n.id.length > 10 ? n.id.substring(0, 8) + '..' : n.id;
    ctx.fillText(shortId, p.x, p.y);
  }});
}}

draw();
</script>
</body>
</html>'''

OUT_FILE.write_text(html, encoding='utf-8')
print(f'Done: {OUT_FILE}')
