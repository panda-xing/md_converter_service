"""
PDF 转 Markdown 转换器
使用 MinerU 进行转换
"""
import os
import re
import subprocess
import asyncio
from pathlib import Path
from typing import Optional, Callable, Tuple
from dataclasses import dataclass
from enum import Enum

from converter_service.config import settings


class MinerUStage(Enum):
    """MinerU 处理阶段"""
    INIT = "init"
    PREDICT = "predict"
    MFD = "mfd"
    MFR = "mfr"
    OCR = "ocr"
    COMPLETE = "complete"


@dataclass
class MinerUProgress:
    """MinerU 进度信息"""
    stage: MinerUStage
    stage_progress: int
    overall_progress: int
    current_step: str


class MinerUProgressParser:
    """MinerU 进度解析器"""

    # 阶段权重 (起始, 结束)
    STAGE_WEIGHTS = {
        MinerUStage.INIT: (0, 10),
        MinerUStage.PREDICT: (10, 50),
        MinerUStage.MFD: (50, 65),
        MinerUStage.MFR: (65, 80),
        MinerUStage.OCR: (80, 100),
    }

    # tqdm 进度条正则
    TQDM_PATTERN = re.compile(
        r'^(Predict|MFD Predict|MFR Predict|OCR-det):\s+'
        r'(\d+)%\|.*?\|\s+(\d+)/(\d+)'
    )

    # 初始化阶段日志模式
    INIT_PATTERNS = {
        'vlm_engine': re.compile(r'Using transformers as the inference engine'),
        'batch_size': re.compile(r'gpu_memory:.*batch_size:'),
        'model_loaded': re.compile(r'get transformers predictor cost:'),
        'batch_ratio': re.compile(r'hybrid batch ratio'),
    }

    def __init__(self):
        self.current_stage = MinerUStage.INIT
        self.init_steps_completed = set()

    def parse_line(self, line: str) -> Optional[MinerUProgress]:
        """解析单行日志，返回进度信息"""
        line = line.strip()

        # 1. 检查初始化阶段
        if self.current_stage == MinerUStage.INIT:
            result = self._parse_init_stage(line)
            if result:
                return result

        # 2. 检查完成标志
        if '✓ 完成:' in line or 'local output dir is' in line:
            self.current_stage = MinerUStage.COMPLETE
            return MinerUProgress(
                stage=MinerUStage.COMPLETE,
                stage_progress=100,
                overall_progress=100,
                current_step="处理完成"
            )

        # 3. 解析 tqdm 进度条
        tqdm_match = self.TQDM_PATTERN.match(line)
        if tqdm_match:
            return self._parse_tqdm_progress(
                stage_name=tqdm_match.group(1),
                percent=int(tqdm_match.group(2)),
                current=int(tqdm_match.group(3)),
                total=int(tqdm_match.group(4))
            )

        return None

    def _parse_init_stage(self, line: str) -> Optional[MinerUProgress]:
        """解析初始化阶段"""
        for step_name, pattern in self.INIT_PATTERNS.items():
            if pattern.search(line) and step_name not in self.init_steps_completed:
                self.init_steps_completed.add(step_name)
                init_progress = len(self.init_steps_completed) * 25

                if len(self.init_steps_completed) >= 4:
                    self.current_stage = MinerUStage.PREDICT

                return MinerUProgress(
                    stage=MinerUStage.INIT,
                    stage_progress=init_progress,
                    overall_progress=int(init_progress * 0.1),
                    current_step=f"初始化: {step_name}"
                )
        return None

    def _parse_tqdm_progress(self, stage_name: str, percent: int,
                              current: int, total: int) -> MinerUProgress:
        """解析 tqdm 进度条"""
        stage_map = {
            'Predict': MinerUStage.PREDICT,
            'MFD Predict': MinerUStage.MFD,
            'MFR Predict': MinerUStage.MFR,
            'OCR-det': MinerUStage.OCR,
        }

        stage = stage_map.get(stage_name, self.current_stage)
        self.current_stage = stage

        stage_range = self.STAGE_WEIGHTS[stage]
        stage_weight = stage_range[1] - stage_range[0]
        overall = stage_range[0] + int(percent * stage_weight / 100)

        step_desc = {
            MinerUStage.PREDICT: f"VLM分析: {current}/{total} 页",
            MinerUStage.MFD: f"公式检测: {current}/{total}",
            MinerUStage.MFR: f"公式识别: {current}/{total}",
            MinerUStage.OCR: f"OCR识别: {current}/{total} 页",
        }

        return MinerUProgress(
            stage=stage,
            stage_progress=percent,
            overall_progress=overall,
            current_step=step_desc.get(stage, stage_name)
        )

    def reset(self):
        """重置解析器状态"""
        self.current_stage = MinerUStage.INIT
        self.init_steps_completed.clear()


