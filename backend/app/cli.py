"""Typer CLI — ingestion, signal compute, backtest."""
from __future__ import annotations

import asyncio
import math

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.command()
def bootstrap(period: str = "5y"):
    """Seed universe + ingest yfinance prices + build synthetic sector indices."""
    from app.modules.market_data.ingest import bootstrap as _bootstrap

    out = asyncio.run(_bootstrap(period))
    typer.echo(f"DONE: {out}")


@app.command("ingest-prices")
def ingest_prices(period: str = "5y"):
    from app.core.db import init_db
    from app.modules.market_data.ingest import ingest_prices as _ip
    from app.modules.market_data.repository import BENCHMARK, FX
    from app.modules.universe.repository import scoring_universe

    async def _run():
        await init_db()
        syms = await scoring_universe()
        return await _ip(syms + [BENCHMARK, FX], period)

    typer.echo(asyncio.run(_run()))


@app.command("ingest-listings")
def ingest_listings():
    """Ingest official Borsa İstanbul first-trade and permanent-delisting dates."""
    from app.modules.universe.listing_ingest import ingest_listing_periods

    typer.echo(asyncio.run(ingest_listing_periods()))


@app.command("repair-prices")
def repair_prices():
    """Back-adjust unadjusted corporate actions (splits/bonuses) in price data.
    Run after ingest-prices/bootstrap and before compute-signals. Idempotent."""
    from app.modules.market_data.ingest import repair_all_prices

    out = asyncio.run(repair_all_prices())
    typer.echo(f"DONE: {out}")


@app.command("compute-signals")
def compute_signals(date: str = typer.Option(None, help="YYYY-MM-DD; default latest")):
    from app.modules.signals.compute import compute_all_signals

    out = asyncio.run(compute_all_signals(date))
    typer.echo(f"DONE: {out}")


@app.command("backfill-signals")
def backfill_signals_cmd(
    months: int = typer.Option(
        36, help="Reconstruct this many recent months (first trading day each); existing months are skipped"
    ),
):
    """Reconstruct historical monthly opening snapshots (look-ahead-safe, price-based)
    so the strategy page's month picker can show past baskets. Idempotent; never
    overwrites months that already have live snapshots."""
    from app.modules.signals.compute import backfill_signals

    out = asyncio.run(backfill_signals(months))
    typer.echo(f"DONE: months_written={out['months_written']} skipped_existing={out['skipped_existing']}")
    for r in out["results"]:
        typer.echo(f"  {r['date']}: scored={r['scored']}/{r['symbols']} written={r['written']}")


@app.command()
def backtest():
    """Run the standardized 3-year backtest over the BIST universe."""
    from app.modules.backtest.engine import run_standard_backtest

    out = asyncio.run(run_standard_backtest())
    typer.echo(f"DONE: backtest run {out}")


