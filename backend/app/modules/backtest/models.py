from __future__ import annotations

from datetime import datetime

import pymongo
from beanie import Document
from pydantic import Field

from app.modules.backtest.methodology import METHODOLOGY_VERSION


class BacktestRun(Document):
    """A standardized backtest result (single fixed 3yr timerange)."""

    strategy_id: str = "momentum_breakout"
    methodology_version: str = METHODOLOGY_VERSION
    created_at: datetime
    start: datetime
    end: datetime
    years: float
    rebalance: str = "monthly"
    top_n: int
    sector_cap: int | None = None
    slippage_bps: float
    risk_adjustments: dict = Field(default_factory=dict)
    methodology: dict = Field(default_factory=dict)

    # Headline metrics (strategy vs XU100 benchmark).
    metrics: dict[str, float] = Field(default_factory=dict)
    benchmark_metrics: dict[str, float] = Field(default_factory=dict)

    # Time series for charting.
    equity_curve: list[dict] = Field(default_factory=list)  # [{date, strategy, benchmark}]
    rebalances: list[dict] = Field(default_factory=list)  # [{date, picks:[...], ret}]

    class Settings:
        name = "backtest_runs"
        indexes = [pymongo.IndexModel([("created_at", -1)])]


class HorizonRun(Document):
    """Saved horizon-backtest snapshot (stop on/off A/B per holding period).

    Written by the weekly backtest cron right after the standard run so the
    monthly strategy panel's "Backtest notu" evidence always reflects the
    CURRENT engine (execution convention, factor set) instead of a
    hardcoded literal that silently goes stale.
    """

    strategy_id: str = "momentum_breakout"
    methodology_version: str = METHODOLOGY_VERSION
    created_at: datetime
    execution: str = "t_plus_1_close"
    pick_source: str = ""
    top_n: int
    sector_cap: int | None = None
    slippage_bps: float
    performance_evidence_valid: bool = False
    results: list[dict] = Field(default_factory=list)  # run_horizon_backtests()["results"]

    class Settings:
        name = "horizon_runs"
        indexes = [pymongo.IndexModel([("created_at", -1)])]


class WeightAbRun(Document):
    """One weight-candidate A/B: default vs candidate through the FULL
    standard backtest (same engine, same window, persist=False runs)."""

    created_at: datetime
    methodology_version: str = METHODOLOGY_VERSION
    label: str
    weights: dict[str, float] = Field(default_factory=dict)
    window: str = ""
    execution: str = "t_plus_1_close"
    default_metrics: dict = Field(default_factory=dict)
    candidate_metrics: dict = Field(default_factory=dict)
    benchmark_metrics: dict = Field(default_factory=dict)
    performance_evidence_valid: bool = False

    class Settings:
        name = "weight_ab_runs"
        indexes = [pymongo.IndexModel([("created_at", -1)])]


class ResearchRun(Document):
    """Generic research output (rotation A/B etc.): named JSON payloads so
    one-off CLI experiments are readable via the API without new models."""

    name: str
    methodology_version: str = METHODOLOGY_VERSION
    created_at: datetime
    payload: dict = Field(default_factory=dict)

    class Settings:
        name = "research_runs"
        indexes = [pymongo.IndexModel([("name", 1), ("created_at", -1)])]


class CalibrationRun(Document):
    """Weight-calibration result: default vs optimized, train/test + walk-forward."""

    created_at: datetime
    methodology_version: str = METHODOLOGY_VERSION
    # "production" is the current six-factor calibration; other values are research campaigns.
    experiment: str = "production"
    full_period: str
    train_period: str
    validation_period: str = ""
    test_period: str
    n_frames: int
    weights: dict = Field(default_factory=dict)  # {candidate: {algo: w}}
    train_metrics: dict = Field(default_factory=dict)
    validation_metrics: dict = Field(default_factory=dict)
    test_metrics: dict = Field(default_factory=dict)
    walk_forward: list[dict] = Field(default_factory=list)
    decision: dict = Field(default_factory=dict)

    class Settings:
        name = "calibration_runs"
        indexes = [pymongo.IndexModel([("created_at", -1)])]
