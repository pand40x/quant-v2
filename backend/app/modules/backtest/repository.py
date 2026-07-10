from __future__ import annotations

from app.modules.backtest.methodology import METHODOLOGY_VERSION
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
    return (
        await WeightAbRun.find({"methodology_version": METHODOLOGY_VERSION})
        .sort("-created_at")
        .first_or_none()
    )


async def save_research_run(run: ResearchRun) -> str:
    await run.insert()
    return str(run.id)


async def latest_research_run(name: str) -> ResearchRun | None:
    return (
        await ResearchRun.find(
            {"name": name, "methodology_version": METHODOLOGY_VERSION}
        )
        .sort("-created_at")
        .first_or_none()
    )


async def latest_run() -> BacktestRun | None:
    return (
        await BacktestRun.find({"methodology_version": METHODOLOGY_VERSION})
        .sort("-created_at")
        .first_or_none()
    )


async def latest_horizon_run() -> HorizonRun | None:
    return (
        await HorizonRun.find({"methodology_version": METHODOLOGY_VERSION})
        .sort("-created_at")
        .first_or_none()
    )


async def latest_calibration() -> CalibrationRun | None:
    # The Validation page shows only the current production calibration. Research
    # campaigns live in the DB but must not hijack the default view.
    return (
        await CalibrationRun.find(
            {
                "experiment": "production",
                "methodology_version": METHODOLOGY_VERSION,
            }
        )
        .sort("-created_at")
        .first_or_none()
    )
