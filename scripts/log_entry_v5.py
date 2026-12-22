#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI认识论 v5 - 经验记录脚本（完整条件记录 + Token 记账）

核心升级：
1. 记录完整的真理条件（环境、版本、模式等）
2. Token 成本记账（建立成本意识）
3. 试错路径记录（记录试过什么，什么没用）
4. 自动关联任务编排器的决策数据

用法:
  # 记录失败（带完整条件）
  python log_entry_v5.py 01 --fail 
    --task "CDP连接" 
    --conditions '{"platform":"windows","edge_version":"146","headless":false}' 
    --error "CDP timeout after 30000ms" 
    --attempts "[{'solution':'直接重连','result':'fail'},{'solution':'重启浏览器','result':'success'}]" 
    --tokens 1500

  # 记录成功（带完整条件）
  python log_entry_v5.py 01 --success 
    --task "CDP连接" 
    --conditions '{"platform":"windows","edge_version":"146","headless":false,"prior_state":"running>30min"}' 
    --solution "重启浏览器+500ms延迟" 
    --tokens 800
"""
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import os
import re
import json
import hashlib
import argparse
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT', str(Path(__file__).resolve().parent.parent)))
MEMORY_DIR = WORKSPACE / 'memory'
SCRIPT_DIR = Path(__file__).parent

# 导入分类器获取 signature
sys.path.insert(0, str(SCRIPT_DIR))
from classify_error import classify

CATEGORY_MAPPING = {
    '00': '00-认识论', '01': '01-Edge浏览器', '02': '02-B站API',
    '03': '03-文件处理', '04': '04-剪映', '05': '05-微信消息',
    '06': '06-定时任务', '07': '07-Python环境', '08': '08-Node.js环境',
    '09': '09-动效生成', '99': '99-其他',
}


def get_category_dir(code: str) -> Path:
    """获取分类目录"""
    code = code.zfill(2)
    name = CATEGORY_MAPPING.get(code, f'XX-{code}')
    d = MEMORY_DIR / name
    d.mkdir(exist_ok=True, parents=True)
    return d


def generate_error_signature(error_text: str) -> str:
    """生成 Error Signature（归一化后哈希）"""
    text = error_text.lower()
    text = re.sub(r'0x[0-9a-f]{4,}', '0xHEX', text)
    text = re.sub(r'pid\s+\d+', 'pid PID', text)
    text = re.sub(r'\d{10,}', 'TIMESTAMP', text)
    text = re.sub(r'["\'][^"\']*["\']', 'STR', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return hashlib.md5(text.encode('utf-8')).hexdigest()[:12]


def parse_conditions(conditions_str: str) -> Dict:
    """解析条件字符串（支持 JSON 或 key=value 格式）"""
    if not conditions_str:
        return {}
    
    # 尝试 JSON 解析
    try:
        return json.loads(conditions_str)
    except json.JSONDecodeError:
        pass
    
    # key=value 格式解析
    conditions = {}
    for part in conditions_str.split(','):
        if '=' in part:
            key, value = part.split('=', 1)
            key = key.strip()
            value = value.strip().strip('"\'')
            # 尝试转换为 bool/int
            if value.lower() == 'true':
                value = True
            elif value.lower() == 'false':
                value = False
            elif value.isdigit():
                value = int(value)
            conditions[key] = value
    
    return conditions


def format_conditions(conditions: Dict) -> str:
    """格式化条件为 YAML 格式"""
    lines = []
    for key, value in sorted(conditions.items()):
        if isinstance(value, bool):
            lines.append(f"    {key}: {str(value).lower()}")
        elif isinstance(value, (int, float)):
            lines.append(f"    {key}: {value}")
        else:
            lines.append(f'    {key}: "{value}"')
    return '\n'.join(lines) if lines else "    # 未记录条件"


def format_attempts(attempts: List[Dict]) -> str:
    """格式化试错路径"""
    if not attempts:
        return "    # 无试错记录"
    
    lines = []
    for i, attempt in enumerate(attempts, 1):
        solution = attempt.get('solution', 'N/A')
        result = attempt.get('result', 'unknown')
        cost = attempt.get('token_cost', 0)
        status = "✓" if result == 'success' else "✗"
        lines.append(f"    {i}. [{status}] {solution} (消耗: {cost} tokens)")
    
    return '\n'.join(lines)


def calculate_solution_efficiency(attempts: List[Dict]) -> Dict:
    """计算解决方案的效率指标"""
    if not attempts:
        return {'total_cost': 0, 'success_cost': 0, 'failed_cost': 0, 'efficiency': 0}
    
    total_cost = sum(a.get('token_cost', 0) for a in attempts)
    success_attempts = [a for a in attempts if a.get('result') == 'success']
    failed_attempts = [a for a in attempts if a.get('result') != 'success']
    
    success_cost = sum(a.get('token_cost', 0) for a in success_attempts)
    failed_cost = sum(a.get('token_cost', 0) for a in failed_attempts)
    
    # 效率 = 成功节省的成本 / 总成本
    efficiency = (failed_cost / total_cost * 100) if total_cost > 0 else 0
    
    return {
        'total_cost': total_cost,
        'success_cost': success_cost,
        'failed_cost': failed_cost,
        'efficiency': round(efficiency, 1),
        'attempts_count': len(attempts),
        'success_count': len(success_attempts)
    }


def append_sensual_record(
    code: str,
    task_type: str,
    conditions: Dict,
    trigger: str,
    attempts: List[Dict],
    final_solution: str,
    success: bool,
    token_cost: int,
    error_message: str = None
) -> Dict:
    """追加感性记录（完整版）"""
    
    cat_dir = get_category_dir(code)
    sensual_file = cat_dir / '感性.md'
    
    today = datetime.now()
    record_id = f"E{today.strftime('%m%d%H%M')}"
    
    # 生成签名
    signature = generate_error_signature(trigger) if trigger else "N/A"
    
    # 计算效率指标
    efficiency = calculate_solution_efficiency(attempts)
    
    # 构建记录条目
    entry = f"""## [{record_id}] [sig: {signature}]
