from __future__ import annotations

from app.modules.backtest.models import (
    BacktestRun,
    CalibrationRun,
    HorizonRun,
    ResearchRun,
    WeightAbRun,
)


async def save_run(run: BacktestRun) -> str:
    await run.insert()
    return str(run.id)


async def save_calibration_run(run: CalibrationRun) -> str:
    await run.insert()
    return str(run.id)


async def save_horizon_run(run: HorizonRun) -> str:
    await run.insert()
    return str(run.id)


async def save_weight_ab(run: WeightAbRun) -> str:
    await run.insert()
    return str(run.id)


async def latest_weight_ab() -> WeightAbRun | None:
    return await WeightAbRun.find_all().sort("-created_at").first_or_none()


async def save_research_run(run: ResearchRun) -> str:
    await run.insert()
    return str(run.id)


async def latest_research_run(name: str) -> ResearchRun | None:
    return await ResearchRun.find({"name": name}).sort("-created_at").first_or_none()


async def latest_run() -> BacktestRun | None:
    return await BacktestRun.find_all().sort("-created_at").first_or_none()


async def latest_horizon_run() -> HorizonRun | None:
    return await HorizonRun.find_all().sort("-created_at").first_or_none()


async def latest_calibration() -> CalibrationRun | None:
    # The Validation page shows the PRODUCTION (8-factor) calibration only. The other
    # experiments (11factor, 9factor_value, factor_engineering) live in the DB + docs
    # but must not hijack the default view (different shapes/decision keys).
    return (
        await CalibrationRun.find({"experiment": "8factor"})
        .sort("-created_at")
        .first_or_none()
    )
