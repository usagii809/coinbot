"""실행: python -m btcbot [--config 경로] [--check | --backtest]

  --check     설정과 비밀값만 검사하고 끝냄 (배포 전 확인용)
  --backtest  백테스트만 한 번 돌려 결과를 출력하고 끝냄 (업비트 공개 시세만 사용)
  --export-candles  전체 기간 1시간봉을 data/candles_<마켓>_1h.csv.gz 로 저장 (전략 연구용)
                    --unit 1 을 붙이면 1분봉을 연도별 파일로 (1시간 남짓, 끊기면 다시 실행하면 이어서)
  --resume    실전 주문 중지를 풀고 끝냄 (텔레그램 /resume 대신). 봇이 돌고 있어도 10초 안에 반영
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

import structlog

from .app import Bot
from .config import load_config
from .logging_setup import setup_logging
from .secrets import load_secrets


def main() -> int:
    ap = argparse.ArgumentParser(prog="btcbot")
    ap.add_argument("--config", default=os.environ.get("BTCBOT_CONFIG", "/app/config/config.yaml"))
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true")
    g.add_argument("--backtest", action="store_true")
    g.add_argument("--resume", action="store_true")
    g.add_argument("--export-candles", action="store_true")
    ap.add_argument("--days", type=int, default=None, help="--backtest 기간(일). 0이면 전체 기간")
    ap.add_argument("--unit", type=int, default=60, choices=[1, 3, 5, 10, 15, 30, 60, 240], help="--export-candles 분봉 단위")
    args = ap.parse_args()

    cfg = load_config(args.config)
    setup_logging(cfg.ops.log_level)
    log = structlog.get_logger("main")

    if args.export_candles:
        return export_candles(cfg) if args.unit == 60 else export_minutes(cfg, args.unit)

    if args.backtest:
        from .backtest.engine import backtest_from_upbit
        from .upbit.client import UpbitClient

        def progress(pages: int, n: int) -> None:
            print(f"  캔들 받는 중... {n:,}개", flush=True)

        async def bt() -> dict:
            up = UpbitClient(base_url=cfg.upbit.rest_base, access_key=None, secret_key=None)
            try:
                return await backtest_from_upbit(cfg, up, days=args.days, progress=progress)
            finally:
                await up.aclose()

        res = asyncio.run(bt())
        print(f"기간: {res['from'][:10]} ~ {res['to'][:10]}")
        rows = [(r["name"], r) for r in res["results"]] + [("보유만", res["buyHold"])]
        for name, r in rows:
            trades = f"  거래 {r['trades']:5d}회" if "trades" in r else ""
            print(f"{name:<8} 수익률 {r['returnPct']:+9.2f}%  최대낙폭 {r['mddPct']:7.2f}%{trades}")
        years = sorted({y for _, r in rows for y in r.get("yearly", {})})
        if len(years) > 1:
            print("\n연도별 수익률 (%)")
            print("연도   " + "".join(f"{name:>10}" for name, _ in rows))
            for y in years:
                cells = "".join(f"{r.get('yearly', {}).get(y, float('nan')):>+10.1f}" for _, r in rows)
                print(f"{y}  {cells}")
        return 0

    if args.resume:
        return resume(cfg)

    secrets = load_secrets(live=cfg.live_enabled, telegram=cfg.telegram.enabled, firebase=cfg.firebase.enabled)
    if args.check:
        print(json.dumps({
            "config": "ok",
            "live_enabled": cfg.live_enabled,
            "upbit_keys": secrets.has_upbit_keys,
            "telegram": cfg.telegram.enabled,
            "firebase": cfg.firebase.enabled,
            "live_books": {sid: sc.live_krw for sid, sc in cfg.strategy_items() if sc.enabled and sc.live_krw > 0 and cfg.live_enabled},
        }, ensure_ascii=False, indent=2))
        return 0

    cfg.ops.data_dir.mkdir(parents=True, exist_ok=True)
    try:
        asyncio.run(Bot(cfg, secrets).run())
    except KeyboardInterrupt:  # Windows에서 Ctrl+C
        log.info("bot_stopped_by_user")
        return 0
    except Exception:
        log.exception("bot_fatal")
        return 1
    return 0


def export_candles(cfg) -> int:
    """업비트 공개 시세로 전체 1시간봉을 받아 gzip CSV로 저장한다 (키 필요 없음)."""
    import csv
    import gzip

    from .backtest.engine import fetch_hourly
    from .upbit.client import UpbitClient

    async def run():
        up = UpbitClient(base_url=cfg.upbit.rest_base, access_key=None, secret_key=None)
        try:
            return await fetch_hourly(up, cfg.upbit.market, 0, progress=lambda p, n: print(f"  캔들 받는 중... {n:,}개", flush=True))
        finally:
            await up.aclose()

    candles = asyncio.run(run())
    cfg.ops.data_dir.mkdir(parents=True, exist_ok=True)
    out = cfg.ops.data_dir / f"candles_{cfg.upbit.market}_1h.csv.gz"
    with gzip.open(out, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ts_utc", "open", "high", "low", "close", "volume"])
        for c in candles:
            w.writerow([c.ts.isoformat(), c.open, c.high, c.low, c.close, c.volume])
    print(f"저장: {out.resolve()}  ({len(candles):,}개, {candles[0].ts:%Y-%m-%d} ~ {candles[-1].ts:%Y-%m-%d})")
    return 0


def export_minutes(cfg, unit: int) -> int:
    """전체 기간 분봉을 연도별 파일(data/candles_<마켓>_<unit>m_<연도>.csv.gz)로 저장한다.

    - 최신부터 과거로 200개씩 거슬러 올라간다. 1분봉 9년치는 약 2만 4천 번 호출, 1시간 남짓.
    - 끊겨도 다시 실행하면 이어서 받는다 (진행 위치를 data/export_<unit>m_state.json에 저장).
    - 돌고 있는 봇과 같은 IP를 쓰므로 초당 6회로 천천히 받는다.
    """
    import csv
    import gzip
    import time

    from .upbit.client import UpbitClient
    from .upbit.ratelimit import RateLimiter

    data = cfg.ops.data_dir
    data.mkdir(parents=True, exist_ok=True)
    state_path = data / f"export_{unit}m_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    if state.get("done"):
        print("이미 다 받았습니다. 처음부터 다시 받으려면", state_path, "을 지우세요.")
        return 0
    market = cfg.upbit.market

    async def run() -> int:
        up = UpbitClient(base_url=cfg.upbit.rest_base, access_key=None, secret_key=None,
                         limiter=RateLimiter({"quotation": 6.0, "exchange": 1.0, "order": 1.0}))
        to = state.get("to")
        total = int(state.get("count", 0))
        buf: dict[str, list] = {}
        t0 = time.time()

        def flush() -> None:
            # 연도별로 모아 둔 줄을 gzip 조각 하나로 통째로 쓰고 닫은 뒤에 진행 위치를 저장한다.
            # 창을 갑자기 닫아도 파일이 깨지지 않고, 다시 실행하면 마지막 저장 위치부터 이어 받는다.
            for y, rows in buf.items():
                with gzip.open(data / f"candles_{market}_{unit}m_{y}.csv.gz", "at", encoding="utf-8", newline="") as f:
                    csv.writer(f).writerows(rows)
            buf.clear()
            state.update(to=to, count=total)
            state_path.write_text(json.dumps(state), encoding="utf-8")

        try:
            while True:
                page = await up.get_minute_candles(market, unit=unit, count=200, to=to)
                if not page:
                    break
                for r in page:
                    ts = r["candle_date_time_utc"]
                    buf.setdefault(ts[:4], []).append(
                        [ts, r["opening_price"], r["high_price"], r["low_price"], r["trade_price"], r.get("candle_acc_trade_volume", 0)])
                total += len(page)
                to = min(r["candle_date_time_utc"] for r in page)
                if total % 20000 < 200:
                    flush()
                    print(f"  {to[:10]} 까지 · {total:,}개 · {(time.time() - t0) / 60:.0f}분", flush=True)
                if len(page) < 200:
                    break
            flush()
        finally:
            await up.aclose()
        return total

    total = asyncio.run(run())
    state["done"] = True
    state_path.write_text(json.dumps(state), encoding="utf-8")
    files = sorted(data.glob(f"candles_{market}_{unit}m_*.csv.gz"))
    print(f"끝: {total:,}개 · 파일 {len(files)}개 (열: ts_utc,open,high,low,close,volume · 최신이 위)")
    for p_ in files:
        print(f"  {p_.resolve()}  {p_.stat().st_size / 1e6:.1f}MB")
    return 0


def resume(cfg) -> int:
    """원장의 중지 표시를 지운다. 돌고 있는 봇은 주문 전마다 원장을 읽으므로 따로 재시작할 필요가 없다."""
    from .clock import Clock
    from .ledger.db import Ledger
    from .risk.guard import KV_HALT

    kill = cfg.ops.data_dir / "KILL"
    if kill.exists():
        print(f"킬 파일({kill})이 있어 재개할 수 없습니다. 원인을 확인하고 파일을 지운 뒤 다시 실행하세요.")
        return 1
    ledger = Ledger(cfg.ops.data_dir / "ledger.db", Clock(cfg.ops.timezone))
    try:
        raw = ledger.kv_get(KV_HALT)
        if not raw:
            print("실전 주문은 이미 켜져 있습니다.")
            return 0
        print(f"멈춘 이유: {json.loads(raw).get('reason')}")
        ledger.kv_delete(KV_HALT)
        ledger.event("resume", source="cli")
        print("실전 주문을 재개했습니다. 앱 상태는 30초 안에 바뀝니다.")
        return 0
    finally:
        ledger.close()


if __name__ == "__main__":
    sys.exit(main())
