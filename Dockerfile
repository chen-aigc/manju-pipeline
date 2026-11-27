# AI 漫剧自动化生产管线 · Docker 镜像
#
# 构建：
#     docker build -t manju:latest .
#
# 运行（最简）：
#     docker run --rm -p 8501:8501 \
#       -e ARK_API_KEY=your_key \
#       -e VOLC_TTS_TOKEN=your_token \
#       -v D:/deepseek文件区/manju/projects:/app/projects \
#       manju:latest
#
# 运行（带本地向量模型，语义检索才有精度）：
#     docker run --rm -p 8501:8501 \
#       -e ARK_API_KEY=... \
#       -e EMBEDDING_PROVIDER=local \
#       -v D:/deepseek文件区/manju/projects:/app/projects \
#       -v D:/deepseek文件区/manju/models:/app/models \
#       manju:latest
#
# 为什么模型不打进镜像：
#     bge 100MB + CLIP 700MB + ArcFace 100MB ≈ 900MB，
#     全部塞进镜像会让镜像膨胀到 1.5GB 以上，构建和分发都变慢。
#     挂载 models/ 目录，模型只下一次，多个容器共用。

FROM python:3.12-slim

# 不装系统 ffmpeg。
#
# 原因：tts.ffmpeg_path() 优先用 imageio-ffmpeg 自带的二进制，
# 而 imageio-ffmpeg 在 requirements 里由 pip 安装。少一个 apt 层，
# 构建时不用去 deb.debian.org 拉索引（实测那一步在国内网络下会卡几分钟）。
#
# 也不再装 libgl1 / libglib2.0-0：它们是 opencv 的运行依赖，
# 而 requirements 里没有 opencv。真要启用 ArcFace 人脸校验时，
# 再加一层 apt 装 opencv 的依赖即可。

WORKDIR /app

# ---- 依赖层（单独一层，改代码不会导致重装依赖）----
COPY requirements.txt .
#
# PIP_INDEX：默认走官方 PyPI。国内网络下 pip 解析依赖（每个包都请求一次
# 元数据）可能要好几分钟，换成国内镜像会快很多：
#     docker build --build-arg PIP_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple -t manju:latest .
ARG PIP_INDEX=""
RUN pip install --no-cache-dir \
        ${PIP_INDEX:+-i $PIP_INDEX} \
        -r requirements.txt

# ---- 代码层 ----
COPY src/ ./src/
COPY 启动.py 停止.py 安装.py 打包迁移.py ./
COPY .env.example ./.env.example

# 项目数据目录（运行时挂载覆盖）
RUN mkdir -p /app/projects /app/models /app/output /app/logs

ENV PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    ST_CACHE_DIR=/app/models \
    INSIGHTFACE_HOME=/app/models

EXPOSE 8501

# 健康检查：服务起来 40 秒后才开始探，每 30 秒一次
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8501/api/health',timeout=3).status==200 else 1)" \
    || exit 1

CMD ["python", "-m", "uvicorn", "manju.web.server:app", \
     "--host", "0.0.0.0", "--port", "8501", "--log-level", "warning"]
