from __future__ import annotations

from app.modules.backtest.models import BacktestRun, CalibrationRun


async def save_run(run: BacktestRun) -> str:
    await run.insert()
    return str(run.id)


async def latest_run() -> BacktestRun | None:
    return await BacktestRun.find_all().sort("-created_at").first_or_none()


async def latest_calibration() -> CalibrationRun | None:
    # The Validation page shows the PRODUCTION (8-factor) calibration; the 11-factor
    # experiment lives in docs/REPORT-PHASE3-experiment.md + the DB but isn't the default view.
    return (
        await CalibrationRun.find({"experiment": {"$ne": "11factor"}})
        .sort("-created_at")
        .first_or_none()
    )