- **时间**: {today.strftime('%Y-%m-%d %H:%M')}
- **任务类型**: {task_type}

### 真理的条件（环境边界）
{format_conditions(conditions)}

### 触发条件
{trigger or 'N/A'}

### 试错路径（探索过程）
{format_attempts(attempts)}

### 最终方案
- **解决方案**: {final_solution or 'N/A'}
- **结果**: {'成功' if success else '失败'}
- **错误信息**: {error_message or 'N/A'}

### Token 成本分析
- **本次消耗**: {token_cost} tokens
- **探索总消耗**: {efficiency['total_cost']} tokens
- **试错成本**: {efficiency['failed_cost']} tokens (失败尝试消耗)
- **效率**: 通过经验节省 {efficiency['efficiency']}% 的试错成本

---
"""
    
    # 读取或创建文件
    if sensual_file.exists():
        content = sensual_file.read_text(encoding='utf-8', errors='ignore')
    else:
        content = f"# {cat_dir.name} - 感性记录（实践日志）\n\n"
    
    # 追加到文件开头（最新的在前）
    content = content.split('\n# ')[0] + entry + '\n' + content[len(content.split('\n# ')[0]):]
    
    sensual_file.write_text(content, encoding='utf-8', errors='ignore')
    
    return {
        'record_id': record_id,
        'signature': signature,
        'file': str(sensual_file.relative_to(WORKSPACE)),
        'efficiency': efficiency
    }


def append_rational_truth(
    code: str,
    title: str,
    conditions: Dict,
    solution: str,
    success_rate: float,
    token_cost: int,
    validated_count: int,
    source_records: List[str]
) -> Dict:
    """追加理性真理（提炼后的规律）"""
    
    cat_dir = get_category_dir(code)
    rational_file = cat_dir / '理性.md'
    
    today = datetime.now().strftime('%Y-%m-%d')
    
    # 生成真理条目
    entry = f"""### [真理] {title}

- **适用条件**（真理的边界）:
{format_conditions(conditions)}

- **解决方案**: {solution}

- **验证数据**:
    - 成功率: {success_rate:.0%}
    - Token成本: {token_cost} tokens/次
    - 验证次数: {validated_count} 次
    - 提炼日期: {today}
    - 来源记录: {', '.join(source_records)}

- **失效条件**（何时不适用）:
    - # TODO: 根据失败记录补充

