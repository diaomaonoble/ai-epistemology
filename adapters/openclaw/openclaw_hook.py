#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OpenClaw 集成钩子 - 自动触发AI认识论

使用方法：
1. 在 OpenClaw 配置中注册此钩子
2. 或在主程序中导入并调用
"""
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import os
import json
import subprocess
from pathlib import Path
from typing import Dict, Optional

SCRIPT_DIR = Path(__file__).parent
WORKSPACE = Path(os.environ.get('WORKSPACE_ROOT', str(Path(__file__).resolve().parent.parent)))

class LongxiaHook:
    """AI认识论钩子 - 集成到 OpenClaw 任务流程"""
    
    def __init__(self):
        self.enabled = True
        self.orchestrator_path = SCRIPT_DIR / 'task_orchestrator.py'
        self.current_task = None
        self.task_start_time = None
        
    def pre_task(self, task_description: str, context: Optional[Dict] = None) -> Dict:
        """
        任务前钩子 - 强制检索经验
        
        调用方式：
            hook = LongxiaHook()
            result = hook.pre_task("使用 Edge CDP 控制浏览器")
        """
        if not self.enabled:
            return {'status': 'disabled'}
        
        try:
            # 调用任务编排器
            result = subprocess.run(
                [sys.executable, str(self.orchestrator_path), 'pre', 
                 '--task', task_description],
                capture_output=True,
                text=True,
                timeout=30,
                encoding='utf-8',
                errors='ignore',
    creationflags=134217728 if sys.platform == 'win32' else 0)
            
            # 解析输出
            output = result.stdout
            
            # 尝试提取 JSON
            try:
                # 找到 JSON 部分
                json_start = output.find('{')
                json_end = output.rfind('}') + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = output[json_start:json_end]
                    data = json.loads(json_str)
                    
                    # 存储当前任务信息
                    self.current_task = data.get('task_id')
                    
                    # 输出人类可读摘要
                    self._print_summary(data, 'pre')
                    
                    return {
                        'status': 'success',
                        'task_id': data.get('task_id'),
                        'strategy': data.get('strategy', {}),
                        'patterns_found': data.get('patterns_found', 0),
                        'raw': data
                    }
            except json.JSONDecodeError:
                pass
            
            return {
                'status': 'error',
                'output': output,
                'stderr': result.stderr
            }
            
        except Exception as e:
            return {
                'status': 'error',
                'error': str(e)
            }
    
    def post_task(self, success: bool, solution: Optional[str] = None, 
                  tokens: int = 0, error: Optional[str] = None) -> Dict:
        """
        任务后钩子 - 强制记录经验
        
        调用方式：
            hook.post_task(success=True, solution="重启浏览器", tokens=800)
        """
        if not self.enabled or not self.current_task:
            return {'status': 'skipped'}
        
        try:
            # 构建参数
            args = [sys.executable, str(self.orchestrator_path), 'post',
                   '--success', 'true' if success else 'false',
                   '--tokens', str(tokens)]
            
            if solution:
                args.extend(['--solution', solution])
            if error:
                args.extend(['--error', error])
            
            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=30,
                encoding='utf-8',
                errors='ignore',
    creationflags=134217728 if sys.platform == 'win32' else 0)
            
            output = result.stdout
            
            # 尝试解析 JSON
            try:
                json_start = output.find('{')
                json_end = output.rfind('}') + 1
                if json_start >= 0 and json_end > json_start:
                    json_str = output[json_start:json_end]
                    data = json.loads(json_str)
                    
                    self._print_summary(data, 'post')
                    
                    # 清空当前任务
                    self.current_task = None
                    
                    return {
                        'status': 'success',
                        'raw': data
                    }
            except json.JSONDecodeError:
                pass
            
            return {
                'status': 'error',
                'output': output
            }
            
        except Exception as e:
            return {
                'status': 'error',
                'error': str(e)
            }
    
    def _print_summary(self, data: Dict, phase: str):
        """打印人类可读摘要"""
        if phase == 'pre':
            strategy = data.get('strategy', {})
            print(f"\n{'='*60}", file=sys.stderr)
            print("【AI认识论】任务前强制检索", file=sys.stderr)
            print(f"{'='*60}", file=sys.stderr)
            print(f"任务ID: {data.get('task_id')}", file=sys.stderr)
            print(f"决策模式: {strategy.get('mode', 'unknown')}", file=sys.stderr)
            print(f"说明: {strategy.get('message', 'N/A')}", file=sys.stderr)
            if 'expected_token_cost' in strategy:
                print(f"预计成本: {strategy['expected_token_cost']} tokens", file=sys.stderr)
            print(f"{'='*60}\n", file=sys.stderr)
            
        elif phase == 'post':
            verification = data.get('verification', {})
            cost_analysis = data.get('cost_analysis', {})
            print(f"\n{'='*60}", file=sys.stderr)
            print("【AI认识论】任务后记录完成", file=sys.stderr)
            print(f"{'='*60}", file=sys.stderr)
            print(f"验证结果: {'通过' if verification.get('success') else '失败'}", file=sys.stderr)
            print(f"本次消耗: {cost_analysis.get('actual_cost', 'N/A')} tokens", file=sys.stderr)
            print(f"建议: {data.get('next_action', 'N/A')}", file=sys.stderr)
            print(f"{'='*60}\n", file=sys.stderr)


# 全局钩子实例（单例）
_longxia_hook = None

def get_hook() -> LongxiaHook:
    """获取全局钩子实例"""
    global _longxia_hook
    if _longxia_hook is None:
        _longxia_hook = LongxiaHook()
    return _longxia_hook


def pre_task_hook(task_description: str) -> Dict:
    """便捷函数：任务前钩子"""
    return get_hook().pre_task(task_description)

def post_task_hook(success: bool, solution: str = None, tokens: int = 0) -> Dict:
    """便捷函数：任务后钩子"""
    return get_hook().post_task(success, solution, tokens)


# 装饰器模式（用于包装函数）
def with_longxia_experience(func):
    """
    装饰器：自动在函数执行前后触发认识论
    
    用法：
        @with_longxia_experience
        def my_task():
            # 任务逻辑
            return {'success': True, 'solution': '...', 'tokens': 500}
    """
    def wrapper(*args, **kwargs):
        hook = get_hook()
        
        # 任务前
        task_desc = f"{func.__name__}: {str(args)}"
        pre_result = hook.pre_task(task_desc)
        
        # 执行任务
        try:
            result = func(*args, **kwargs)
            success = result.get('success', True) if isinstance(result, dict) else True
            solution = result.get('solution') if isinstance(result, dict) else None
            tokens = result.get('tokens', 0) if isinstance(result, dict) else 0
        except Exception as e:
            success = False
            solution = None
            tokens = 0
            error = str(e)
            hook.post_task(success, solution, tokens, error)
            raise
        
        # 任务后
        hook.post_task(success, solution, tokens)
        
        return result
    
    return wrapper


if __name__ == '__main__':
    # 测试
    hook = LongxiaHook()
    
    print("测试 pre_task...")
    result = hook.pre_task("测试任务：读取桌面文件")
    print(f"Result: {json.dumps(result, ensure_ascii=False, indent=2)}")
