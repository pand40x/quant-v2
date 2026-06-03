from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from pymongo import UpdateOne

from app.core.db import init_db
from app.modules.fundamentals.ingest import EXCLUDED_SECTORS
from app.modules.fundamentals.models import AnalystData
from app.modules.isyatirim import source
from app.modules.isyatirim.models import CapitalEvent, ForeignRatioSnapshot, IsyFinancials
from app.modules.universe.repository import all_sectors
from app.modules.universe.seed import scoring_universe

# İş Yatırım ONERI (Turkish) → english rec_key used by analyst_consensus factor
_ONERI = {
    "GÜÇLÜ AL": "strong_buy", "GUCLU AL": "strong_buy", "AL": "buy", "EKLE": "buy",
    "BİRİKTİR": "buy", "BIRIKTIR": "buy", "TUT": "hold", "NÖTR": "hold", "NOTR": "hold",
    "AZALT": "underperform", "SAT": "sell", "GÜÇLÜ SAT": "strong_sell", "GUCLU SAT": "strong_sell",
}

# MaliTablo itemCode → fundamentals field (XI_29 taxonomy, verified live)
ITEM_MAP = {
    "3L": "net_income", "3C": "total_revenue", "3D": "gross_profit",
    "1BL": "total_assets", "1A": "current_assets", "2A": "current_liabilities",
    "2B": "long_term_debt", "2N": "equity", "4C": "operating_cash_flow",
}
DISCLOSURE_DELAY_DAYS = 75  # conservative annual-report public lag (PIT)


def _ticker(hisse: str) -> str:
    return (hisse or "").split(" - ")[0].strip().split()[0].strip()


def _non_negative_ratio(v) -> float | None:
    n = source.parse_tr_number(v)
    if n is None or n < 0:
        return None
    return n


# ---- Foreign-ownership daily snapshot (whole universe, one screener call) ----
async def ingest_foreign_snapshot(at: datetime | None = None) -> dict:
    at = (at or datetime.now(UTC)).replace(hour=0, minute=0, second=0, microsecond=0)
    rows = await asyncio.to_thread(
        source.fetch_screener,
        [source.SCREEN_FIELDS["close"], source.SCREEN_FIELDS["foreign_ratio"],
         source.SCREEN_FIELDS["foreign_chg_1w"], source.SCREEN_FIELDS["foreign_chg_1m"]],
    )
    col = ForeignRatioSnapshot.get_pymongo_collection()
    ops = []
    for r in rows:
        sym = _ticker(r.get("Hisse", ""))
        if not sym:
            continue
        doc = {
            "symbol": sym, "date": at,
            "foreign_ratio": source.parse_tr_number(r.get("40")),
            "chg_1w": source.parse_tr_number(r.get("44")),
            "chg_1m": source.parse_tr_number(r.get("45")),
        }
        ops.append(UpdateOne({"symbol": sym, "date": at}, {"$set": doc}, upsert=True))
    if ops:
        await col.bulk_write(ops, ordered=False)
    return {"date": str(at.date()), "symbols": len(ops)}


async def backfill_foreign_partial() -> dict:
    """Approximate near-term backfill: from the latest snapshot's chg_1w/chg_1m, reconstruct
    the foreign ratio ~1 week and ~1 month ago (ratio_past = ratio_now - change). Seeds a
    thin level history (3 points) until daily snapshots accumulate; for real long history
    see the deferred PDF-archive/MKK work (memory: project-open-foreign-backfill)."""
    col = ForeignRatioSnapshot.get_pymongo_collection()
    latest = await col.find_one({}, sort=[("date", -1)])
    if not latest:
        return {"written": 0}
    base = latest["date"]
    rows = await col.find({"date": base}).to_list(length=None)
    d1w, d1m = base - timedelta(days=7), base - timedelta(days=30)
    ops, n = [], 0
    for r in rows:
        fr = r.get("foreign_ratio")
        if fr is None:
            continue
        for d, chg in ((d1w, r.get("chg_1w")), (d1m, r.get("chg_1m"))):
            if chg is None:
                continue
            # $setOnInsert: never overwrite a real (already-captured) snapshot
            ops.append(UpdateOne(
                {"symbol": r["symbol"], "date": d},
                {"$setOnInsert": {"symbol": r["symbol"], "date": d,
                                  "foreign_ratio": round(fr - chg, 4), "chg_1w": None, "chg_1m": None}},
                upsert=True))
            n += 1
    if ops:
        await col.bulk_write(ops, ordered=False)
    return {"base_date": str(base.date()), "reconstructed_points": n}


# ---- Capital events / dividends (per symbol) ----
_KIND = {"01": "bedelli", "02": "bedelsiz", "03": "bedelli_bedelsiz", "04": "temettu", "09": "temettu_hisse"}


