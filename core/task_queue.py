"""
任务队列
管理待执行的任务，保证 MinerU 串行执行
"""
import asyncio
from typing import Callable, Optional
from collections import deque
from dataclasses import dataclass


@dataclass
class QueuedTask:
    """队列中的任务"""
    task_id: str
    files: list  # List[FileTaskInfo]
    input_paths: list  # List[str]
    output_dir: str


class TaskQueue:
    """任务队列 - FIFO，保证 MinerU 串行执行"""

    def __init__(self):
        self.queue: deque[QueuedTask] = deque()
        self.is_processing: bool = False
        self._current_task: Optional[QueuedTask] = None
        self._on_task_complete: Optional[Callable] = None

    def set_task_complete_callback(self, callback: Callable):
        """设置任务完成回调"""
        self._on_task_complete = callback

    def enqueue(self, task: QueuedTask) -> int:
        """
        将任务加入队列

        Returns:
            队列中等待的任务数
        """
        self.queue.append(task)
        return len(self.queue) - 1

    def dequeue(self) -> Optional[QueuedTask]:
        """取出下一个任务"""
        if self.queue:
            self._current_task = self.queue.popleft()
            return self._current_task
        return None

    def peek(self) -> Optional[QueuedTask]:
        """查看队首任务（不移除）"""
        if self.queue:
            return self.queue[0]
        return None

    @property
    def current_task(self) -> Optional[QueuedTask]:
        """当前正在执行的任务"""
        return self._current_task

    @property
    def queue_length(self) -> int:
        """队列长度"""
        return len(self.queue)

    def clear(self):
        """清空队列"""
        self.queue.clear()

    def remove(self, task_id: str) -> bool:
        """从队列中移除指定任务"""
        for i, task in enumerate(self.queue):
            if task.task_id == task_id:
                del self.queue[i]
                return True
        return False

    def get_position(self, task_id: str) -> int:
        """获取任务在队列中的位置（从0开始）"""
        for i, task in enumerate(self.queue):
            if task.task_id == task_id:
                return i
        return -1
