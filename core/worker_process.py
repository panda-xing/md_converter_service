"""
Worker 进程模块
在独立子进程中执行 GPU 任务，确保资源隔离
"""
import os
import sys
import signal
import time
from multiprocessing import Queue
from typing import Optional, Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class WorkerCommand(Enum):
    """Worker 命令类型"""
    EXECUTE = "execute"      # 执行任务
    CANCEL = "cancel"        # 取消任务
    SHUTDOWN = "shutdown"    # 关闭 worker


class WorkerState(Enum):
    """Worker 状态"""
    IDLE = "idle"
    BUSY = "busy"
    STOPPING = "stopping"
    STOPPED = "stopped"


@dataclass
class WorkerTask:
    """Worker 任务数据"""
    task_id: str
    file_md5: str
    input_path: str
    output_dir: str
    file_ext: str


@dataclass
class ProgressReport:
    """进度报告"""
    task_id: str
    file_md5: str
    progress: int      # 0-100
    step: str
    status: str        # processing, completed, failed, cancelled


@dataclass
class TaskResult:
    """任务结果"""
    task_id: str
    file_md5: str
    success: bool
    output_path: Optional[str] = None
    error_message: Optional[str] = None


def worker_main(task_queue: Queue, progress_queue: Queue, control_queue: Queue,
                config_dict: dict):
    """
    Worker 进程主函数

    Args:
        task_queue: 接收任务的队列
        progress_queue: 上报进度的队列
        control_queue: 接收控制命令的队列
        config_dict: 配置字典（序列化后的配置）
    """
    # 设置进程名（如果可用）
    try:
        import setproctitle
        setproctitle.setproctitle("converter-worker")
    except ImportError:
        pass

    # 设置信号处理
    def signal_handler(signum, frame):
        _cleanup_and_exit(progress_queue, "收到终止信号")

    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    state = WorkerState.IDLE
    current_task: Optional[WorkerTask] = None
    cancelled = False

    # 设置 CUDA 环境变量
    os.environ['CUDA_VISIBLE_DEVICES'] = config_dict.get('cuda_device', '0')
    os.environ['TF_FORCE_GPU_ALLOW_GROWTH'] = 'true'

    # 延迟导入转换器（在子进程中导入）
    converters_module = None

    def progress_callback_wrapper(task_id: str, file_md5: str, progress: int, step: str):
        """进度回调函数包装器"""
        try:
            progress_queue.put(ProgressReport(
                task_id=task_id,
                file_md5=file_md5,
                progress=progress,
                step=step,
                status="processing"
            ))
        except Exception:
            pass

    print(f"[Worker] 进程启动 PID: {os.getpid()}")

    try:
        while state != WorkerState.STOPPED:
            # 检查控制命令
            try:
                cmd = control_queue.get_nowait()
                if cmd == WorkerCommand.CANCEL:
                    cancelled = True
                    print(f"[Worker] 收到取消命令")
                elif cmd == WorkerCommand.SHUTDOWN:
                    state = WorkerState.STOPPING
                    print(f"[Worker] 收到关闭命令")
                    break
            except Exception:
                pass

            if state == WorkerState.IDLE:
                # 尝试获取任务
                try:
                    task = task_queue.get(timeout=1.0)
                    state = WorkerState.BUSY
                    current_task = task
                    cancelled = False
                    print(f"[Worker] 开始处理任务: {task.task_id}")
                except Exception:
                    continue

            elif state == WorkerState.BUSY:
                # 执行任务
                try:
                    result = _execute_task(
                        current_task,
                        progress_callback_wrapper,
                        lambda: cancelled,
                        config_dict,
                        converters_module
                    )

                    # 发送结果
                    progress_queue.put(TaskResult(
                        task_id=current_task.task_id,
                        file_md5=current_task.file_md5,
                        success=result["success"],
                        output_path=result.get("output_path"),
                        error_message=result.get("error_message")
                    ))

                    if result["success"]:
                        print(f"[Worker] 任务完成: {current_task.task_id}")
                    else:
                        print(f"[Worker] 任务失败: {result.get('error_message')}")

                except Exception as e:
                    error_msg = str(e)
                    print(f"[Worker] 任务异常: {error_msg}")
                    progress_queue.put(TaskResult(
                        task_id=current_task.task_id,
                        file_md5=current_task.file_md5,
                        success=False,
                        error_message=error_msg
                    ))

                state = WorkerState.IDLE
                current_task = None

    except Exception as e:
        print(f"[Worker] 进程异常: {e}")

    finally:
        state = WorkerState.STOPPED
        print("[Worker] 进程退出")


def _execute_task(task: WorkerTask,
                  progress_callback: Callable,
                  is_cancelled: Callable,
                  config_dict: dict,
                  converters_module) -> dict:
    """
    执行单个转换任务

    包含两步：
    1. Office 文档 → PDF (如果需要)
    2. PDF → Markdown
    """
    # 延迟导入转换器模块
    if converters_module is None:
        import sys
        import os
        # 确保能找到父模块 (converter_service 目录)
        current_file = os.path.abspath(__file__)
        # current_file: converter_service/core/worker_process.py
        core_dir = os.path.dirname(current_file)           # core/
        project_dir = os.path.dirname(core_dir)            # converter_service/
        parent_dir = os.path.dirname(project_dir)          # converter_service 的父目录

        # 添加父目录到 sys.path，使得 'from converter_service.config' 可以工作
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)

        # 使用绝对导入
        from converter_service.converters import convert_office_to_pdf, convert_pdf_to_md
        converters_module = (convert_office_to_pdf, convert_pdf_to_md)
    else:
        convert_office_to_pdf, convert_pdf_to_md = converters_module

    input_path = task.input_path
    output_dir = task.output_dir
    ext = task.file_ext.lower()
    pdf_path = None

    # 获取配置
    word_exts = set(config_dict.get('word_exts', []))
    ppt_exts = set(config_dict.get('ppt_exts', []))

    # 步骤1: Office 转 PDF
    if ext in word_exts or ext in ppt_exts:
        if is_cancelled():
            return {"success": False, "error_message": "任务已取消"}

        pdf_path = os.path.join(output_dir, f"{Path(input_path).stem}.pdf")

        def office_progress(p: int, step: str):
            overall = int(p * 0.2)
            progress_callback(task.task_id, task.file_md5, overall, step)

        success = convert_office_to_pdf(input_path, pdf_path, office_progress)
        if not success:
            return {"success": False, "error_message": "Office 文档转 PDF 失败"}
    else:
        pdf_path = input_path

    if is_cancelled():
        return {"success": False, "error_message": "任务已取消"}

    # 步骤2: PDF 转 Markdown
    md_output_dir = os.path.join(output_dir, Path(input_path).stem)
    os.makedirs(md_output_dir, exist_ok=True)

    def mineru_progress(p: int, step: str):
        overall = 20 + int(p * 0.8)
        progress_callback(task.task_id, task.file_md5, overall, step)

    # 使用同步方式调用 MinerU
    success, result = convert_pdf_to_md(pdf_path, md_output_dir, mineru_progress)

    if success:
        return {"success": True, "output_path": md_output_dir}
    else:
        return {"success": False, "error_message": result}


def _cleanup_and_exit(progress_queue: Queue, reason: str):
    """清理并退出"""
    print(f"[Worker] 清理退出: {reason}")
    try:
        progress_queue.close()
    except Exception:
        pass
    sys.exit(0)
