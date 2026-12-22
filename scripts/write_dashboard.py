#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成交互式经验仪表盘 HTML（项目进度版）"""
from pathlib import Path
SKILL_DIR = Path(__file__).parent.parent
OUT = SKILL_DIR / 'experience_dashboard.html'

html = r"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>AI认识论 v6 控制中心</title>
<style>
:root{--b:#3b82f6;--g:#10b981;--r:#ef4444;--y:#f59e0b;--gray:#6b7280;--bg:#f5f7fa;--p:#8b5cf6}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:var(--bg);color:#1f2937;min-height:100vh}
.header{background:linear-gradient(135deg,#1e1b4b 0%,#312e81 100%);color:white;padding:16px 32px;display:flex;align-items:center;justify-content:space-between}
.header h1{font-size:20px;font-weight:700}
.header p{font-size:12px;opacity:0.7;margin-top:2px}
.tabs{display:flex;gap:4px}
.tab{padding:8px 18px;border-radius:8px;font-size:13px;cursor:pointer;color:rgba(255,255,255,0.7);transition:all .15s;border:none;background:none;font-weight:500}
.tab:hover{background:rgba(255,255,255,.1);color:white}
.tab.active{background:rgba(255,255,255,.18);color:white;font-weight:600}
.container{max-width:1300px;margin:0 auto;padding:20px}
.page{display:none}
.page.active{display:block}
.stats{display:flex;gap:14px;margin-bottom:24px}
.stat-card{background:white;padding:16px 20px;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.06);flex:1;text-align:center}
.stat-num{font-size:30px;font-weight:800;color:var(--b)}
.stat-label{color:var(--gray);font-size:12px;margin-top:2px}
.row{display:flex;gap:20px}
.col-left{flex:1;min-width:0}
.col-right{width:380px}
.section{background:white;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.06);margin-bottom:16px;overflow:hidden}
.section-header{padding:12px 20px;border-bottom:1px solid #e5e7eb;display:flex;justify-content:space-between;align-items:center}
.section-header h2{font-size:15px;font-weight:600}
.btn{padding:6px 14px;border-radius:6px;border:none;font-size:12px;cursor:pointer;font-weight:500;transition:all .15s}
.btn-primary{background:var(--b);color:white}.btn-primary:hover{background:#2563eb}
.btn-danger{background:#fef2f2;color:var(--r);border:1px solid #fecaca}.btn-danger:hover{background:#fee2e2}
.btn-sm{padding:4px 10px;font-size:11px}
.exp-list{max-height:260px;overflow-y:auto}
.exp-item{padding:10px 20px;border-bottom:1px solid #f3f4f6;cursor:pointer;display:flex;align-items:center;gap:10px;transition:background .1s}
.exp-item:hover{background:#f9fafb}
.exp-item.active{background:#eff6ff;border-left:3px solid var(--b)}
.badge{font-size:11px;padding:2px 8px;border-radius:12px;font-weight:600;min-width:36px;text-align:center}
.badge-s{background:#dbeafe;color:#1d4ed8}.badge-r{background:#d1fae5;color:#059669}
.exp-id{font-size:13px;font-weight:600;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.exp-cat{font-size:11px;color:var(--gray)}
.detail-panel{padding:20px}
#graph-wrap{position:relative;height:360px;background:#fafbfc}
canvas{display:block;width:100%;height:100%}
.progress-overview{display:flex;gap:16px;margin-bottom:24px}
.progress-card{background:white;border-radius:10px;padding:20px;box-shadow:0 1px 4px rgba(0,0,0,.06);flex:1}
.progress-card h3{font-size:13px;color:var(--gray);margin-bottom:8px}
.progress-bar{height:8px;background:#e5e7eb;border-radius:4px;overflow:hidden;margin:8px 0}
.progress-fill{height:100%;border-radius:4px;transition:width .5s}
.pb-blue{background:var(--b)}.pb-green{background:var(--g)}.pb-purple{background:var(--p)}
.next-action{background:white;border-radius:10px;padding:20px;box-shadow:0 1px 4px rgba(0,0,0,.06);margin-bottom:24px;border-left:4px solid var(--y)}
.next-action h3{font-size:15px;color:#92400e}
.next-action p{font-size:13px;color:#78350f;margin-top:6px}
.directions-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:14px}
.dir-card{background:white;border-radius:10px;padding:18px 20px;box-shadow:0 1px 4px rgba(0,0,0,.06);border-top:3px solid #e5e7eb;position:relative}
.dir-card.done{border-top-color:var(--g)}.dir-card.wip{border-top-color:var(--y)}.dir-card.todo{border-top-color:#e5e7eb}
.dir-card .status-icon{position:absolute;top:14px;right:16px;font-size:18px}
.dir-card h4{font-size:14px;font-weight:600;margin-bottom:4px}
.dir-card .plain{font-size:12px;color:var(--gray);margin-bottom:8px;line-height:1.5}
.dir-card .tech{font-size:11px;color:#9ca3af;font-family:monospace;margin-bottom:8px}
.dir-card .next-step{font-size:12px;color:#374151;background:#f9fafb;padding:8px 10px;border-radius:6px;margin-top:8px}
.priority{font-size:10px;padding:2px 6px;border-radius:4px;font-weight:600;display:inline-block;margin-bottom:6px}
.p0{background:#dbeafe;color:#1e40af}.p1{background:#fef3c7;color:#92400e}.p2{background:#ede9fe;color:#5b21b6}.p3{background:#f3f4f6;color:#374151}
.detail-field{margin-bottom:12px}
.detail-field label{display:block;font-size:12px;color:var(--gray);margin-bottom:4px;font-weight:500}
.detail-field input,.detail-field textarea,.detail-field select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;font-size:13px;font-family:inherit}
.detail-field textarea{min-height:100px;resize:vertical;font-family:monospace;font-size:12px}
.detail-actions{display:flex;gap:8px;margin-top:16px}
.search-bar{display:flex;gap:8px;margin-bottom:16px}
.search-bar input{flex:1;padding:10px 14px;border:1px solid #d1d5db;border-radius:8px;font-size:14px}
.search-bar input:focus{outline:none;border-color:var(--b);box-shadow:0 0 0 3px rgba(59,130,246,.1)}
.modal-overlay{display:none;position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,.4);z-index:100;justify-content:center;align-items:center}
.modal-overlay.show{display:flex}
.modal{background:white;border-radius:12px;padding:24px;width:440px;max-height:80vh;overflow-y:auto}
.modal h3{margin-bottom:16px}
.toast{position:fixed;top:20px;right:20px;padding:12px 20px;border-radius:8px;color:white;font-size:13px;font-weight:500;z-index:200;display:none}
.toast.show{display:block;animation:fadeIn .3s}
.toast-success{background:var(--g)}.toast-error{background:var(--r)}
@keyframes fadeIn{from{opacity:0;transform:translateY(-10px)}to{opacity:1;transform:none}}
.empty{text-align:center;color:#9ca3af;padding:30px;font-size:13px}
</style>
</head>
<body>
<div class="header">
  <div>
    <h1>AI认识论 v6 控制中心</h1>
    <p>感性->理性的认识螺旋 | 可审查 | 可编辑 | 可交互 | 进度可视化</p>
  </div>
  <div class="tabs">
    <button class="tab active" id="tab-manage" onclick="showPage('manage')">经验管理</button>
    <button class="tab" id="tab-progress" onclick="showPage('progress')">项目进度</button>
  </div>
</div>
<div class="container">
  <div class="page active" id="page-manage">
    <div class="stats" id="stats"></div>
    <div class="search-bar">
      <input type="text" id="search-input" placeholder="搜索经验...">
      <button class="btn btn-primary" onclick="doSearch()">搜索</button>
    </div>
    <div class="row">
      <div class="col-left">
        <div class="section">
          <div class="section-header"><h2>感性经验</h2><span id="sensory-count" style="font-size:12px;color:#9ca3af"></span></div>
          <div class="exp-list" id="sensory-list"></div>
        </div>
        <div class="section">
          <div class="section-header"><h2>理性规则</h2><span id="rational-count" style="font-size:12px;color:#9ca3af"></span></div>
          <div class="exp-list" id="rational-list"></div>
        </div>
        <div class="section">
          <div class="section-header"><h2>经验关联图谱</h2></div>
          <div id="graph-wrap"><canvas id="canvas"></canvas></div>
        </div>
      </div>
      <div class="col-right">
        <div class="section">
          <div class="section-header"><h2>经验详情</h2></div>
          <div class="detail-panel" id="detail-panel"><div class="empty">点击左侧经验查看/编辑</div></div>
        </div>
        <div class="section" style="padding:16px 20px">
          <button class="btn btn-primary" onclick="showAddModal()" style="width:100%">+ 添加新经验</button>
        </div>
      </div>
    </div>
  </div>
  <div class="page" id="page-progress">
    <div class="progress-overview">
      <div class="progress-card">
        <h3>总进度</h3>
        <div class="stat-num" id="total-pct" style="color:#1f2937;font-size:28px">-</div>
        <div class="progress-bar"><div class="progress-fill pb-blue" id="total-bar" style="width:0%"></div></div>
        <div style="font-size:12px;color:#9ca3af">9个方向累计</div>
      </div>
      <div class="progress-card">
        <h3>P0阶段（基础设施）</h3>
        <div class="stat-num" id="p0-pct" style="color:#1f2937;font-size:28px">-</div>
        <div class="progress-bar"><div class="progress-fill pb-green" id="p0-bar" style="width:0%"></div></div>
        <div style="font-size:12px;color:#9ca3af">方向6,1,7</div>
      </div>
      <div class="progress-card">
        <h3>已完成</h3>
        <div class="stat-num" id="done-count" style="color:var(--g)">-</div>
        <div id="done-list" style="font-size:12px;color:#9ca3af;margin-top:8px"></div>
      </div>
    </div>
    <div class="next-action">
      <h3>>> 推荐下一步</h3>
      <p id="next-suggestion">分析中...</p>
      <button class="btn btn-primary btn-sm" onclick="copyNextPrompt()" style="margin-top:10px">复制提示词给AI</button>
    </div>
    <div style="font-size:14px;font-weight:600;color:#374151;margin-bottom:12px">9个优化方向全景</div>
    <div class="directions-grid" id="directions-grid"></div>
  </div>
</div>
<div class="toast" id="toast"></div>
<div class="modal-overlay" id="add-modal">
  <div class="modal">
    <h3>+ 添加新经验</h3>
    <div class="detail-field"><label>经验ID</label><input id="add-id" placeholder="如: EDGE_NEW_001"></div>
    <div class="detail-field"><label>类型</label><select id="add-type"><option value="感性">感性</option><option value="理性">理性</option></select></div>
    <div class="detail-field"><label>分类</label><input id="add-category" placeholder="如: 01-Edge浏览器"></div>
    <div class="detail-field"><label>标题</label><input id="add-title" placeholder="简要描述"></div>
    <div class="detail-field"><label>内容(Markdown)</label><textarea id="add-content" placeholder="## [ID] 标题&#10;条件: ...&#10;方案: ..."></textarea></div>
    <div style="display:flex;gap:8px;margin-top:16px">
      <button class="btn btn-primary" onclick="doAdd()">确认添加</button>
      <button class="btn" onclick="hideAddModal()" style="background:#f3f4f6">取消</button>
    </div>
  </div>
</div>
<script>
const DIRS=[
  {id:1,name:'多路融合检索',plain:'四路（向量+签名+图谱+上下文）召回，加权融合重排，解决匹配不准',tech:'unified_search.py',priority:'P0',status:'done',pct:90,next:'完善搜索结果可解释输出（每条为什么匹配）'},
  {id:6,name:'混合存储架构',plain:'MD(人类可读)+向量(语义检索)+图谱(关系推理)三体合一',tech:'vector_store.py+graph_store.py',priority:'P0',status:'done',pct:100,next:'补充向量增量更新'},
  {id:7,name:'检索可解释性',plain:'告诉你为什么匹配这条经验，信心度多少，人类可审查',tech:'unified_search.py explanation字段',priority:'P0',status:'wip',pct:60,next:'在仪表盘展示每条结果的匹配路径和得分'},
  {id:4,name:'五级成熟度管道',plain:'感性->假设->理性->规律->真理，经验5个成熟阶段',tech:'SKILL_v6.md成熟度字段',priority:'P1',status:'todo',pct:0,next:'设计成熟度字段+过渡条件'},
  {id:3,name:'深度条件结构',plain:'条件结构化(platform=bilibili AND headless=true)',tech:'conditions JSON Schema',priority:'P1',status:'todo',pct:0,next:'设计条件DSL+修改图谱边条件匹配'},
  {id:5,name:'溯源与引用链',plain:'每条理性规则能追溯到哪条感性经验提炼',tech:'graph edges+UI溯源面板',priority:'P1',status:'todo',pct:0,next:'在图谱中标记提炼边+详情页展示'},
  {id:2,name:'语义经验图谱',plain:'理解Edge超时和浏览器无法打开是同类问题',tech:'embedding相似度+聚类',priority:'P2',status:'todo',pct:0,next:'基于向量对经验自动聚类+标签生成'},
  {id:8,name:'主动经验发现',plain:'AI主动发现"最近三次超时，要记录吗？"',tech:'pattern detector+用户确认',priority:'P2',status:'todo',pct:0,next:'设计触发条件+确认对话框'},
  {id:9,name:'加强实践论特色',plain:'更强调实践->认识->再实践循环',tech:'maturity pipeline+验证记录',priority:'P3',status:'todo',pct:0,next:'在经验详情页添加验证历史面板'},
];
let allEx=[],selId=null,graphData=null,nodePos={},canvasEl,ctx;
function showPage(n){document.querySelectorAll('.page').forEach(p=>p.classList.remove('active'));document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));document.getElementById('page-'+n).classList.add('active');document.getElementById('tab-'+n).classList.add('active');if(n==='progress')renderProgress();}
async function api(u,o={}){const r=await fetch(u,{headers:{'Content-Type':'application/json'},...o});return r.json();}
async function loadData(){const[s,ex,g]=await Promise.all([api('/api/stats'),api('/api/experiences'),api('/api/graph')]);renderStats(s);renderExperiences(ex);renderGraph(g);}
function renderStats(s){document.getElementById('stats').innerHTML=[['经验总数',s.total],['关联边',s.edges],['分类',s.categories],['感性',s.sensory],['理性',s.rational]].map(([l,v])=>`<div class="stat-card"><div class="stat-num">${v}</div><div class="stat-label">${l}</div></div>`).join('');}
function renderExperiences(list){allEx=list;const s=list.filter(e=>e.type==='感性'),r=list.filter(e=>e.type==='理性');document.getElementById('sensory-count').textContent=s.length+'条';document.getElementById('rational-count').textContent=r.length+'条';document.getElementById('sensory-list').innerHTML=s.length?s.map(e=>expItem(e)).join(''):'<div class=empty>暂无</div>';document.getElementById('rational-list').innerHTML=r.length?r.map(e=>expItem(e)).join(''):'<div class=empty>暂无</div>';}
function expItem(e){return `<div class="exp-item ${selId===e.id?'active':''}" onclick="selectExp('${e.id}')"><span class="badge ${e.type==='感性'?'badge-s':'badge-r'}">${e.type}</span><span class="exp-id" title="${e.title||e.id}">${e.title||e.id}</span><span class="exp-cat">${e.category}</span></div>`;}
async function selectExp(id){selId=id;const d=await api('/api/experiences/'+encodeURIComponent(id));renderDetail(d);renderExperiences(allEx);highlightNode(id);}
function renderDetail(e){if(!e||e.error){document.getElementById('detail-panel').innerHTML='<div class=empty>未找到</div>';return;}const cs=e.conditions&&Object.keys(e.conditions).length?Object.entries(e.conditions).map(([k,v])=>k+': '+v).join('\n'):'(无)';document.getElementById('detail-panel').innerHTML=`<h3>${e.id}</h3><div class="detail-field"><label>类型</label><input id="det-type" value="${e.type||''}" readonly></div><div class="detail-field"><label>分类</label><input id="det-cat" value="${e.category||''}"></div><div class="detail-field"><label>标题</label><input id="det-title" value="${e.title||''}"></div><div class="detail-field"><label>签名</label><input id="det-sig" value="${e.signature||''}"></div><div class="detail-field"><label>置信度</label><input id="det-conf" type="number" step="0.01" value="${e.confidence||0}"></div><div class="detail-field"><label>条件</label><textarea id="det-cond" rows="3">${cs}</textarea></div><div class="detail-field"><label>内容</label><textarea id="det-content" rows="8">${e.content||''}</textarea></div><div class="detail-actions"><button class="btn btn-primary" onclick="doSave('${e.id}')">保存修改</button><button class="btn btn-danger" onclick="doDelete('${e.id}')">删除</button></div>`;}
async function doSave(id){const ct=document.getElementById('det-cond').value.trim();let cond={};ct.split('\n').forEach(l=>{const[k,...v]=l.split(':');if(k&&v.length)cond[k.trim()]=v.join(':').trim();});const body={category:document.getElementById('det-cat').value,title:document.getElementById('det-title').value,signature:document.getElementById('det-sig').value,confidence:parseFloat(document.getElementById('det-conf').value)||0,conditions:cond,content:document.getElementById('det-content').value};const res=await api('/api/experiences/'+encodeURIComponent(id),{method:'PUT',body:JSON.stringify(body)});if(res.error)return toast(res.error,'error');toast('已保存','success');loadData();}
async function doDelete(id){if(!confirm('确认删除'+id+'？'))return;const res=await api('/api/experiences/'+encodeURIComponent(id),{method:'DELETE'});if(res.error)return toast(res.error,'error');toast('已删除','success');selId=null;document.getElementById('detail-panel').innerHTML='<div class=empty>点击左侧经验</div>';loadData();}
function showAddModal(){document.getElementById('add-modal').classList.add('show');}
function hideAddModal(){document.getElementById('add-modal').classList.remove('show');}
async function doAdd(){const body={id:document.getElementById('add-id').value.trim(),type:document.getElementById('add-type').value,category:document.getElementById('add-category').value.trim(),title:document.getElementById('add-title').value.trim(),signature:document.getElementById('add-id').value.trim(),content:document.getElementById('add-content').value.trim()};if(!body.id)return toast('ID不能为空','error');const res=await api('/api/experiences',{method:'POST',body:JSON.stringify(body)});if(res.error)return toast(res.error,'error');toast('已添加','success');hideAddModal();loadData();}
async function doSearch(){const q=document.getElementById('search-input').value.trim();const results=q?await api('/api/experiences?q='+encodeURIComponent(q)):await api('/api/experiences');renderExperiences(results);}
function toast(m,t='success'){const el=document.getElementById('toast');el.textContent=m;el.className='toast show toast-'+t;setTimeout(()=>el.className='toast',2500);}
function renderGraph(g){graphData=g;canvasEl=document.getElementById('canvas');ctx=canvasEl.getContext('2d');resizeCanvas();window.addEventListener('resize',resizeCanvas);canvasEl.addEventListener('click',onCanvasClick);}
function resizeCanvas(){const w=document.getElementById('graph-wrap');canvasEl.width=w.offsetWidth;canvasEl.height=w.offsetHeight;layoutNodes();drawGraph();}
function layoutNodes(){if(!graphData||!graphData.nodes)return;const n=Object.entries(graphData.nodes);if(!n.length)return;const cx=canvasEl.width/2,cy=canvasEl.height/2,r=Math.min(cx,cy)*.65;nodePos={};n.forEach(([eid],i)=>{const a=(i/n.length)*Math.PI*2-Math.PI/2;nodePos[eid]={x:cx+Math.cos(a)*r,y:cy+Math.sin(a)*r};});}
function drawGraph(hl=null){if(!ctx||!graphData)return;ctx.clearRect(0,0,canvasEl.width,canvasEl.height);(graphData.edges||[]).forEach(e=>{const f=nodePos[e.source],t=nodePos[e.target];if(!f||!t)return;const ih=hl&&(e.source===hl||e.target===hl);ctx.strokeStyle=ih?'#3b82f6':(e.relation==='refined_from'?'#93c5fd':'#d1d5db');ctx.lineWidth=ih?2:1;ctx.beginPath();ctx.moveTo(f.x,f.y);ctx.lineTo(t.x,t.y);ctx.stroke();});Object.entries(nodePos).forEach(([eid,p])=>{const nd=(graphData.nodes||{})[eid];if(!nd)return;const ia=eid===hl;ctx.fillStyle=nd.type==='感性'?'#3b82f6':'#10b981';ctx.beginPath();ctx.arc(p.x,p.y,ia?18:14,0,Math.PI*2);ctx.fill();ctx.fillStyle='white';ctx.font=(ia?'bold ':'')+'9px sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(eid.length>10?eid.substring(0,8)+'..':eid,p.x,p.y);});}
function highlightNode(id){drawGraph(id);}
function onCanvasClick(ev){const r=canvasEl.getBoundingClientRect(),mx=ev.clientX-r.left,my=ev.clientY-r.top;for(const[eid,p]of Object.entries(nodePos)){const dx=mx-p.x,dy=my-p.y;if(dx*dx+dy*dy<400)return selectExp(eid);}}
function renderProgress(){const done=DIRS.filter(d=>d.status==='done');const total=Math.round(DIRS.reduce((s,d)=>s+d.pct,0)/DIRS.length);const p0=Math.round(DIRS.filter(d=>d.priority==='P0').reduce((s,d)=>s+d.pct,0)/DIRS.filter(d=>d.priority==='P0').length)||0;document.getElementById('total-pct').textContent=total+'%';document.getElementById('total-bar').style.width=total+'%';document.getElementById('p0-pct').textContent=p0+'%';document.getElementById('p0-bar').style.width=p0+'%';document.getElementById('done-count').textContent=done.length+'/'+DIRS.length;document.getElementById('done-list').textContent=done.map(d=>d.name).join('、')||'暂无';const po=['P0','P1','P2','P3'];const sorted=[...DIRS].sort((a,b)=>po.indexOf(a.priority)-po.indexOf(b.priority)||a.id-b.id);const nxt=sorted.find(d=>d.status!=='done');document.getElementById('next-suggestion').innerHTML=nxt?`<b>方向${nxt.id} ${nxt.name}</b>（${nxt.priority}）：${nxt.next}`:'所有方向已完成！';window.__next=nxt||null;document.getElementById('directions-grid').innerHTML=DIRS.map(d=>{const ic=d.status==='done'?'V':d.status==='wip'?'...':'O';const pc=d.priority.toLowerCase();const fill=d.status==='done'?'pb-green':d.status==='wip'?'pb-blue':'pb-purple';return`<div class="dir-card ${d.status==='done'?'done':d.status==='wip'?'wip':'todo'}"><span class="status-icon">${ic}</span><span class="priority ${pc}">${d.priority}</span><h4>方向${d.id} ${d.name}</h4><div class="plain">${d.plain}</div><div class="tech">${d.tech}</div><div style="display:flex;align-items:center;gap:8px;margin-top:4px"><div class="progress-bar" style="flex:1"><div class="progress-fill ${fill}" style="width:${d.pct}%"></div></div><span style="font-size:12px;color:#9ca3af">${d.pct}%</span></div>${d.next?`<div class="next-step">>> ${d.next}</div>`:''}</div>`;}).join('');}
function copyNextPrompt(){const d=window.__next;if(!d)return;const p=`请继续推进 AI认识论 v6 的方向${d.id}「${d.name}」：\n\n${d.plain}\n\n当前进度：${d.pct}%\n下一步：${d.next}\n\n请先说明计划，然后开始实现。`;navigator.clipboard.writeText(p);toast('已复制','success');}
loadData();
</script>
</body>
</html>"""

OUT.write_text(html, encoding='utf-8')
print(f'Done: {OUT} ({len(html)} chars)')
