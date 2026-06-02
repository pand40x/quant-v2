from __future__ import annotations

from app.modules.backtest.models import BacktestRun, CalibrationRun


async def save_run(run: BacktestRun) -> str:
    await run.insert()
    return str(run.id)


async def latest_run() -> BacktestRun | None:
    return await BacktestRun.find_all().sort("-created_at").first_or_none()


async def latest_calibration() -> CalibrationRun | None:
    return await CalibrationRun.find_all().sort("-created_at").first_or_none()