async def ingest_capital_events(symbols: list[str]) -> dict:
    col = CapitalEvent.get_pymongo_collection()
    acol = AnalystData.get_pymongo_collection()
    ok, failed, analyst_n = 0, [], 0
    for i, sym in enumerate(symbols, 1):
        try:
            events = await asyncio.to_thread(source.fetch_capital_events, sym)
            ops = []
            for e in events:
                kind = _KIND.get(str(e.get("SHT_KODU")), None)
                if kind is None:
                    continue
                ts = e.get("SHHE_TARIH")
                if not ts:
                    continue
                ed = datetime.fromtimestamp(int(ts) / 1000, tz=UTC)
                doc = {
                    "symbol": sym, "event_date": ed, "kind": kind,
                    "rights_ratio": _non_negative_ratio(e.get("SHHE_BDLI_ORAN")),
                    "bonus_ratio": _non_negative_ratio(e.get("SHHE_BDSZ_IK_ORAN")),
                    "cash_dividend_ratio": _non_negative_ratio(e.get("SHHE_NAKIT_TM_ORAN")),
                }
                ops.append(UpdateOne(
                    {"symbol": sym, "event_date": ed, "kind": kind}, {"$set": doc}, upsert=True))
            if ops:
                await col.bulk_write(ops, ordered=False)
            # İş Yatırım analyst view (ONERI/HEDEF_FIYAT) — same response, current values
            rec = next((e for e in events if e.get("ONERI") or e.get("HEDEF_FIYAT")), None)
            if rec:
                target = source.parse_tr_number(rec.get("HEDEF_FIYAT"))
                if target:
                    await acol.update_one(
                        {"symbol": sym},
                        {"$set": {
                            "symbol": sym, "target_mean": target,
                            "rec_key": _ONERI.get(str(rec.get("ONERI") or "").strip().upper()),
                            "upside": source.parse_tr_number(rec.get("GETIRI_POT")),
                            "n_analysts": None, "source": "isyatirim",
                            "fetched_at": datetime.now(UTC),
                        }},
                        upsert=True,
                    )
                    analyst_n += 1
            ok += 1
        except Exception as e:  # noqa: BLE001
            failed.append(sym)
            print(f"  ! {sym}: {e}")
        if i % 30 == 0:
            print(f"  ...{i}/{len(symbols)} (ok={ok} analyst={analyst_n} failed={len(failed)})")
    return {"ok": ok, "analyst": analyst_n, "failed": failed}


# ---- MaliTablo annual financials (PIT-stamped) ----
async def ingest_financials(symbols: list[str], n_years: int = 4) -> dict:
    cur_year = datetime.now(UTC).year
    years = [cur_year - 1 - k for k in range(n_years)]  # latest fully-released annuals
    periods = [(y, 12) for y in years]
    col = IsyFinancials.get_pymongo_collection()
    ok, failed = 0, []
    for i, sym in enumerate(symbols, 1):
        try:
            rows = await asyncio.to_thread(source.fetch_mali_tablo, sym, periods, "XI_29")
            by_code = {r.get("itemCode"): r for r in rows}
            ops = []
            for idx, y in enumerate(years):
                vkey = f"value{idx + 1}"

                def g(code, _v=vkey, _bc=by_code):
                    r = _bc.get(code)
                    return source.parse_tr_number(r.get(_v)) if r else None

                # net_income: PARENT share (3Z, "Ana Ortaklık Payları"); fallback total (3L)
                ni = g("3Z")
                if ni is None:
                    ni = g("3L")
                doc = {
                    "symbol": sym, "fiscal_year": y,
                    "period_end": datetime(y, 12, 31, tzinfo=UTC),
                    "available_at": datetime(y, 12, 31, tzinfo=UTC) + timedelta(days=DISCLOSURE_DELAY_DAYS),
                    "financial_group": "XI_29",
                    "net_income": ni, "total_revenue": g("3C"), "gross_profit": g("3D"),
                    "total_assets": g("1BL"), "current_assets": g("1A"),
                    "current_liabilities": g("2A"), "long_term_debt": g("2B"),
                    "equity": g("2N"), "operating_cash_flow": g("4C"),
                }
                cl, ltd = doc["current_liabilities"], doc["long_term_debt"]
                if cl is not None and ltd is not None:
                    doc["total_liabilities"] = cl + ltd
                if any(doc[f] is not None for f in
                       ("net_income", "total_assets", "total_revenue", "operating_cash_flow")):
                    ops.append(UpdateOne({"symbol": sym, "fiscal_year": y}, {"$set": doc}, upsert=True))
            if ops:
                await col.bulk_write(ops, ordered=False)
            ok += 1
        except Exception as e:  # noqa: BLE001
            failed.append(sym)
            print(f"  ! {sym}: {e}")
        if i % 30 == 0:
            print(f"  ...{i}/{len(symbols)} (ok={ok} failed={len(failed)})")
    return {"ok": ok, "failed": failed}


async def _eligible_nonfinancial() -> list[str]:
    sectors = await all_sectors()
    return [s for s in await scoring_universe() if sectors.get(s) not in EXCLUDED_SECTORS]


async def bootstrap_isyatirim() -> dict:
    await init_db()
    universe = await scoring_universe()
    nonfin = await _eligible_nonfinancial()
    print(f"Foreign snapshot (all {len(universe)})...")
    fs = await ingest_foreign_snapshot()
    print(f"  {fs}")
    print(f"Capital events ({len(universe)})...")
    ce = await ingest_capital_events(universe)
    print(f"  capital: ok={ce['ok']} failed={len(ce['failed'])}")
    print(f"MaliTablo financials ({len(nonfin)} non-financial)...")
    fin = await ingest_financials(nonfin)
    print(f"  financials: ok={fin['ok']} failed={len(fin['failed'])}")
    return {"foreign": fs, "capital": ce, "financials": fin}
