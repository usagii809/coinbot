"""설정 로딩과 검증.

- 전략 · 금액 · 한도 같은 비밀이 아닌 값은 `config.yaml`에서 읽는다.
- API 키 · 토큰 · Firebase 서비스 계정은 여기서 다루지 않는다 (`secrets.py`).
- 값끼리 모순이 있으면 기동을 거부한다. 잘못된 설정으로 주문이 나가는 것보다 안 뜨는 편이 안전하다.

전략 5개: combo(종합, 메인) · trend4h · channel · ma · breakout. 근거는 1분봉 9년 연구 보고서.
전략마다 장부가 두 개 있을 수 있다.
- paper: 항상 켜짐. 가상 돈(`paper_krw`)으로 같은 신호를 따라가며 성적을 비교한다.
- live: `live_krw > 0`이고 최상위 `live_enabled: true`일 때만. 그 금액 안에서만 실제 주문한다.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

UPBIT_MIN_ORDER_KRW = 5_000  # 업비트 KRW 마켓 최소 주문금액
UPBIT_FEE_RATE = 0.0005  # 업비트 KRW 마켓 기본 수수료 0.05%

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class _Strict(BaseModel):
    """오타 난 키를 조용히 무시하지 않도록 정의되지 않은 키는 거부한다."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- 전략별 설정
class _StrategyBase(_Strict):
    enabled: bool = True
    paper_krw: int = Field(default=1_000_000, ge=UPBIT_MIN_ORDER_KRW * 2)
    live_krw: int = Field(default=0, ge=0)
    # 목표 비중과 현재 비중 차이가 이 비율(장부 평가금 대비) 미만이면 주문하지 않는다 (잦은 주문 방지).
    rebalance_min_pct: float = Field(default=2.0, ge=0, le=50)


class VolatilityBreakoutConfig(_StrategyBase):
    """변동성 돌파 (비교용): 오늘 시가 + k × 전날 변동폭을 넘으면 사고, 다음 날 9시에 판다."""

    k: float = Field(default=0.7, gt=0, le=1.5)
    ma_filter_days: int = Field(default=5, ge=0, le=60)  # 0이면 끔. 오늘 시가가 N일 평균 위일 때만 진입


class Trend4hConfig(_StrategyBase):
    """추세 4시간봉: EMA 단기 > 장기, 4시간봉 종가 > 장기, 어제 종가 > N일 평균이면 보유.
    추적 손절선(보유 중 최고 종가 − ATR × 배수)은 4시간봉 종가로만 확인한다."""

    ema_fast: int = Field(default=20, ge=2)
    ema_slow: int = Field(default=60, ge=3)
    atr_period: int = Field(default=14, ge=2)
    atr_mult: float = Field(default=3.0, gt=0)
    regime_days: int = Field(default=100, ge=0, le=190)  # 0이면 필터 끔. 일봉 200개 안에서 계산

    @model_validator(mode="after")
    def _fast_lt_slow(self) -> "Trend4hConfig":
        if self.ema_fast >= self.ema_slow:
            raise ValueError("trend4h.ema_fast는 ema_slow보다 작아야 합니다")
        if self.ema_slow + self.atr_period > 300:
            raise ValueError("trend4h: ema_slow + atr_period가 너무 큽니다 (4시간봉 400개 안에서 계산)")
        return self


class ChannelConfig(_StrategyBase):
    """돌파 채널: 최근 entry_days일 최고가를 넘으면 사고, 최근 exit_days일 최저가를 깨면 판다."""

    entry_days: int = Field(default=20, ge=5, le=120)
    exit_days: int = Field(default=10, ge=2, le=120)

    @model_validator(mode="after")
    def _order(self) -> "ChannelConfig":
        if self.exit_days >= self.entry_days:
            raise ValueError("channel.exit_days는 entry_days보다 작아야 합니다")
        return self


class MaFilterConfig(_StrategyBase):
    """N일 평균 (비교용): 어제 종가가 N일 평균 위면 그날 보유."""

    days: int = Field(default=50, ge=5, le=190)


class ComboConfig(_StrategyBase):
    """종합 (메인): 추세 4시간봉 절반 + 돌파 채널 절반. 두 전략의 설정은 trend4h · channel 항목을 그대로 쓴다."""


class StrategiesConfig(_Strict):
    combo: ComboConfig = ComboConfig()
    trend4h: Trend4hConfig = Trend4hConfig()
    channel: ChannelConfig = ChannelConfig()
    ma: MaFilterConfig = MaFilterConfig()
    breakout: VolatilityBreakoutConfig = VolatilityBreakoutConfig()


# ---------------------------------------------------------------- 공통
class RiskConfig(_Strict):
    # 실전 장부 금액 합계 상한. 설정 실수로 큰돈이 들어가는 것을 막는 마지막 울타리.
    max_total_live_krw: int = Field(default=300_000, ge=0)
    # 실전 장부가 KST 하루 시작 대비 이만큼 잃으면 그 전략의 실전 주문을 그날 멈춘다.
    daily_loss_limit_pct: float = Field(default=5.0, gt=0, le=50)
    max_orders_per_hour: int = Field(default=6, ge=1)
    max_price_staleness_seconds: int = Field(default=60, ge=5)
    max_ws_rest_deviation_pct: float = Field(default=1.0, gt=0)
    max_consecutive_errors: int = Field(default=3, ge=1)


