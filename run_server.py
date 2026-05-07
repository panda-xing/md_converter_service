"""
启动脚本
"""
import multiprocessing as mp

# Windows 必须在主模块中设置 spawn 启动方式
mp.set_start_method('spawn', force=True)

import sys
import os

# 添加项目父目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from converter_service.main import app
import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8003
    )
