#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys, io, os, json, re
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

"""
AI认识论 v4 - compress.py（500 tokens 压缩器）

功能：
  1. 将长条目压缩到指定token数（默认500 ≈ 2000字符）
  2. 保留核心字段：signature、trigger、solution、count
  3. 支持批量压缩感性记录

用法:
  python compress.py --scan
  python compress.py --compress "EDGE_TIMEOUT_3a8f" --max-tokens 500
  python compress.py --batch 01
"""

WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT', str(Path(__file__).resolve().parent.parent)))
MEMORY_DIR = WORKSPACE / 'memory'

# Token估算：1 token ≈ 4字符（中文），1 token ≈ 1单词（英文）
# 默认500 tokens ≈ 2000字符
DEFAULT_MAX_TOKENS = 500

# 核心字段（必须保留）
CORE_FIELDS = [
    'signature', 'trigger', 'solution', 'count', 
    'success_rate', 'category', 'date'
]

# 可压缩字段
COMPRESSIBLE_PATTERNS = [
    (r'\*\*.*?\*\*[:：]\s*', ''),     # 移除Markdown加粗标记
    (r'#{1,6}\s+', '# '),             # 规范化标题层级
    (r'\n{3,}', '\n\n'),              # 移除多余空行
    (r'\s{2,}', ' '),                 # 移除多余空格
]

# 压缩比例（保留核心信息，去除细节）
COMPRESSION_RATIO = 0.35  # 保留35%，压缩65%


def estimate_tokens(text: str) -> int:
    """估算token数"""
    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    english_words = len(re.findall(r'[a-zA-Z]+', text))
    other_chars = len(text) - chinese_chars - english_words
    return int(chinese_chars / 2 + english_words * 1.3 + other_chars * 0.25)


def compress_block(block_text: str, max_tokens: int = DEFAULT_MAX_TOKENS) -> str:
    """
    压缩单个记录块到指定token数
    策略：
      1. 提取核心字段
      2. 移除格式噪声
      3. 截断长文本
      4. 生成摘要
    """
    current_tokens = estimate_tokens(block_text)
    
    if current_tokens <= max_tokens:
        return block_text  # 无需压缩
    
    # 提取核心信息
    core = extract_core_fields(block_text)
    
    # 构建压缩版本
    compressed = format_compressed(core)
    
    # 如果还是太长，进一步截断
    while estimate_tokens(compressed) > max_tokens:
        compressed = truncate(compressed, max_tokens * 0.8)
    
    return compressed


def extract_core_fields(text: str) -> dict:
    """从文本中提取核心字段"""
    fields = {}
    
    # Error Signature
    sig_match = re.search(r'\[sig:\s*([a-f0-9]{8,})\]', text)
    if sig_match:
        fields['signature'] = sig_match.group(1)
    
    # 小类/子类别
    sub_match = re.search(r'\*\*小类\*\*[:：]\s*([^\n]+)', text)
    if sub_match:
        fields['subcategory'] = sub_match.group(1).strip()
    
    # 触发条件
    trigger_match = re.search(r'\*\*触发条件\*\*[:：]\s*([^\n]+)', text)
    if trigger_match:
        fields['trigger'] = trigger_match.group(1).strip()
    
    # 解决方案
    solution_match = re.search(r'\*\*解决方案\*\*[:：]\s*([^\n]+)', text)
    if solution_match:
        fields['solution'] = solution_match.group(1).strip()
    
    # 结果
    result_match = re.search(r'\*\*结果\*\*[:：]\s*([^\n]+)', text)
    if result_match:
        fields['result'] = result_match.group(1).strip()
    
    # 时间
    date_match = re.search(r'\*\*时间\*\*[:：]\s*(\d{4}[-/]\d{2}[-/]\d{2}[^\n]*)', text)
    if date_match:
        fields['date'] = date_match.group(1).strip()[:16]  # 只保留到分钟
    
    # 错误ID
    id_match = re.search(r'\[([A-Z]\d{8,})\]', text)
    if id_match:
        fields['error_id'] = id_match.group(1)
    
    return fields


