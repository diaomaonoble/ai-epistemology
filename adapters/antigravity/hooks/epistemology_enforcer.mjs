#!/usr/bin/env node
/**
 * epistemology_enforcer.mjs (v1.0 — Antigravity port of Hermes epistemology-enforcer v3.1)
 *
 * Lifecycle hooks for Antigravity (`PreInvocation` + `PostToolUse`):
 *   1. PreInvocation:
 *      - On pending tool errors recorded by PostToolUse:
 *        * Immediately injects `⚙️【工具失败·认识论提醒】` before the next model turn,
 *          escalating to hard-stop wording (`停止盲目试错！立刻检索 AI 认识论`) once
 *          session fail count >= 3.
 *      - On new user input (deduped by hash per conversation):
 *        * Direct-access mode (Antigravity H on host): scans shared
 *          `<WORKSPACE_ROOT>\memory\*\理性.md` (<50ms),
 *          dedupes matched rule titles per session, and injects matched titles + Iron Law.
 *        * Sandboxed mode (fallback without direct host FS):
 *          injects first-turn & troubleshooting Iron Law reminder.
 *      - Otherwise returns `{}` (zero token overhead during normal tool loops).
 *   2. PostToolUse (`matcher: "*"`):
 *      - Records tool failures (when stdin payload contains `error`, excluding
 *        self-referential epistemology script calls) into per-conversation temp state
 *        `%TEMP%\agy_epistemology_enforcer\<conversationId>.json` and returns `{}`
 *        without overwriting the original tool error.
 *
 * Always fail-open: any unexpected error outputs `{}` and exits 0 so the agent never stalls.
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';

const STOP_WORDS = new Set([
  '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一',
  '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着',
  '没有', '看', '好', '自己', '这', '他', '她', '它', '们', '那', '什么',
  '怎么', '如何', '为什么', '可以', '吗', '吧', '呢', '啊', '哦', '嗯',
  '请', '帮', '让', '把', '被', '对', '从', '向', '跟', '与', '一下',
  '我们', '你们', '他们', '这个', '那个', '现在', '已经', '还是', '或者',
]);

const TROUBLESHOOT_RE =
  /报错|错误|失败|异常|排查|修复|卡住|不行|打不开|超时|拒绝|崩溃|403|404|502|500|timeout|error|fail|exception|traceback|bug|fix|broken/i;

const SELF_EPISTEMOLOGY_RE =
  /unified_search\.py|log_entry\.py|vector_store\.py|epistemology_|scripts[\\/]+ep\.py|\bep\.py\b/i;

const STATE_DIR = path.join(os.tmpdir(), 'agy_epistemology_enforcer');

function resolveMemoryDir() {
  const candidates = [];
  if (process.env.WORKSPACE_ROOT) {
    candidates.push(process.env.WORKSPACE_ROOT);
  }
  candidates.push(path.join(os.homedir(), '.hermes', 'shared', 'AI认识论'));

  for (const root of candidates) {
    try {
      const memDir = path.join(root, 'memory');
      if (fs.existsSync(memDir) && fs.statSync(memDir).isDirectory()) {
        fs.readdirSync(memDir);
        return memDir;
      }
    } catch {
      // Access denied or missing — try next candidate
    }
  }
  return null;
}

function getStatePath(conversationId) {
  const safe = String(conversationId || '_default').replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 64);
  return path.join(STATE_DIR, `${safe}.json`);
}

function loadState(conversationId) {
  try {
    const p = getStatePath(conversationId);
    if (fs.existsSync(p)) {
      return JSON.parse(fs.readFileSync(p, 'utf8'));
    }
  } catch {
    // ignore corrupt state
  }
  return {
    seenRules: [],
    lastUserHash: '',
    turnCount: 0,
    failCount: 0,
    pendingErrors: [],
    updatedAt: Date.now(),
  };
}

function saveState(conversationId, state) {
  try {
    fs.mkdirSync(STATE_DIR, { recursive: true });
    state.updatedAt = Date.now();
    fs.writeFileSync(getStatePath(conversationId), JSON.stringify(state), 'utf8');
  } catch {
    // ignore write failures
  }
}

function hashText(text) {
  return crypto.createHash('sha1').update(String(text || ''), 'utf8').digest('hex').slice(0, 12);
}

function extractKeywords(text, maxWords = 12) {
  if (!text) return [];
  const raw = [];
  const eng = text.match(/[a-zA-Z][a-zA-Z0-9._-]{1,}/g) || [];
  for (const t of eng) raw.push(t.toLowerCase());

  const chn = text.match(/[\u4e00-\u9fff]{2,}/g) || [];
  for (const seg of chn) {
    for (let i = 0; i < seg.length - 1; i++) {
      const bg = seg.slice(i, i + 2);
      if (!STOP_WORDS.has(bg)) raw.push(bg);
    }
  }

  const seen = new Set();
  const out = [];
  for (const k of raw) {
    if (!seen.has(k)) {
      seen.add(k);
      out.push(k);
      if (out.length >= maxWords) break;
    }
  }
  return out;
}

function searchRationalRules(memDir, keywords) {
  if (!memDir || !keywords.length) {
    return { totalMatches: 0, categories: [], titles: [], keys: [] };
  }
  const seenRuleText = new Set();
  const matchedTitles = [];
  const matchedKeys = [];
  const catCounts = [];

  try {
    const dirs = fs.readdirSync(memDir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name));
    for (const d of dirs) {
      if (!d.isDirectory()) continue;
      if (
        d.name.startsWith('.') ||
        d.name.startsWith('vectors') ||
        d.name.startsWith('sensory') ||
        d.name.startsWith('experience')
      ) {
        continue;
      }
      const rf = path.join(memDir, d.name, '理性.md');
      if (!fs.existsSync(rf)) continue;
      let content = '';
      try {
        content = fs.readFileSync(rf, 'utf8').replace(/^\uFEFF/, '');
      } catch {
        continue;
      }
      let matchedInCat = 0;
      for (const line of content.split(/\r?\n/)) {
        if (!line.startsWith('### ')) continue;
        const ruleTitle = line.slice(4).trim();
        if (!ruleTitle) continue;
        const ruleLower = ruleTitle.toLowerCase();
        for (const kw of keywords) {
          if (ruleLower.includes(kw)) {
            if (!seenRuleText.has(ruleLower)) {
              seenRuleText.add(ruleLower);
              matchedInCat += 1;
              if (matchedTitles.length < 6) {
                matchedTitles.push(ruleTitle.slice(0, 48));
                matchedKeys.push(`${d.name}::${ruleLower.slice(0, 64)}`);
              }
            }
            break;
          }
        }
      }
      if (matchedInCat > 0) {
        catCounts.push({ category: d.name, count: matchedInCat });
      }
    }
  } catch {
    return { totalMatches: 0, categories: [], titles: [], keys: [] };
  }

  const totalMatches = catCounts.reduce((acc, x) => acc + x.count, 0);
  return {
    totalMatches,
    categories: catCounts.map((x) => `${x.category}(${x.count}条)`),
    titles: matchedTitles,
    keys: matchedKeys,
  };
}

function handlePostToolUse(payload) {
  const err = payload?.error;
  if (!err) return {};

  const toolName = String(payload?.toolCall?.name || 'unknown_tool');
  const argsStr = JSON.stringify(payload?.toolCall?.args || {});
  // Skip self-referential epistemology tool calls
  if (SELF_EPISTEMOLOGY_RE.test(argsStr) || toolName.startsWith('epistemology_')) {
    return {};
  }

  const cid = payload?.conversationId || '_default';
  const state = loadState(cid);
  state.failCount = (state.failCount || 0) + 1;
  const errSummary = String(err).replace(/\s+/g, ' ').trim().slice(0, 140);
  state.pendingErrors = state.pendingErrors || [];
  state.pendingErrors.push({
    tool: toolName,
    error: errSummary,
    n: state.failCount,
  });
  // Keep only the latest 3 pending errors
  if (state.pendingErrors.length > 3) {
    state.pendingErrors = state.pendingErrors.slice(-3);
  }
  saveState(cid, state);
  return {};
}

function handlePreInvocation(payload) {
  const cid = payload?.conversationId || '_default';
  const lastUserInput = String(payload?.lastUserInput || '').trim();
  const state = loadState(cid);
  const memDir = resolveMemoryDir();
  const parts = [];

  // 1. Consume pending tool errors immediately (highest priority)
  if (Array.isArray(state.pendingErrors) && state.pendingErrors.length > 0) {
    const latest = state.pendingErrors[state.pendingErrors.length - 1];
    const n = state.failCount || latest.n || 1;
    const viaSearch = memDir ? 'ep.py search / unified_search.py' : '经 pc-control 调用 unified_search.py';
    const viaRecord = memDir ? 'ep.py record / log_entry.py + vector_store.py' : '经 pc-control 调用 log_entry.py + vector_store.py';
    if (n >= 3) {
      parts.push(
        `⚙️【工具失败·认识论提醒⚠️累计${n}次】${latest.tool} | ${latest.error}\n` +
          `→ 停止盲目试错！立刻检索 AI 认识论（${viaSearch}）查历史方案，命中则直接套用；确实无经验再逐项排查，解决后必须回写共享库（${viaRecord}）。`
      );
    } else {
      parts.push(
        `⚙️【工具失败·认识论提醒】${latest.tool} | ${latest.error}（本会话第${n}次）\n` +
          `→ 铁律：先检索 AI 认识论（${viaSearch}）；无经验再排查，解决后回写共享库（${viaRecord}）。`
      );
    }
    state.pendingErrors = [];
  }

  // 2. Check if this is a new user turn
  const uHash = hashText(lastUserInput);
  const isNewUserTurn = Boolean(lastUserInput) && uHash !== state.lastUserHash;
  if (isNewUserTurn) {
    state.lastUserHash = uHash;
    state.turnCount = (state.turnCount || 0) + 1;
    const isFirstTurn = state.turnCount === 1;
    const isTrivial = !isFirstTurn && lastUserInput.length < 4 && !/[a-zA-Z0-9]/.test(lastUserInput);

    if (!isTrivial) {
      if (memDir) {
        // Full mode: scan shared 理性.md directly (<50ms)
        const keywords = extractKeywords(lastUserInput);
        const found = searchRationalRules(memDir, keywords);
        const seenSet = new Set(state.seenRules || []);
        const novelIndices = [];
        for (let i = 0; i < found.keys.length; i++) {
          if (!seenSet.has(found.keys[i])) {
            novelIndices.push(i);
            seenSet.add(found.keys[i]);
          }
        }
        state.seenRules = Array.from(seenSet).slice(-128);

        if (found.totalMatches > 0 && (isFirstTurn || novelIndices.length > 0)) {
          const displayTitles = (novelIndices.length > 0 ? novelIndices.map((i) => found.titles[i]) : found.titles)
            .slice(0, 4)
            .join('；');
          const cats = found.categories.slice(0, 3).join(', ');
          parts.push(
            `【🔍 AI认识论预检索】命中 ${found.totalMatches} 条提炼规则（${cats}）：${displayTitles}。\n` +
              `应用前先调 ep.py search（或 unified_search.py）查看详情。`
          );
        } else if (isFirstTurn) {
          parts.push('【🔍 AI认识论预检索】首轮未直接命中理性.md标题；若涉及排查/运维/环境修改，动手前先调 ep.py search（或 unified_search.py）。');
        }
        if (isFirstTurn || novelIndices.length > 0 || TROUBLESHOOT_RE.test(lastUserInput)) {
          parts.push('【铁律】报错先 ep.py search → 解决后 ep.py record 回写共享库 → 新阶段先 ep.py rules 扫理性.md。');
        }
      } else {
        // Sandboxed mode (no direct access to host ~)
        if (isFirstTurn) {
          parts.push(
            '【🔍 AI认识论铁律（共享真源 via pc-control）】本机处于沙箱隔离，动手排查/改环境前务必先经 pc-control 调 unified_search.py 检索共享库（<WORKSPACE_ROOT>），解决踩坑后必须 log_entry.py + vector_store.py 回写。'
          );
        } else if (TROUBLESHOOT_RE.test(lastUserInput)) {
          parts.push(
            '【铁律】检测到排错/异常意图：先经 pc-control 调 unified_search.py 检索共享 AI 认识论，再动手排查；解决后回写。'
          );
        }
      }
    }
  }

  saveState(cid, state);

  if (parts.length === 0) {
    return {};
  }
  return {
    injectSteps: [
      {
        systemMessage: {
          systemMessage: parts.join('\n\n'),
        },
      },
    ],
  };
}

function main() {
  let raw = '';
  try {
    raw = fs.readFileSync(0, 'utf8');
  } catch {
    process.stdout.write('{}');
    return;
  }

  let payload = {};
  try {
    payload = raw.trim() ? JSON.parse(raw) : {};
  } catch {
    process.stdout.write('{}');
    return;
  }

  const eventName = String(payload?.hookEventName || '');
  let out = {};
  if (eventName === 'PostToolUse') {
    out = handlePostToolUse(payload);
  } else if (eventName === 'PreInvocation' || eventName === 'SessionStart') {
    out = handlePreInvocation(payload);
  }

  process.stdout.write(JSON.stringify(out));
}

try {
  main();
} catch {
  process.stdout.write('{}');
}
