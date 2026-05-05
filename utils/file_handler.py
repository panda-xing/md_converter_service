"""
文件处理工具
包含解压、打包、MD5计算等功能
"""
import os
import zipfile
import shutil
import tempfile
from pathlib import Path
from typing import List, Tuple, Optional
from dataclasses import dataclass


@dataclass
class FileInfo:
    """文件信息"""
    path: str
    filename: str
    ext: str
    size: int
    md5: Optional[str] = None


class FileHandler:
    """文件处理器"""

    def __init__(self):
        from ..config import settings
        self.settings = settings
        self.archive_exts = settings.ARCHIVE_EXTS
        self.convertible_exts = settings.CONVERTIBLE_EXTS

    def is_archive(self, filename: str) -> bool:
        """判断是否为压缩包"""
        return Path(filename).suffix.lower() in self.archive_exts

    def is_convertible(self, filename: str) -> bool:
        """判断是否为可转换文件"""
        return Path(filename).suffix.lower() in self.convertible_exts

    def get_file_ext(self, filename: str) -> str:
        """获取文件扩展名（小写）"""
        return Path(filename).suffix.lower()

    def extract_archive(self, archive_path: str, target_dir: str) -> List[str]:
        """
        解压压缩包
        返回解压后的文件列表
        """
        ext = self.get_file_ext(archive_path)

        if ext == '.zip':
            return self._extract_zip(archive_path, target_dir)
        elif ext == '.rar':
            return self._extract_rar(archive_path, target_dir)
        elif ext == '.7z':
            return self._extract_7z(archive_path, target_dir)
        else:
            raise ValueError(f"不支持的压缩格式: {ext}")

    def _extract_zip(self, archive_path: str, target_dir: str) -> List[str]:
        """解压ZIP文件"""
        os.makedirs(target_dir, exist_ok=True)
        extracted_files = []

        with zipfile.ZipFile(archive_path, 'r') as zf:
            for member in zf.namelist():
                # 跳过目录
                if member.endswith('/'):
                    continue
                # 解压文件
                source = zf.open(member)
                target_path = os.path.join(target_dir, os.path.basename(member))
                # 防止路径遍历攻击
                target_path = os.path.normpath(target_path)
                if not target_path.startswith(os.path.normpath(target_dir)):
                    continue

                with open(target_path, 'wb') as target:
                    shutil.copyfileobj(source, target)
                extracted_files.append(target_path)

        return extracted_files

    def _extract_rar(self, archive_path: str, target_dir: str) -> List[str]:
        """解压RAR文件"""
        try:
            import rarfile
        except ImportError:
            raise ImportError("请安装 rarfile: pip install rarfile")

        os.makedirs(target_dir, exist_ok=True)
        extracted_files = []

        with rarfile.RarFile(archive_path, 'r') as rf:
            for member in rf.namelist():
                if member.isdir():
                    continue
                rf.extract(member, target_dir)
                extracted_files.append(os.path.join(target_dir, member))

        return extracted_files

    def _extract_7z(self, archive_path: str, target_dir: str) -> List[str]:
        """解压7z文件"""
        try:
            import py7zr
        except ImportError:
            raise ImportError("请安装 py7zr: pip install py7zr")

        os.makedirs(target_dir, exist_ok=True)
        extracted_files = []

        with py7zr.SevenZipFile(archive_path, 'r') as szf:
            szf.extractall(target_dir)
            for name in szf.getnames():
                path = os.path.join(target_dir, name)
                if os.path.isfile(path):
                    extracted_files.append(path)

        return extracted_files

    def create_zip(self, source_dir: str, output_path: str) -> str:
        """
        将目录打包成ZIP
        返回ZIP文件路径
        """
        output_path = os.path.abspath(output_path)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(source_dir):
                for file in files:
                    file_path = os.path.join(root, file)
                    arcname = os.path.relpath(file_path, source_dir)
                    zf.write(file_path, arcname)

        return output_path

    def filter_convertible_files(self, files: List[str]) -> List[FileInfo]:
        """
        筛选可转换的文件
        返回文件信息列表
        """
        result = []
        for file_path in files:
            if self.is_convertible(file_path):
                info = FileInfo(
                    path=file_path,
                    filename=os.path.basename(file_path),
                    ext=self.get_file_ext(file_path),
                    size=os.path.getsize(file_path)
                )
                result.append(info)
        return result

    def get_unique_filename(self, directory: str, filename: str) -> str:
        """获取唯一文件名（避免重名）"""
        base, ext = os.path.splitext(filename)
        counter = 1
        result = filename

        while os.path.exists(os.path.join(directory, result)):
            result = f"{base}_{counter}{ext}"
            counter += 1

        return result

    def safe_delete(self, path: str) -> bool:
        """安全删除文件或目录"""
        try:
            if os.path.isfile(path):
                os.remove(path)
            elif os.path.isdir(path):
                shutil.rmtree(path)
            return True
        except Exception:
            return False

    def get_directory_size(self, directory: str) -> int:
        """获取目录大小（字节）"""
        total_size = 0
        for root, dirs, files in os.walk(directory):
            for file in files:
                file_path = os.path.join(root, file)
                total_size += os.path.getsize(file_path)
        return total_size

    def format_size(self, size_bytes: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.2f} TB"


async def save_upload_file(file_content: bytes, filename: str, target_dir: str) -> str:
    """
    保存上传的文件
    返回保存后的文件路径
    """
    os.makedirs(target_dir, exist_ok=True)
    # 获取唯一文件名
    handler = FileHandler()
    unique_name = handler.get_unique_filename(target_dir, filename)
    file_path = os.path.join(target_dir, unique_name)

    with open(file_path, 'wb') as f:
        f.write(file_content)

    return file_path
