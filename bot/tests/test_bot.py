"""봇 조립 상태에서 틱 → 앱 문서 → 긴급 중지까지 (네트워크 없이)."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from btcbot.app import Bot
from btcbot.market.candles import aggregate_daily
from btcbot.publish.store import MemoryStore
from btcbot.secrets import Secrets

from .conftest import base_cfg, make_hourly


async def test_bot_tick_publish_and_app_pause(tmp_path, clock, notifier):
    cfg = base_cfg(ops={"data_dir": str(tmp_path)})
    store = MemoryStore()
    bot = Bot(cfg, Secrets(None, None, None, None), clock=clock, store=store, notifier=notifier)

    now = clock.now_utc()
    start = (now - timedelta(days=40)).replace(minute=0, second=0, microsecond=0)
    closes = [100_000_000 * (1 + 0.05 * math.sin(i / 30)) for i in range(40 * 24)]
    hs = make_hourly(closes, start)
    bot.candles.hourly = hs
    days = aggregate_daily(hs)
    bot.candles.daily = days
    bot.state.update(closes[-1], "ws")

    bot.engine.ensure_books()
    await bot._sample_equity()
    await bot.engine.tick()
    assert set(bot.engine.signals) == {"breakout", "trend", "grid"}

    await bot._publish_status()
    await bot._publish_strategies()
    await bot._sample_and_publish_equity()
    assert store.docs["bot/status"]["halted"] is False
    doc = store.docs["strategies/grid"]
    assert doc["books"]["paper"]["allocation"] == 1_000_000.0
    assert doc["books"]["live"] is None
    assert "today" in doc["books"]["paper"]["returns"]
    assert "equity/trend_paper" in store.docs

    store.docs["control/state"] = {"pauseRequested": True}
    await bot._check_control()
    assert bot.guard.halted
    assert store.docs["bot/status"]["halted"] is True
    assert store.docs["control/state"]["pauseRequested"] is False

    reply = await bot._on_callback("resume:confirm", 1)
    assert "재개" in reply and not bot.guard.halted
    assert "BTC" in await bot._on_command("/status", 1)

    await bot.upbit.aclose()
    await bot.binance.aclose()
    bot.ledger.close()


def test_cli_resume_clears_halt(tmp_path, capsys):
    import json as _json

    from btcbot.__main__ import resume
    from btcbot.clock import Clock
    from btcbot.ledger.db import Ledger

    cfg = base_cfg(ops={"data_dir": str(tmp_path)})
    led = Ledger(tmp_path / "ledger.db", Clock())
    led.kv_set("halt", _json.dumps({"reason": "앱에서 긴급 중지"}))
    led.close()
    assert resume(cfg) == 0
    assert "재개했습니다" in capsys.readouterr().out
    led = Ledger(tmp_path / "ledger.db", Clock())
    assert led.kv_get("halt") is None
    led.close()
    (tmp_path / "KILL").write_text("x")
    assert resume(cfg) == 1