---
"""
    
    # 读取或创建文件
    if rational_file.exists():
        content = rational_file.read_text(encoding='utf-8', errors='ignore')
    else:
        content = f"# {cat_dir.name} - 理性记录（真理库）\n\n"
    
    # 追加到文件
    content = content.rstrip() + '\n' + entry
    
    rational_file.write_text(content, encoding='utf-8', errors='ignore')
    
    return {'file': str(rational_file.relative_to(WORKSPACE))}


def main():
    parser = argparse.ArgumentParser(
        description='AI认识论 v5 - 经验记录（完整条件 + Token记账）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 记录失败经验（带试错路径）
  python log_entry_v5.py 01 --fail \\
    --task "CDP连接" \\
    --conditions '{"platform":"windows","edge_version":"146"}' \\
    --trigger "CDP timeout after 30000ms" \\
    --attempts '[{"solution":"直接重连","result":"fail","token_cost":500},{"solution":"重启浏览器","result":"success","token_cost":800}]' \\
    --tokens 1300

  # 记录成功经验
  python log_entry_v5.py 01 --success \\
    --task "CDP连接" \\
    --conditions '{"platform":"windows","edge_version":"146","prior_state":"running>30min"}' \\
    --solution "重启浏览器+500ms延迟" \\
    --tokens 800
        """
    )
    
    parser.add_argument('category', help='分类代码 (01-Edge, 02-B站API, ...)')
    parser.add_argument('--fail', action='store_true', help='记录失败经验')
    parser.add_argument('--success', action='store_true', help='记录成功经验')
    parser.add_argument('--rational', action='store_true', help='记录理性真理（提炼后）')
    
    parser.add_argument('--task', '-t', required=True, help='任务类型描述')
    parser.add_argument('--conditions', '-c', help='条件 JSON，如 {"platform":"windows"}')
    parser.add_argument('--trigger', '-tr', help='触发条件描述')
    parser.add_argument('--solution', '-s', help='最终解决方案')
    parser.add_argument('--error', '-e', help='错误信息')
    parser.add_argument('--attempts', '-a', help='试错路径 JSON 数组')
    parser.add_argument('--tokens', type=int, default=0, help='本次Token消耗')
    
    # 理性记录专用参数
    parser.add_argument('--success-rate', type=float, help='成功率 (0-1)')
    parser.add_argument('--validated-count', type=int, help='验证次数')
    parser.add_argument('--source-records', help='来源记录ID列表')
    
    args = parser.parse_args()
    
    # 解析条件
    conditions = parse_conditions(args.conditions) if args.conditions else {}
    
    # 解析试错路径
    attempts = []
    if args.attempts:
        try:
            attempts = json.loads(args.attempts)
        except json.JSONDecodeError:
            print(f"警告: 无法解析 attempts JSON: {args.attempts}", file=sys.stderr)
    
    if args.fail:
        result = append_sensual_record(
            code=args.category,
            task_type=args.task,
            conditions=conditions,
            trigger=args.trigger,
            attempts=attempts,
            final_solution=args.solution,
            success=False,
            token_cost=args.tokens,
            error_message=args.error
        )
        print(json.dumps({
            'mode': 'sensual_fail',
            **result
        }, ensure_ascii=False, indent=2))
        
        print(f"\n[AI认识论] 失败经验已记录", file=sys.stderr)
        print(f"记录ID: {result['record_id']}", file=sys.stderr)
        print(f"签名: {result['signature']}", file=sys.stderr)
        print(f"探索效率: 节省了 {result['efficiency']['efficiency']}% 的试错成本", file=sys.stderr)
        
    elif args.success:
        result = append_sensual_record(
            code=args.category,
            task_type=args.task,
            conditions=conditions,
            trigger=args.trigger or f"成功执行: {args.task}",
            attempts=attempts or [{'solution': args.solution, 'result': 'success', 'token_cost': args.tokens}],
            final_solution=args.solution,
            success=True,
            token_cost=args.tokens
        )
        print(json.dumps({
            'mode': 'sensual_success',
            **result
        }, ensure_ascii=False, indent=2))
        
        print(f"\n[AI认识论] 成功经验已记录", file=sys.stderr)
        print(f"记录ID: {result['record_id']}", file=sys.stderr)
        print(f"签名: {result['signature']}", file=sys.stderr)
        print(f"建议: 运行 rationalize.py --scan 检查是否可提炼为真理", file=sys.stderr)
        
    elif args.rational:
        if not all([args.success_rate, args.validated_count]):
            print("错误: --rational 模式需要 --success-rate 和 --validated-count", file=sys.stderr)
            sys.exit(1)
        
        result = append_rational_truth(
            code=args.category,
            title=args.task,
            conditions=conditions,
            solution=args.solution,
            success_rate=args.success_rate,
            token_cost=args.tokens,
            validated_count=args.validated_count,
            source_records=args.source_records.split(',') if args.source_records else []
        )
        print(json.dumps({
            'mode': 'rational',
            **result
        }, ensure_ascii=False, indent=2))
        
        print(f"\n[AI认识论] 理性真理已记录", file=sys.stderr)
        print(f"文件: {result['file']}", file=sys.stderr)


if __name__ == '__main__':
    main()