@app.command("weight-ab")
def weight_ab(
    weights_json: str = typer.Option(None, help='{"algo_id": w, ...}; default = latest calibration chosen_weights'),
    label: str = typer.Option(None, help="Candidate label; default = calibration decision's chosen name"),
):
    """Full standard-backtest A/B: production weights vs a candidate set.

    Both legs run with persist=False so research never hijacks latest_run().
    Result saved to weight_ab_runs (GET /api/backtest/weight-ab/latest)."""
    import json as _json
    from datetime import UTC, datetime

    from app.core.db import init_db
    from app.modules.backtest.engine import run_standard_backtest
    from app.modules.backtest.models import WeightAbRun
    from app.modules.backtest.repository import latest_calibration, save_weight_ab

    async def _run():
        from dataclasses import replace

        from app.modules.strategy.builtin import MOMENTUM_BREAKOUT

        await init_db()
        if weights_json:
            weights = {k: float(v) for k, v in _json.loads(weights_json).items()}
            ab_label = label or "custom"
        else:
            cal = await latest_calibration()
            if cal is None or not cal.decision.get("chosen_weights"):
                raise RuntimeError("no calibration decision with chosen_weights; pass --weights-json")
            if not cal.decision.get("adopt_calibrated"):
                raise RuntimeError(
                    "latest calibration did not adopt a candidate; pass an explicit "
                    "--weights-json only for research"
                )
            weights = {k: float(v) for k, v in cal.decision["chosen_weights"].items()}
            ab_label = label or str(cal.decision.get("chosen", "calibration_chosen"))
        unknown = set(weights) - set(MOMENTUM_BREAKOUT.scoring_algos)
        if unknown:
            raise RuntimeError(f"unknown scoring algos in weights: {sorted(unknown)}")
        missing = set(MOMENTUM_BREAKOUT.scoring_algos) - set(weights)
        if missing:
            raise RuntimeError(f"weights must cover every scoring algo: missing {sorted(missing)}")
        if any(not math.isfinite(value) or value <= 0 for value in weights.values()):
            raise RuntimeError("all candidate weights must be finite and positive")

        default_res = await run_standard_backtest(persist=False)
        cand_cfg = replace(MOMENTUM_BREAKOUT, id=f"ab_{ab_label}", weights=weights)
        cand_res = await run_standard_backtest(strategy=cand_cfg, persist=False)

        doc = WeightAbRun(
            created_at=datetime.now(UTC),
            label=ab_label,
            weights=weights,
            window=default_res["window"],
            default_metrics=default_res["strategy"],
            candidate_metrics=cand_res["strategy"],
            benchmark_metrics=default_res["benchmark"],
            performance_evidence_valid=bool(
                default_res["performance_evidence_valid"]
                and cand_res["performance_evidence_valid"]
            ),
        )
        await save_weight_ab(doc)
        return {
            "label": ab_label,
            "window": default_res["window"],
            "default": default_res["strategy"],
            "candidate": cand_res["strategy"],
            "performance_evidence_valid": doc.performance_evidence_valid,
        }

    out = asyncio.run(_run())
    typer.echo(_json.dumps(out, ensure_ascii=False))


@app.command("rotation-ab")
def rotation_ab():
    """Report the retired rotation experiment and its invalid-methodology reason."""
    import json as _json
    from datetime import UTC, datetime

    from app.modules.backtest.horizon import run_rotation_backtests
    from app.modules.backtest.models import ResearchRun
    from app.modules.backtest.repository import save_research_run

    async def _run():
        payload = await run_rotation_backtests()
        await save_research_run(
            ResearchRun(name="rotation_ab", created_at=datetime.now(UTC), payload=payload)
        )
        return payload

    out = asyncio.run(_run())
    typer.echo(_json.dumps(out, ensure_ascii=False))


@app.command("stop-cash-ab")
def stop_cash_ab(ppf_annual: float = typer.Option(0.45, help="PPF net annual yield assumption")):
    """A/B: mid-month stop proceeds idle vs parked in a money-market fund
    (PPF) with T+2 equity settlement (and T+0 as the theoretical bound).
    Saves ResearchRun 'stop_cash_ab'; GET /api/research/stop_cash_ab/latest."""
    import json as _json
    from datetime import UTC, datetime

    from app.modules.backtest.horizon import run_stop_cash_backtests
    from app.modules.backtest.models import ResearchRun
    from app.modules.backtest.repository import save_research_run

    async def _run():
        payload = await run_stop_cash_backtests(ppf_annual=ppf_annual)
        await save_research_run(
            ResearchRun(name="stop_cash_ab", created_at=datetime.now(UTC), payload=payload)
        )
        return payload

    out = asyncio.run(_run())
    typer.echo(_json.dumps(out, ensure_ascii=False))


@app.command("backtest-diagnostics")
def backtest_diagnostics():
    """Print latest monthly/yearly BIST-vs-strategy diagnostics."""
    import json

    from app.core.db import init_db
    from app.modules.backtest.diagnostics import build_diagnostics_payload
    from app.modules.backtest.repository import latest_run
    from app.modules.market_data.repository import BENCHMARK, FX, load_series

    async def _run():
        await init_db()
        run = await latest_run()
        if run is None:
            return {"error": "no backtest run yet"}
        benchmark, fx = await asyncio.gather(load_series(BENCHMARK), load_series(FX))
        return build_diagnostics_payload(run.model_dump(exclude={"id"}), benchmark, fx)

    out = asyncio.run(_run())
    typer.echo(json.dumps(out, ensure_ascii=False, indent=2))