class PdfToMdConverter:
    """PDF 转 Markdown 转换器"""

    def __init__(self):
        self.mineru_exe = settings.MINERU_EXE
        self.timeout = settings.MINERU_TIMEOUT

    def convert(self, input_path: str, output_dir: str,
                progress_callback: Callable[[int, str], None] = None) -> Tuple[bool, str]:
        """
        同步转换 PDF 为 Markdown

        Args:
            input_path: 输入 PDF 文件路径
            output_dir: 输出目录
            progress_callback: 进度回调函数 (progress, step)

        Returns:
            (成功与否, 输出目录路径或错误信息)
        """
        input_path = os.path.abspath(input_path)
        output_dir = os.path.abspath(output_dir)

        if not os.path.exists(input_path):
            return False, f"文件不存在: {input_path}"

        os.makedirs(output_dir, exist_ok=True)

        cmd = [self.mineru_exe, "-p", input_path, "-o", output_dir]

        # 准备环境变量，确保 CUDA 和 GPU 相关变量正确传递
        env = os.environ.copy()
        # 确保 CUDA 可见
        if 'CUDA_VISIBLE_DEVICES' not in env:
            env['CUDA_VISIBLE_DEVICES'] = '0'
        # 设置 TensorFlow 和 PyTorch 的 GPU 配置
        env['TF_FORCE_GPU_ALLOW_GROWTH'] = 'true'

        try:
            parser = MinerUProgressParser()

            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding='utf-8',
                errors='replace',
                bufsize=1,
                universal_newlines=True,
                env=env,  # 传递完整的环境变量
                cwd=os.path.dirname(self.mineru_exe)  # 设置工作目录
            )

            for line in process.stdout:
                progress = parser.parse_line(line)
                if progress and progress_callback:
                    progress_callback(progress.overall_progress, progress.current_step)

            process.wait()

            if process.returncode == 0:
                if progress_callback:
                    progress_callback(100, "转换完成")
                return True, output_dir
            else:
                return False, f"MinerU 退出码: {process.returncode}"

        except FileNotFoundError:
            return False, f"未找到 MinerU: {self.mineru_exe}"
        except Exception as e:
            return False, f"执行出错: {str(e)}"

    async def convert_async(self, input_path: str, output_dir: str,
                            progress_callback: Callable[[int, str], None] = None) -> Tuple[bool, str]:
        """
        异步转换 PDF 为 Markdown
        """
        input_path = os.path.abspath(input_path)
        output_dir = os.path.abspath(output_dir)

        if not os.path.exists(input_path):
            return False, f"文件不存在: {input_path}"

        os.makedirs(output_dir, exist_ok=True)

        cmd = [self.mineru_exe, "-p", input_path, "-o", output_dir]

        # 准备环境变量，确保 CUDA 和 GPU 相关变量正确传递
        env = os.environ.copy()
        if 'CUDA_VISIBLE_DEVICES' not in env:
            env['CUDA_VISIBLE_DEVICES'] = '0'
        env['TF_FORCE_GPU_ALLOW_GROWTH'] = 'true'

        try:
            parser = MinerUProgressParser()

            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=env,
                cwd=os.path.dirname(self.mineru_exe)
            )

            while True:
                line = await process.stdout.readline()
                if not line:
                    break

                line = line.decode('utf-8', errors='replace')
                progress = parser.parse_line(line)
                if progress and progress_callback:
                    if asyncio.iscoroutinefunction(progress_callback):
                        await progress_callback(progress.overall_progress, progress.current_step)
                    else:
                        progress_callback(progress.overall_progress, progress.current_step)

            await process.wait()

            if process.returncode == 0:
                if progress_callback:
                    if asyncio.iscoroutinefunction(progress_callback):
                        await progress_callback(100, "转换完成")
                    else:
                        progress_callback(100, "转换完成")
                return True, output_dir
            else:
                return False, f"MinerU 退出码: {process.returncode}"

        except FileNotFoundError:
            return False, f"未找到 MinerU: {self.mineru_exe}"
        except asyncio.TimeoutError:
            return False, "转换超时"
        except Exception as e:
            return False, f"执行出错: {str(e)}"


def convert_pdf_to_md(input_path: str, output_dir: str,
                      progress_callback: Callable[[int, str], None] = None) -> Tuple[bool, str]:
    """
    便捷函数：转换 PDF 为 Markdown
    """
    converter = PdfToMdConverter()
    return converter.convert(input_path, output_dir, progress_callback)


async def convert_pdf_to_md_async(input_path: str, output_dir: str,
                                   progress_callback: Callable[[int, str], None] = None) -> Tuple[bool, str]:
    """
    便捷函数：异步转换 PDF 为 Markdown
    """
    converter = PdfToMdConverter()
    return await converter.convert_async(input_path, output_dir, progress_callback)
