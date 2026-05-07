"""
进程管理工具
提供跨平台的进程树管理功能
"""
import os
import sys
import signal
import subprocess
import time
from typing import List, Optional


def kill_process_tree(pid: int, timeout: int = 10) -> bool:
    """
    杀死进程及其所有子进程

    Args:
        pid: 进程 ID
        timeout: 等待超时时间（秒）

    Returns:
        是否成功杀死
    """
    if sys.platform == 'win32':
        return _kill_process_tree_windows(pid, timeout)
    else:
        return _kill_process_tree_unix(pid, timeout)


def _kill_process_tree_windows(pid: int, timeout: int) -> bool:
    """Windows 平台杀死进程树"""
    try:
        # 使用 taskkill 命令杀死整个进程树
        result = subprocess.run(
            ['taskkill', '/F', '/T', '/PID', str(pid)],
            capture_output=True,
            timeout=timeout
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        return False
    except Exception:
        return False


def _kill_process_tree_unix(pid: int, timeout: int) -> bool:
    """Unix 平台杀死进程树"""
    try:
        # 先尝试优雅终止
        try:
            pgid = os.getpgid(pid)
            os.killpg(pgid, signal.SIGTERM)
        except OSError:
            os.kill(pid, signal.SIGTERM)

        # 等待进程终止
        start = time.time()
        while time.time() - start < timeout:
            try:
                os.kill(pid, 0)  # 检查进程是否存在
                time.sleep(0.1)
            except OSError:
                return True  # 进程已终止

        # 超时后强制杀死
        try:
            pgid = os.getpgid(pid)
            os.killpg(pgid, signal.SIGKILL)
        except OSError:
            os.kill(pid, signal.SIGKILL)

        return True
    except Exception:
        return False


def get_process_children(pid: int) -> List[int]:
    """
    获取进程的所有子进程 PID

    Args:
        pid: 进程 ID

    Returns:
        子进程 PID 列表
    """
    children = []

    if sys.platform == 'win32':
        try:
            result = subprocess.run(
                ['wmic', 'process', 'where', f'ParentProcessId={pid}',
                 'get', 'ProcessId'],
                capture_output=True,
                text=True
            )
            for line in result.stdout.strip().split('\n'):
                line = line.strip()
                if line and line != 'ProcessId':
                    try:
                        children.append(int(line))
                    except ValueError:
                        pass
        except Exception:
            pass
    else:
        try:
            result = subprocess.run(
                ['pgrep', '-P', str(pid)],
                capture_output=True,
                text=True
            )
            for line in result.stdout.strip().split('\n'):
                if line:
                    try:
                        children.append(int(line))
                    except ValueError:
                        pass
        except Exception:
            pass

    return children


def is_process_alive(pid: int) -> bool:
    """
    检查进程是否存活

    Args:
        pid: 进程 ID

    Returns:
        进程是否存活
    """
    if sys.platform == 'win32':
        try:
            result = subprocess.run(
                ['tasklist', '/FI', f'PID eq {pid}', '/NH'],
                capture_output=True,
                text=True
            )
            return str(pid) in result.stdout
        except Exception:
            return False
    else:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


def wait_for_process(pid: int, timeout: float = 10.0) -> bool:
    """
    等待进程结束

    Args:
        pid: 进程 ID
        timeout: 超时时间（秒）

    Returns:
        进程是否在超时前结束
    """
    start = time.time()
    while time.time() - start < timeout:
        if not is_process_alive(pid):
            return True
        time.sleep(0.1)
    return False