@app.command("backtest-research")
def backtest_research():
    """Research: candidate-regime tests + underperforming month pick/factor detail."""
    import json

    from app.core.config import settings
    from app.core.db import init_db
    from app.modules.backtest.diagnostics import (
        build_diagnostics_payload,
        build_underperform_research,
    )
    from app.modules.backtest.repository import latest_run
    from app.modules.market_data.repository import BENCHMARK, FX
    from app.modules.pipeline.engine import load_full_panel

    async def _run():
        await init_db()
        run = await latest_run()
        if run is None:
            return {"error": "no backtest run yet"}
        panel, sector_of, candidates = await load_full_panel()
        diagnostics = build_diagnostics_payload(
            run.model_dump(exclude={"id"}), panel.get(BENCHMARK), panel.get(FX)
        )
        underperform = build_underperform_research(
            diagnostics["monthly"], panel, sector_of, candidates,
            settings.backtest_top_n, settings.backtest_sector_cap, settings.backtest_slippage_bps,
        )
        return {
            "strategy_id": diagnostics["strategy_id"],
            "start": diagnostics["start"],
            "end": diagnostics["end"],
            "summary": diagnostics["summary"],
            "regime_candidate_tests": diagnostics["regime_candidate_tests"],
            "underperform_months": underperform,
        }

    out = asyncio.run(_run())
    typer.echo(json.dumps(out, ensure_ascii=False, indent=2))


@app.command("backtest-experiments")
def backtest_experiments():
    """Research variants for single-name drag and rally-capture lag."""
    import json

    from app.modules.backtest.experiments import run_underperformance_experiments

    out = asyncio.run(run_underperformance_experiments())
    typer.echo(json.dumps(out, ensure_ascii=False, indent=2))


@app.command("backtest-experiment-search")
def backtest_experiment_search(limit: int = typer.Option(30, help="Number of ranked candidates to print")):
    """Wide research search over selection, ATR, factor-tilt, and quality/low-vol candidates."""
    import json

    from app.modules.backtest.experiments import run_broad_underperformance_search

    out = asyncio.run(run_broad_underperformance_search(limit=limit))
    typer.echo(json.dumps(out, ensure_ascii=False, indent=2))


@app.command("ingest-fundamentals")
def ingest_fundamentals():
    """Ingest yfinance fundamentals + analyst data (banks/insurance excluded)."""
    from app.modules.fundamentals.ingest import bootstrap_fundamentals

    out = asyncio.run(bootstrap_fundamentals())
    typer.echo(f"DONE: {out}")


@app.command("ingest-isyatirim")
def ingest_isyatirim():
    """Ingest İş Yatırım: foreign-ratio snapshot + capital events + MaliTablo financials."""
    from app.modules.isyatirim.ingest import bootstrap_isyatirim

    out = asyncio.run(bootstrap_isyatirim())
    typer.echo(f"DONE: {out}")


@app.command("backfill-foreign")
def backfill_foreign():
    """Approximate near-term foreign-ratio backfill from chg_1w/chg_1m (thin seed)."""
    from app.core.db import init_db
    from app.modules.isyatirim.ingest import backfill_foreign_partial

    async def _run():
        await init_db()
        return await backfill_foreign_partial()

    typer.echo(f"DONE: {asyncio.run(_run())}")


@app.command("ingest-bank-ratios")
def ingest_bank_ratios():
    """Download + parse TBB per-bank quarterly ratios (SYR/NPL/ROE/NIM/cost)."""
    from app.modules.bank_data.ingest import bootstrap_bank_ratios

    out = asyncio.run(bootstrap_bank_ratios())
    typer.echo(f"DONE: {out}")


@app.command()
def calibrate():
    """Calibrate weights (train/validation/test + embargoed walk-forward)."""
    from app.modules.backtest.calibration import run_calibration

    out = asyncio.run(run_calibration())
    typer.echo(f"DONE: {out['decision']['rationale']}")


@app.command("calibrate-extended")
def calibrate_extended():
    """Legacy campaign rerun: production vs production+3 observability factors."""
    from app.modules.backtest.calibration import run_calibration_extended

    out = asyncio.run(run_calibration_extended())
    typer.echo(f"DONE: {out['decision']['rationale']}")


@app.command("calibrate-value")
def calibrate_value():
    """Value campaign: production plus E/P+B/P; validation selection + final test."""
    from app.modules.backtest.calibration import run_calibration_value

    out = asyncio.run(run_calibration_value())
    typer.echo(f"DONE: {out['decision']['rationale']}")


