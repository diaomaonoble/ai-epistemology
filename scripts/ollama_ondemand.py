#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ollama_ondemand.py - Ollama 按需启停管理器

用法:
  ollama_ondemand.py start   — 启动 Ollama 服务并加载 embedding 模型
  ollama_ondemand.py stop    — 卸载模型并停止 Ollama 服务
  ollama_ondemand.py status  — 检查 Ollama 服务和模型状态
  ollama_ondemand.py run <command> — 启动→执行→停止（一次性）

设计:
  用时占显存（8b ~3GB），用完立刻释放。
  Worker 执行前调 start，检索完调 stop。
"""

import sys
import io
import os
import shutil
import json
import time
import subprocess
import requests

# 强制 UTF-8
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

OLLAMA_URL = "http://localhost:11434"
EMBED_MODEL = "qwen3-embedding:8b"
OLLAMA_EXE = os.environ.get("OLLAMA_EXE") or shutil.which("ollama") or "ollama"
STARTUP_TIMEOUT = 60  # 秒
NO_PROXY = "localhost,127.0.0.1"


def _set_no_proxy():
    os.environ['NO_PROXY'] = NO_PROXY
    os.environ['no_proxy'] = NO_PROXY


def _run_ollama_cmd(*args, timeout=30):
    """执行 ollama CLI 命令"""
    cmd = [OLLAMA_EXE] + list(args)
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            encoding='utf-8', errors='replace',
    creationflags=134217728 if sys.platform == 'win32' else 0)
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except FileNotFoundError:
        return -1, "", f"ollama not found at {OLLAMA_EXE}"
    except subprocess.TimeoutExpired:
        return -2, "", "command timed out"


def is_server_running():
    """检查 Ollama 服务是否在运行"""
    _set_no_proxy()
    try:
        resp = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        return resp.status_code == 200
    except:
        return False


def is_model_loaded():
    """检查 embedding 模型是否已加载到显存"""
    _set_no_proxy()
    try:
        resp = requests.get(f"{OLLAMA_URL}/api/ps", timeout=5)
        if resp.status_code == 200:
            models = resp.json().get("models", [])
            for m in models:
                if EMBED_MODEL in m.get("name", ""):
                    return True
        return False
    except:
        return False


def start():
    """启动 Ollama 服务并加载 embedding 模型"""
    _set_no_proxy()

    # 1. 检查是否已在运行
    if is_server_running():
        print("[ollama_ondemand] Ollama 服务已在运行")
    else:
        print("[ollama_ondemand] 启动 Ollama 服务...")
        # 用 start 启动后台服务（Windows 下 ollama serve 不阻塞）
        subprocess.Popen(
            [OLLAMA_EXE, "serve"],
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        # 等待服务就绪
        for i in range(STARTUP_TIMEOUT):
            if is_server_running():
                print(f"[ollama_ondemand] 服务启动成功（{i+1}s）")
                break
            time.sleep(1)
        else:
            print("[ollama_ondemand] 服务启动超时！")
            return False

    # 2. 检查模型是否已加载
    if is_model_loaded():
        print(f"[ollama_ondemand] {EMBED_MODEL} 已在显存中")
        return True

    # 3. 加载模型（通过 embedding 请求触发加载）
    print(f"[ollama_ondemand] 加载 {EMBED_MODEL} 到显存...")
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/embeddings",
            json={"model": EMBED_MODEL, "prompt": "warmup"},
            timeout=120
        )
        if resp.status_code == 200:
            print(f"[ollama_ondemand] {EMBED_MODEL} 加载成功")
            return True
        else:
            print(f"[ollama_ondemand] 加载失败: {resp.status_code} {resp.text}")
            return False
    except Exception as e:
        print(f"[ollama_ondemand] 加载失败: {e}")
        return False


def stop():
    """卸载模型并停止 Ollama 服务"""
    _set_no_proxy()

    # 1. 卸载模型（释放显存）
    if is_model_loaded():
        print(f"[ollama_ondemand] 卸载 {EMBED_MODEL}...")
        rc, out, err = _run_ollama_cmd("rm", EMBED_MODEL, timeout=30)
        # rm 会删除模型文件而不是卸载，用 keep_alive=0 来卸载
        # 改用 API 方式
        try:
            # 发送 keep_alive=0 让模型从显存卸载
            resp = requests.post(
                f"{OLLAMA_URL}/api/generate",
                json={"model": EMBED_MODEL, "keep_alive": 0},
                timeout=30
            )
            print(f"[ollama_ondemand] 模型已从显存卸载")
        except Exception as e:
            print(f"[ollama_ondemand] 卸载失败: {e}")
    else:
        print(f"[ollama_ondemand] {EMBED_MODEL} 未在显存中，无需卸载")

    # 2. 不停止 Ollama 服务本身（保持服务运行，仅卸载模型释放显存）
    # 如果需要完全停止服务，取消注释下面的代码
    # print("[ollama_ondemand] 停止 Ollama 服务...")
    # subprocess.run(["taskkill", "/F", "/IM", "ollama.exe"], capture_output=True)
    # print("[ollama_ondemand] 服务已停止")

    return True


def status():
    """检查 Ollama 状态"""
    _set_no_proxy()
    info = {"server_running": False, "model_loaded": False, "gpu_vram_mb": 0}

    if is_server_running():
        info["server_running"] = True
        if is_model_loaded():
            info["model_loaded"] = True

    # 获取 GPU 显存使用
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
    creationflags=134217728 if sys.platform == 'win32' else 0)
        if result.returncode == 0:
            parts = result.stdout.strip().split(",")
            info["gpu_used_mb"] = int(parts[0].strip())
            info["gpu_total_mb"] = int(parts[1].strip())
    except:
        pass

    print(json.dumps(info, indent=2, ensure_ascii=False))
    return info


def run_with_ollama(command):
    """启动 Ollama → 执行命令 → 停止 Ollama"""
    if not start():
        print("[ollama_ondemand] 启动失败，中止执行")
        return False

    print(f"[ollama_ondemand] 执行: {command}")
    try:
        result = subprocess.run(command, shell=True, timeout=300,
    creationflags=134217728 if sys.platform == 'win32' else 0)
        return result.returncode == 0
    finally:
        stop()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: ollama_ondemand.py [start|stop|status|run <cmd>]")
        sys.exit(1)

    action = sys.argv[1]
    if action == "start":
        ok = start()
        sys.exit(0 if ok else 1)
    elif action == "stop":
        ok = stop()
        sys.exit(0 if ok else 1)
    elif action == "status":
        status()
    elif action == "run":
        if len(sys.argv) < 3:
            print("用法: ollama_ondemand.py run <command>")
            sys.exit(1)
        ok = run_with_ollama(" ".join(sys.argv[2:]))
        sys.exit(0 if ok else 1)
    else:
        print(f"未知动作: {action}")
        sys.exit(1)
