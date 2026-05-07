"""
Office 文档转 PDF 转换器
支持 Word 和 PPT 文件
"""
import os
import sys
import subprocess
from pathlib import Path
from typing import Optional, Callable

from converter_service.config import settings


class OfficeToPdfConverter:
    """Office 转 PDF 转换器"""

    def __init__(self):
        self.word_exts = settings.WORD_EXTS
        self.ppt_exts = settings.PPT_EXTS
        self.timeout = settings.OFFICE_TIMEOUT
        self.libreoffice_paths = settings.LIBREOFFICE_PATHS

    def is_word(self, ext: str) -> bool:
        """判断是否为 Word 文档"""
        return ext.lower() in self.word_exts

    def is_ppt(self, ext: str) -> bool:
        """判断是否为 PPT 文档"""
        return ext.lower() in self.ppt_exts

    def convert(self, input_path: str, output_path: str,
                progress_callback: Callable[[int, str], None] = None) -> bool:
        """
        转换 Office 文档为 PDF

        Args:
            input_path: 输入文件路径
            output_path: 输出 PDF 路径
            progress_callback: 进度回调函数 (progress, step)

        Returns:
            转换是否成功
        """
        ext = Path(input_path).suffix.lower()

        if ext not in self.word_exts and ext not in self.ppt_exts:
            raise ValueError(f"不支持的文件类型: {ext}")

        # 尝试使用 Office COM
        if sys.platform == 'win32' and settings.OFFICE_METHOD in ['auto', 'office']:
            if progress_callback:
                progress_callback(10, "使用 Microsoft Office 转换...")
            if self._convert_with_office_com(input_path, output_path):
                if progress_callback:
                    progress_callback(100, "Office 转换完成")
                return True

        # 尝试使用 LibreOffice
        if settings.OFFICE_METHOD in ['auto', 'libreoffice']:
            if progress_callback:
                progress_callback(10, "使用 LibreOffice 转换...")
            if self._convert_with_libreoffice(input_path, output_path):
                if progress_callback:
                    progress_callback(100, "LibreOffice 转换完成")
                return True

        return False

    def _convert_with_office_com(self, input_path: str, output_path: str) -> bool:
        """使用 Microsoft Office COM 接口转换 (仅Windows)"""
        if sys.platform != 'win32':
            return False

        try:
            import win32com.client
        except ImportError:
            return False

        input_path = os.path.abspath(input_path)
        ext = Path(input_path).suffix.lower()

        try:
            if ext in self.word_exts:
                word = win32com.client.Dispatch('Word.Application')
                word.Visible = False
                doc = word.Documents.Open(input_path)
                doc.SaveAs(output_path, FileFormat=17)  # wdFormatPDF
                doc.Close()
                word.Quit()
                return True

            elif ext in self.ppt_exts:
                ppt = win32com.client.Dispatch('PowerPoint.Application')
                presentation = ppt.Presentations.Open(input_path, WithWindow=False)
                presentation.SaveAs(output_path, FileFormat=32)  # ppSaveAsPDF
                presentation.Close()
                ppt.Quit()
                return True

        except Exception as e:
            print(f"Office COM 转换失败: {e}")
            return False

        return False

    def _convert_with_libreoffice(self, input_path: str, output_path: str) -> bool:
        """使用 LibreOffice 命令行转换"""
        # 查找 LibreOffice
        libreoffice_cmd = None
        for path in self.libreoffice_paths:
            if os.path.exists(path):
                libreoffice_cmd = path
                break
            try:
                subprocess.run(['where', path], capture_output=True, check=True)
                libreoffice_cmd = path
                break
            except:
                continue

        if not libreoffice_cmd:
            return False

        try:
            output_dir = os.path.dirname(output_path)
            os.makedirs(output_dir, exist_ok=True)

            cmd = [libreoffice_cmd, '--headless', '--convert-to', 'pdf',
                   '--outdir', output_dir, os.path.abspath(input_path)]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout
            )

            # LibreOffice 输出的是原文件名，需要重命名
            original_output = os.path.join(output_dir, Path(input_path).stem + '.pdf')
            if original_output != output_path and os.path.exists(original_output):
                os.rename(original_output, output_path)

            return os.path.exists(output_path)

        except subprocess.TimeoutExpired:
            return False
        except Exception as e:
            print(f"LibreOffice 转换失败: {e}")
            return False


def convert_office_to_pdf(input_path: str, output_path: str,
                          progress_callback: Callable[[int, str], None] = None) -> bool:
    """
    便捷函数：转换 Office 文档为 PDF
    """
    converter = OfficeToPdfConverter()
    return converter.convert(input_path, output_path, progress_callback)
