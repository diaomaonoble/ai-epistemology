#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI认识论 v5 - 结果验证器（验证闭环）

核心功能：
1. 自动验证方案执行结果
2. 更新模式置信度
3. 触发重新分析（如果验证失败）
4. 生成验证报告

AI-native 表达：
- 实践（执行）→ 检验（验证）→ 修正（更新）
- 真理必须经过实践检验
"""
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import os
import json
import re
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple

WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT', str(Path(__file__).resolve().parent.parent)))
MEMORY_DIR = WORKSPACE / 'memory'


class ResultVerifier:
    """结果验证器"""
    
    def __init__(self):
        self.verification_results = []
    
    def verify_by_exit_code(self, exit_code: int) -> Dict:
        """通过退出码验证"""
        success = exit_code == 0
        return {
            'method': 'exit_code',
            'success': success,
            'details': f'Exit code: {exit_code}',
            'confidence': 1.0 if success else 0.0
        }
    
    def verify_by_output(self, output: str, expected_patterns: List[str]) -> Dict:
        """通过输出内容验证"""
        if not expected_patterns:
            return {
                'method': 'output',
                'success': True,
                'details': 'No expected patterns provided, assuming success',
                'confidence': 0.5
            }
        
        matches = sum(1 for pattern in expected_patterns if pattern in output)
        success_rate = matches / len(expected_patterns)
        
        return {
            'method': 'output',
            'success': success_rate >= 0.8,
            'details': f'Matched {matches}/{len(expected_patterns)} patterns',
            'confidence': success_rate,
            'matched_patterns': [p for p in expected_patterns if p in output],
            'missing_patterns': [p for p in expected_patterns if p not in output]
        }
    
    def verify_by_file_existence(self, file_paths: List[str]) -> Dict:
        """通过文件存在性验证"""
        existing = [p for p in file_paths if Path(p).exists()]
        success_rate = len(existing) / len(file_paths) if file_paths else 0
        
        return {
            'method': 'file_existence',
            'success': success_rate >= 0.9,
            'details': f'Found {len(existing)}/{len(file_paths)} files',
            'confidence': success_rate,
            'existing_files': existing,
            'missing_files': [p for p in file_paths if p not in existing]
        }
    
    def update_pattern_confidence(self, category: str, signature: str, 
                                   success: bool, verification_method: str) -> Dict:
        """更新模式置信度"""
        cat_dir = MEMORY_DIR / self._get_category_name(category)
        rational_file = cat_dir / '理性.md'
        
        if not rational_file.exists():
            return {'updated': False, 'reason': 'Rational file not found'}
        
        content = rational_file.read_text(encoding='utf-8', errors='ignore')
        
        # 查找对应的真理条目
        pattern = re.compile(
            rf'(### \[真理\][^#]*?Error Signature[^`]*`{re.escape(signature)}`[^#]*?)'
            rf'(- 成功率:\s*)(\d+)%',
            re.DOTALL
        )
        
        match = pattern.search(content)
        if not match:
            return {'updated': False, 'reason': 'Pattern not found'}
        
        # 计算新的置信度
        current_rate = int(match.group(3)) / 100
        if success:
            new_rate = min(0.99, current_rate + 0.02)
            delta = '+2%'
        else:
            new_rate = max(0.1, current_rate - 0.05)
            delta = '-5%'
        
        # 更新内容
        new_content = pattern.sub(
            rf'\1\2{int(new_rate * 100)}%',
            content
        )
        
        # 添加验证记录
        verification_entry = f"\n- 验证记录 [{datetime.now().strftime('%Y-%m-%d')}]: {verification_method}, 结果: {'成功' if success else '失败'}, 置信度变化: {delta}"
        
        # 在条目末尾添加验证记录
        entry_end = new_content.find('---', match.end())
        if entry_end > 0:
            new_content = new_content[:entry_end] + verification_entry + '\n' + new_content[entry_end:]
        
        rational_file.write_text(new_content, encoding='utf-8', errors='ignore')
        
        return {
            'updated': True,
            'signature': signature,
            'old_confidence': current_rate,
            'new_confidence': new_rate,
            'delta': delta
        }
    
    def deprecate_pattern(self, category: str, signature: str, reason: str) -> Dict:
        """标记模式失效"""
        cat_dir = MEMORY_DIR / self._get_category_name(category)
        rational_file = cat_dir / '理性.md'
        
        if not rational_file.exists():
            return {'deprecated': False, 'reason': 'Rational file not found'}
        
        content = rational_file.read_text(encoding='utf-8', errors='ignore')
        
        # 查找并标记失效
        today = datetime.now().strftime('%Y-%m-%d')
        deprecation_marker = f"\n- **状态**: 已失效 (DEPRECATED)\n- **失效日期**: {today}\n- **失效原因**: {reason}\n"
        
        # 在对应条目后添加失效标记
        pattern = re.compile(
            rf'(### \[真理\][^#]*?Error Signature[^`]*`{re.escape(signature)}`[^#]*?)',
            re.DOTALL
        )
        
        if pattern.search(content):
            new_content = pattern.sub(rf'\1{deprecation_marker}', content)
            rational_file.write_text(new_content, encoding='utf-8', errors='ignore')
            return {'deprecated': True, 'signature': signature, 'reason': reason}
        
        return {'deprecated': False, 'reason': 'Pattern not found'}
    
    def generate_verification_report(self, task_id: str, results: List[Dict]) -> Dict:
        """生成验证报告"""
        overall_success = all(r.get('success', False) for r in results)
        
        report = {
            'task_id': task_id,
            'timestamp': datetime.now().isoformat(),
            'overall_success': overall_success,
            'verification_methods': len(results),
            'results': results,
            'recommendation': self._generate_recommendation(overall_success, results)
        }
        
        return report
    
    def _generate_recommendation(self, overall_success: bool, results: List[Dict]) -> str:
        """生成建议"""
        if overall_success:
            return "验证通过。建议：更新模式置信度，记录成功经验。"
        
        failed_methods = [r for r in results if not r.get('success')]
        if len(failed_methods) == len(results):
            return "验证完全失败。建议：标记模式失效，重新探索解决方案。"
        
        return "部分验证失败。建议：检查失败原因，可能需要调整方案或条件。"
    
    def _get_category_name(self, code: str) -> str:
        """获取分类目录名"""
        mapping = {
            '00': '00-认识论', '01': '01-Edge浏览器', '02': '02-B站API',
            '03': '03-文件处理', '04': '04-剪映', '05': '05-微信消息',
            '06': '06-定时任务', '07': '07-Python环境', '08': '08-Node.js环境',
            '09': '09-动效生成', '99': '99-其他',
        }
        return mapping.get(code.zfill(2), f'XX-{code}')


def main():
    parser = argparse.ArgumentParser(description='AI认识论 v5 - 结果验证器')
    parser.add_argument('--task-id', required=True, help='任务ID')
    parser.add_argument('--category', '-c', help='分类代码')
    parser.add_argument('--signature', '-s', help='模式签名')
    parser.add_argument('--exit-code', '-e', type=int, help='退出码')
    parser.add_argument('--output', '-o', help='输出内容')
    parser.add_argument('--expected-patterns', help='期望的输出模式（逗号分隔）')
    parser.add_argument('--files', '-f', help='期望存在的文件（逗号分隔）')
    parser.add_argument('--update-confidence', action='store_true', help='更新模式置信度')
    parser.add_argument('--deprecate', action='store_true', help='标记模式失效')
    parser.add_argument('--deprecate-reason', help='失效原因')
    
    args = parser.parse_args()
    
    verifier = ResultVerifier()
    results = []
    
    # 执行各种验证方法
    if args.exit_code is not None:
        results.append(verifier.verify_by_exit_code(args.exit_code))
    
    if args.output and args.expected_patterns:
        patterns = args.expected_patterns.split(',')
        results.append(verifier.verify_by_output(args.output, patterns))
    
    if args.files:
        file_paths = args.files.split(',')
        results.append(verifier.verify_by_file_existence(file_paths))
    
    if not results:
        print("错误：至少提供一种验证方式", file=sys.stderr)
        sys.exit(1)
    
    # 生成报告
    report = verifier.generate_verification_report(args.task_id, results)
    
    # 更新模式状态
    overall_success = report['overall_success']
    
    if args.category and args.signature:
        if args.deprecate:
            deprecation = verifier.deprecate_pattern(
                args.category, 
                args.signature, 
                args.deprecate_reason or 'Verification failed'
            )
            report['deprecation'] = deprecation
        elif args.update_confidence:
            verification_method = results[0]['method'] if results else 'unknown'
            update = verifier.update_pattern_confidence(
                args.category,
                args.signature,
                overall_success,
                verification_method
            )
            report['confidence_update'] = update
    
    print(json.dumps(report, ensure_ascii=False, indent=2))
    
    # 输出人类可读摘要
    print("\n" + "="*60, file=sys.stderr)
    print("【AI认识论】验证闭环完成", file=sys.stderr)
    print("="*60, file=sys.stderr)
    print(f"任务ID: {args.task_id}", file=sys.stderr)
    print(f"验证方法: {len(results)} 种", file=sys.stderr)
    print(f"整体结果: {'通过' if overall_success else '失败'}", file=sys.stderr)
    print(f"建议: {report['recommendation']}", file=sys.stderr)
    print("="*60, file=sys.stderr)


if __name__ == '__main__':
    main()
