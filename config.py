"""
配置文件
"""
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Set
import os


class Settings(BaseSettings):
    # 服务配置
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = False

    # 路径配置
    BASE_DIR: str = Field(default_factory=lambda: os.path.dirname(os.path.abspath(__file__)))
    STORAGE_PATH: str = Field(default_factory=lambda: os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage"))
    UPLOAD_PATH: str = Field(default_factory=lambda: os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage", "uploads"))
    TASK_PATH: str = Field(default_factory=lambda: os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage", "tasks"))
    RESULT_PATH: str = Field(default_factory=lambda: os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage", "results"))
    CACHE_PATH: str = Field(default_factory=lambda: os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage", "cache"))

    # MinerU 配置
    MINERU_EXE: str = r"C:\ProgramData\miniconda3\envs\mineru\Scripts\mineru.exe"
    MINERU_TIMEOUT: int = 1800  # 30分钟超时

    # Office 转换配置
    OFFICE_TIMEOUT: int = 300  # 5分钟超时
    OFFICE_METHOD: str = "auto"  # auto, office, libreoffice

    # LibreOffice 路径 (可选)
    LIBREOFFICE_PATHS: list = [
        'libreoffice', 'soffice',
        r'C:\Program Files\LibreOffice\program\soffice.exe',
        r'C:\Program Files (x86)\LibreOffice\program\soffice.exe',
        '/usr/bin/libreoffice', '/usr/bin/soffice',
        '/Applications/LibreOffice.app/Contents/MacOS/soffice',
    ]

    # 超时配置
    TASK_TIMEOUT: int = 1800  # 30分钟总超时

    # 清理配置
    RESULT_EXPIRE_HOURS: int = 24  # 结果文件保留24小时
    CACHE_EXPIRE_HOURS: int = 72   # 缓存保留72小时

    # 文件类型配置
    WORD_EXTS: Set[str] = {'.doc', '.docx', '.docm', '.dot', '.dotx', '.dotm'}
    PPT_EXTS: Set[str] = {'.ppt', '.pptx', '.pptm', '.pot', '.potx', '.potm', '.pps', '.ppsx', '.ppsm'}
    PDF_EXTS: Set[str] = {'.pdf'}
    ARCHIVE_EXTS: Set[str] = {'.zip', '.rar', '.7z'}

    # 数据库配置
    DB_PATH: str = Field(default_factory=lambda: os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage", "cache.db"))

    @property
    def CONVERTIBLE_EXTS(self) -> Set[str]:
        """所有可转换的文件扩展名"""
        return self.WORD_EXTS | self.PPT_EXTS | self.PDF_EXTS

    def ensure_dirs(self):
        """确保所有必要目录存在"""
        for path in [self.STORAGE_PATH, self.UPLOAD_PATH, self.TASK_PATH, self.RESULT_PATH, self.CACHE_PATH]:
            os.makedirs(path, exist_ok=True)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
settings.ensure_dirs()