class UpbitConfig(_Strict):
    market: str = "KRW-BTC"
    usdt_market: str = "KRW-USDT"
    rest_base: str = "https://api.upbit.com"
    ws_url: str = "wss://api.upbit.com/websocket/v1"
    timeout_seconds: float = Field(default=10.0, gt=0)


class FeedsConfig(_Strict):
    # 바이낸스 공개 시세. 지역에 따라 막힐 수 있고, 막히면 김프 · 펀딩비만 비어 보인다.
    binance_spot_base: str = "https://data-api.binance.vision"
    binance_futures_base: str = "https://fapi.binance.com"
    symbol: str = "BTCUSDT"


class TelegramConfig(_Strict):
    enabled: bool = True
    chat_id: int = 0
    allowed_user_ids: list[int] = Field(default_factory=list)
    api_base: str = "https://api.telegram.org"

    @model_validator(mode="after")
    def _ids(self) -> "TelegramConfig":
        if self.enabled and (self.chat_id == 0 or not self.allowed_user_ids):
            raise ValueError("telegram.enabled면 chat_id와 allowed_user_ids가 필요합니다")
        return self


class FirebaseConfig(_Strict):
    enabled: bool = True
    project_id: str = ""

    @model_validator(mode="after")
    def _pid(self) -> "FirebaseConfig":
        if self.enabled and not self.project_id:
            raise ValueError("firebase.enabled면 project_id가 필요합니다")
        return self


class BacktestConfig(_Strict):
    enabled: bool = True
    days: int = Field(default=0, ge=0, le=5000)  # 0이면 업비트에 있는 전체 기간 (2017년~)

    @field_validator("days")
    @classmethod
    def _days(cls, v: int) -> int:
        if 0 < v < 14:
            raise ValueError("backtest.days는 0(전체) 또는 14 이상이어야 합니다")
        return v
    run_at: str = "09:10"  # 매일 이 시각(KST)에 다시 돌린다
    slippage_pct: float = Field(default=0.05, ge=0)

    @field_validator("run_at")
    @classmethod
    def _v(cls, v: str) -> str:
        if not _HHMM.match(v):
            raise ValueError(f"시각은 HH:MM 형식: {v!r}")
        return v


class OpsConfig(_Strict):
    timezone: str = "Asia/Seoul"
    daily_report_time: str = "21:00"
    data_dir: Path = Path("/data")
    backup_keep_days: int = Field(default=14, ge=1)
    tick_seconds: float = Field(default=10.0, ge=2, le=60)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("daily_report_time")
    @classmethod
    def _v(cls, v: str) -> str:
        if not _HHMM.match(v):
            raise ValueError(f"시각은 HH:MM 형식: {v!r}")
        return v


class AppConfig(_Strict):
    # false면 live_krw를 넣어도 실주문은 나가지 않는다. 실전 전환 스위치는 이것 하나.
    live_enabled: bool = False
    strategies: StrategiesConfig = StrategiesConfig()
    risk: RiskConfig = RiskConfig()
    upbit: UpbitConfig = UpbitConfig()
    feeds: FeedsConfig = FeedsConfig()
    telegram: TelegramConfig = TelegramConfig(enabled=False)
    firebase: FirebaseConfig = FirebaseConfig(enabled=False)
    backtest: BacktestConfig = BacktestConfig()
    ops: OpsConfig = OpsConfig()

    def strategy_items(self) -> list[tuple[str, _StrategyBase]]:
        s = self.strategies
        return [("combo", s.combo), ("trend4h", s.trend4h), ("channel", s.channel), ("ma", s.ma), ("breakout", s.breakout)]

    @model_validator(mode="after")
    def _consistent(self) -> "AppConfig":
        errors: list[str] = []
        total_live = 0
        for sid, sc in self.strategy_items():
            if 0 < sc.live_krw < UPBIT_MIN_ORDER_KRW * 2:
                errors.append(f"strategies.{sid}.live_krw={sc.live_krw}원은 너무 작습니다 (최소 {UPBIT_MIN_ORDER_KRW * 2}원)")
            if sc.enabled:
                total_live += sc.live_krw
        if self.live_enabled and total_live > self.risk.max_total_live_krw:
            errors.append(f"실전 금액 합계 {total_live:,}원이 risk.max_total_live_krw {self.risk.max_total_live_krw:,}원을 넘습니다")
        c = self.strategies.combo
        if c.live_krw and c.live_krw / 2 < UPBIT_MIN_ORDER_KRW * 2:
            errors.append(f"combo: 실전 금액 {c.live_krw:,}원은 절반씩 나뉘므로 최소 {UPBIT_MIN_ORDER_KRW * 4:,}원 이상이어야 합니다")
        if errors:
            raise ValueError("; ".join(errors))
        return self


def load_config(path: str | Path) -> AppConfig:
    p = Path(path)
    with p.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{p}: 최상위는 매핑이어야 합니다")
    return AppConfig.model_validate(raw)
