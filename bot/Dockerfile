# 업비트 BTC 자동매매 봇
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Seoul

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY src/ /app/src/
ENV PYTHONPATH=/app/src

# root가 아닌 사용자로 실행. /data(원장·백업)만 쓰기 가능
RUN useradd --uid 10001 --no-create-home bot && mkdir -p /data && chown bot:bot /data
USER bot

# 엔진이 10초마다 /data/heartbeat를 갱신한다. 90초 넘게 멈추면 unhealthy
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD python -c "import os,sys,time; sys.exit(0 if time.time()-os.path.getmtime('/data/heartbeat')<90 else 1)"

ENTRYPOINT ["python", "-m", "btcbot", "--config", "/app/config/config.yaml"]