def format_compressed(fields: dict) -> str:
    """将核心字段格式化为压缩文本"""
    lines = []
    
    if fields.get('error_id'):
        lines.append(f"## 记录 [{fields['error_id']}]")
    if fields.get('signature'):
        lines.append(f"[sig: {fields['signature']}]")
    
    if fields.get('subcategory'):
        lines.append(f"小类: {fields['subcategory']}")
    if fields.get('trigger'):
        trigger = fields['trigger']
        if len(trigger) > 80:
            trigger = trigger[:77] + '...'
        lines.append(f"触发: {trigger}")
    if fields.get('solution'):
        solution = fields['solution']
        if len(solution) > 100:
            solution = solution[:97] + '...'
        lines.append(f"方案: {solution}")
    if fields.get('result'):
        lines.append(f"结果: {fields['result']}")
    if fields.get('date'):
        lines.append(f"时间: {fields['date']}")
    
    return '\n'.join(lines)


def truncate(text: str, target_chars: int) -> str:
    """智能截断，优先保留开头和结尾"""
    if len(text) <= target_chars:
        return text
    
    head_ratio = 0.6  # 保留前60%
    head_chars = int(target_chars * head_ratio)
    tail_chars = target_chars - head_chars
    
    head = text[:head_chars]
    tail = text[-tail_chars:] if tail_chars > 0 else ''
    
    return head + '\n... [截断] ...\n' + tail


def scan_large_entries(category: str = None):
    """扫描需要压缩的条目"""
    results = []
    
    pattern = '*/感性.md' if not category else f'{category.zfill(2)}-*/感性.md'
    
    for sf in MEMORY_DIR.glob(pattern):
        try:
            content = sf.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue
        
        # 分割块
        blocks = re.split(r'\n(?=## 错误记录)', content)
        
        for block in blocks:
            if not block.strip():
                continue
            
            tokens = estimate_tokens(block)
            if tokens > DEFAULT_MAX_TOKENS:
                sig_match = re.search(r'\[sig:\s*([a-f0-9]{8,})\]', block)
                id_match = re.search(r'\[([A-Z]\d{8,})\]', block)
                
                results.append({
                    'file': str(sf.relative_to(WORKSPACE)),
                    'tokens': tokens,
                    'chars': len(block),
                    'signature': sig_match.group(1) if sig_match else 'N/A',
                    'error_id': id_match.group(1) if id_match else 'N/A',
                    'preview': block[:150].replace('\n', ' ')
                })
    
    return results


def main():
    args = sys.argv[1:]
    
    if '--scan' in args or len(args) == 0:
        # 扫描所有大类的待压缩条目
        print("=== 压缩扫描 ===")
        results = scan_large_entries()
        
        if not results:
            print("无需压缩的条目")
            return
        
        print(f"待压缩条目: {len(results)}个\n")
        
        # 按token数排序
        results.sort(key=lambda x: x['tokens'], reverse=True)
        
        for r in results[:20]:  # 只显示前20个
            print(f"[{r['tokens']} tokens] {r['signature']} | {r['preview'][:60]}...")
        
        if len(results) > 20:
            print(f"\n... 还有 {len(results) - 20} 个")
        
        total_tokens = sum(r['tokens'] for r in results)
        avg_tokens = total_tokens / len(results)
        print(f"\n总计: {len(results)}个，平均 {avg_tokens:.0f} tokens")
    
    elif '--compress' in args:
        idx = args.index('--compress')
        sig = args[idx + 1] if idx + 1 < len(args) else ''
        max_tok = DEFAULT_MAX_TOKENS
        
        if '--max-tokens' in args:
            mt_idx = args.index('--max-tokens')
            max_tok = int(args[mt_idx + 1])
        
        # 找到并压缩该signature的记录
        print(f"压缩 signature: {sig}, max: {max_tok} tokens")
        results = scan_large_entries()
        target = [r for r in results if r['signature'] == sig]
        
        if not target:
            print(f"未找到 signature: {sig}")
            return
        
        print(f"找到 {len(target)} 条记录")
        # TODO: 实际执行压缩写入
    
    elif '--batch' in args:
        idx = args.index('--batch')
        cat = args[idx + 1] if idx + 1 < len(args) else None
        print(f"批量压缩类别: {cat or 'all'}")
        results = scan_large_entries(cat)
        print(f"待压缩: {len(results)}个条目")
    
    else:
        print("AI认识论 v4 - compress.py")
        print("用法:")
        print("  --scan              扫描所有待压缩条目")
        print("  --compress <sig>    压缩指定signature的记录")
        print("  --compress <sig> --max-tokens 300  指定token上限")
        print("  --batch <大类>      批量压缩某大类")


if __name__ == '__main__':
    main()
