"""Central configuration. Single source of tunable constants + connection settings."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
SEED_DIR = REPO_ROOT / "data" / "seed"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QUANT_", env_file=".env", extra="ignore")

    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "quant_v2"

    # CORS for the frontend dev server / prod origin.
    cors_origins: list[str] = ["*"]

    # ---- Strategy / labelling invariants (see docs/algorithms) ----
    # Label thresholds calibrated to the missing_as_zero combiner score range.
    label_strong_buy: float = 50.0
    label_buy: float = 40.0
    label_hold: float = 30.0

    # Veto caps. cap must sit *below* strong_buy so a vetoed pick drops to BUY.
    veto_panic_cap: float = 40.0
    veto_high_vol_cap: float = 49.99
    veto_bear_cap: float = 49.99
    high_vol_atr_pct: float = 6.0  # atr_pct above this triggers the high-vol veto
    atr_score_penalty_above: float = 5.5
    atr_score_penalty_per_pct: float = 6.0

    # Position sizing (conviction). Upper bound deliberately small.
    max_position_pct: float = 0.10

    # The single curated cohort size: picks shown AND tracked are the same N.
    recommendation_top_n: int = 12

    # Health composite gates.
    health_green: float = 80.0
    health_red: float = 35.0

    # ---- Backtest standard (single fixed timerange) ----
    backtest_years: int = 3
    backtest_slippage_bps: float = 10.0  # per side; stock commission = 0
    # Net annual money-market (PPF) yield used for parking mid-month stop
    # proceeds (adopted rule, Faz 6d: sell at stop -> T+2 settlement -> PPF
    # until the next rebalance). Results scale ~linearly with this rate;
    # update it when TCMB territory shifts. stop_cash_ab research: +9.2pp
    # CAGR at 0.45 vs idle cash on the 2023-2026 window.
    ppf_annual: float = 0.45
    backtest_top_n: int = 12
    backtest_sector_cap: int = 2  # sector-aware soft cap per rebalance
    position_sizing: str = "inverse_vol"  # "equal" | "inverse_vol" — basket weighting of the picks

    # Data lookback for the engine (trading days). 420 ≈ needed for 52w + 12-1.
    price_lookback_days: int = 460


settings = Settings()
