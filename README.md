# 文档转换服务

基于 FastAPI 的文档转换服务，将 Office 文档（Word/PPT）和 PDF 转换为 Markdown。

## 功能特性

- 支持 Word 文档（.doc, .docx, .docm 等）
- 支持 PPT 文档（.ppt, .pptx, .pptm 等）
- 支持 PDF 文档
- 支持压缩包（.zip, .rar, .7z），自动解压并处理
- 文件缓存去重，避免重复转换
- 实时进度追踪
- 任务队列管理

## 技术架构

- **Office → PDF**: Microsoft Office COM (Windows) 或 LibreOffice
- **PDF → Markdown**: [MinerU](https://github.com/opendatalab/MinerU)
- **任务调度**: 独立子进程执行，确保 GPU 资源可靠释放
- **缓存系统**: SQLite + 文件系统

## 快速开始

### 环境要求

- Python 3.10+
- MinerU 环境（用于 PDF 转换）
- Windows: Microsoft Office 或 LibreOffice

### 安装依赖

```bash
pip install -r requirements.txt
```

### 配置

创建 `.env` 文件（可选）：

```env
# MinerU 路径
MINERU_EXE=C:\ProgramData\miniconda3\envs\mineru\Scripts\mineru.exe

# 转换方式: auto, office, libreoffice
OFFICE_METHOD=auto

# 超时设置
MINERU_TIMEOUT=1800
OFFICE_TIMEOUT=300
```

### 启动服务

```bash
python run_server.py
```

服务默认运行在 http://localhost:8003

## API 接口

### 上传文件

```bash
curl -X POST "http://localhost:8003/api/upload" \
     -F "files=@document.docx"
```

响应：
```json
{
  "task_id": "uuid",
  "message": "任务已创建，共 1 个文件待处理",
  "total_files": 1,
  "cached_files": 0
}
```

### 查询进度

```bash
curl "http://localhost:8003/api/task/{task_id}/progress"
```

### 下载结果

```bash
curl -O "http://localhost:8003/api/task/{task_id}/download"
```

### 取消任务

```bash
curl -X POST "http://localhost:8003/api/task/{task_id}/cancel"
```

### 缓存统计

```bash
curl "http://localhost:8003/api/cache/stats"
```

## 支持的文件类型

| 类型 | 扩展名 |
|------|--------|
| Word | .doc, .docx, .docm, .dot, .dotx, .dotm |
| PPT | .ppt, .pptx, .pptm, .pot, .potx, .potm, .pps, .ppsx, .ppsm |
| PDF | .pdf |
| 压缩包 | .zip, .rar, .7z |

## 项目结构

```
converter_service/
├── api/                    # API 路由
├── cache/                  # 缓存管理
├── converters/             # 转换器
│   ├── office_to_pdf.py   # Office 转 PDF
│   └── pdf_to_md.py       # PDF 转 Markdown
├── core/                   # 核心模块
│   ├── task_manager.py    # 任务管理
│   ├── task_queue.py      # 任务队列
│   ├── gpu_scheduler.py   # GPU 任务调度器
│   └── worker_process.py  # Worker 进程
├── storage/                # 存储目录
│   ├── cache/             # 文件缓存
│   ├── results/           # 转换结果
│   ├── tasks/             # 临时任务文件
│   └── uploads/           # 上传文件
├── utils/                  # 工具函数
├── config.py              # 配置
├── main.py                # FastAPI 应用
└── run_server.py          # 启动脚本
```

## 清理缓存

```bash
python clear_cache.py
```

## 开发

### 运行测试

```bash
python test/test_api.py
```

### 代码风格

项目使用绝对导入，确保模块在子进程中也能正确加载。

## License

MIT