@app.command("calibrate-factors")
def calibrate_factors():
    """Briefing factor-engineering experiments (H2 cross-sectional rank / H3 z-score /
    H4+H5 gross-profitability+low-vol) OOS-tested under the margin+DSR double gate."""
    from app.modules.backtest.calibration import run_calibration_factors

    out = asyncio.run(run_calibration_factors())
    typer.echo(f"DONE: {out['rationale']}")


@app.command("calibrate-briefing")
def calibrate_briefing():
    """Remaining H8 sector-neutral experiment (H6 is production; H7 is retired)."""
    from app.modules.backtest.calibration import run_calibration_briefing_rest

    out = asyncio.run(run_calibration_briefing_rest())
    typer.echo(f"DONE: {out['rationale']}")


# --------------------------------------------------------------------------- #
# cron sub-app — the single stamped + locked + retried job runner.            #
# --------------------------------------------------------------------------- #
cron_app = typer.Typer(no_args_is_help=True, help="Cron wrapper: stamped+locked job runner.")
app.add_typer(cron_app, name="cron")


@cron_app.command("run")
def cron_run(
    job: str,
    date: str = typer.Option(None, help="YYYY-MM-DD as-of day; default today's trading day"),
    force: bool = typer.Option(False, help="Skip the holiday/weekend guard (manual backfill)"),
    host: str = typer.Option("local", help="local | dokploy — stamped on the run"),
):
    """Run one job through the wrapper (job_runs stamp + lock + retry + timeout)."""
    from app.modules.ops.runner import run_job

    raise typer.Exit(asyncio.run(run_job(job, as_of_date=date, host=host, force=force)))


@cron_app.command("list")
def cron_list():
    """Print every job with its last status + color (terminal health check)."""
    from app.core.db import init_db
    from app.modules.ops import repository as repo
    from app.modules.ops.jobs import JOBS

    _COLOR = {"ok": "green", "fail": "red", "skipped": "yellow", "running": "blue"}

    async def _run():
        await init_db()
        rows = []
        for name, spec in JOBS.items():
            last = await repo.last_run(spec.health_key)
            succ = await repo.last_success(spec.health_key)
            if last is None:
                rows.append((name, "—", "unknown", "—", "—"))
                continue
            color = _COLOR.get(last.status, "white")
            last_ts = last.started_at.strftime("%Y-%m-%d %H:%M") if last.started_at else "—"
            succ_ts = succ.started_at.strftime("%Y-%m-%d %H:%M") if succ else "—"
            rows.append((name, last.status, color, last_ts, succ_ts))
        return rows

    rows = asyncio.run(_run())
    typer.echo(f"{'JOB':<18}{'STATUS':<10}{'COLOR':<9}{'LAST RUN':<18}{'LAST OK':<18}")
    for name, status, color, last_ts, succ_ts in rows:
        line = f"{name:<18}{status:<10}{color:<9}{last_ts:<18}{succ_ts:<18}"
        typer.secho(line, fg=color if color in ("green", "red", "yellow", "blue") else None)


@cron_app.command("status")
def cron_status(job: str, n: int = typer.Option(10, "-n", help="how many recent runs")):
    """Show the last N runs of one job (debug)."""
    from app.core.db import init_db
    from app.modules.ops import repository as repo
    from app.modules.ops.jobs import JOBS

    spec = JOBS.get(job)
    if spec is None:
        typer.echo(f"unknown job {job!r}; known: {', '.join(sorted(JOBS))}")
        raise typer.Exit(1)

    async def _run():
        await init_db()
        return await repo.recent_runs(spec.health_key, n)

    runs = asyncio.run(_run())
    if not runs:
        typer.echo(f"{job}: no runs yet")
        return
    typer.echo(f"{'STARTED':<22}{'STATUS':<9}{'ROWS':<7}{'DUR':<8}{'ATT':<5}ERROR")
    for r in runs:
        ts = r.started_at.strftime("%Y-%m-%d %H:%M:%S") if r.started_at else "—"
        dur = f"{r.duration_s:.0f}s" if r.duration_s is not None else "—"
        rows = str(r.rows) if r.rows is not None else "—"
        err = (r.error or "")[:60]
        typer.echo(f"{ts:<22}{r.status:<9}{rows:<7}{dur:<8}{r.attempts:<5}{err}")


if __name__ == "__main__":
    app()
