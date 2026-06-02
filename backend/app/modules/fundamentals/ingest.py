from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pandas as pd
import yfinance as yf
from pymongo import UpdateOne

from app.core.db import init_db
from app.modules.fundamentals.models import AnalystData, Fundamentals
from app.modules.market_data.yfinance_source import yahoo_ticker
from app.modules.universe.repository import all_sectors
from app.modules.universe.seed import scoring_universe

# Banks & insurance are DISABLED for now (their data comes later).
EXCLUDED_SECTORS = {"Banka", "Sigorta"}

_BS = {
    "total_assets": ["Total Assets"],
    "current_assets": ["Current Assets"],
    "current_liabilities": ["Current Liabilities"],
    "total_liabilities": ["Total Liabilities Net Minority Interest", "Total Liabilities"],
    "long_term_debt": ["Long Term Debt"],
    "shares": ["Ordinary Shares Number", "Share Issued"],
}
_FIN = {"net_income": ["Net Income"], "total_revenue": ["Total Revenue"], "gross_profit": ["Gross Profit"]}
_CF = {"operating_cash_flow": ["Operating Cash Flow"]}


def _get(df: pd.DataFrame | None, names: list[str], col) -> float | None:
    if df is None or df.empty or col not in df.columns:
        return None
    for n in names:
        if n in df.index:
            v = df.loc[n, col]
            if pd.notna(v):
                return float(v)
    return None


def fetch_symbol(symbol: str, years: int = 3) -> tuple[list[dict], dict | None]:
    t = yf.Ticker(yahoo_ticker(symbol))
    fin, bs, cf = t.financials, t.balance_sheet, t.cashflow
    info = t.info or {}

    cols = list(bs.columns) if bs is not None and not bs.empty else []
    cols = sorted([c for c in cols if pd.notna(c)], reverse=True)[:years]
    funds: list[dict] = []
    for col in cols:
        period_end = pd.Timestamp(col).to_pydatetime()
        doc = {
            "symbol": symbol,
            "fiscal_year": period_end.year,
            "period_end": period_end,
            "release_date": period_end + timedelta(days=90),
        }
        for field, names in {**_FIN, **_CF}.items():
            doc[field] = _get(fin if field in _FIN else cf, names, col)
        for field, names in _BS.items():
            doc[field] = _get(bs, names, col)
        funds.append(doc)

    analyst = None
    tgt = info.get("targetMeanPrice")
    na = info.get("numberOfAnalystOpinions")
    company_name = info.get("longName") or info.get("displayName") or info.get("shortName")
    short_name = info.get("shortName") or info.get("displayName") or info.get("longName")
    if tgt or na or company_name or short_name:
        analyst = {
            "symbol": symbol,
            "company_name": str(company_name) if company_name else None,
            "short_name": str(short_name) if short_name else None,
            "target_mean": float(tgt) if tgt else None,
            "n_analysts": int(na) if na else None,
            "rec_key": info.get("recommendationKey"),
            "last_price": float(info.get("currentPrice") or info.get("regularMarketPrice") or 0) or None,
            "fetched_at": datetime.now(UTC),
        }
    return funds, analyst


async def ingest_fundamentals_and_analysts(symbols: list[str]) -> dict:
    fcol = Fundamentals.get_pymongo_collection()
    acol = AnalystData.get_pymongo_collection()
    ok_f = ok_a = 0
    failed: list[str] = []
    for i, sym in enumerate(symbols, 1):
        try:
            funds, analyst = await asyncio.to_thread(fetch_symbol, sym)
            if funds:
                await fcol.bulk_write(
                    [UpdateOne({"symbol": sym, "fiscal_year": d["fiscal_year"]}, {"$set": d}, upsert=True) for d in funds],
                    ordered=False,
                )
                ok_f += 1
            if analyst:
                await acol.update_one({"symbol": sym}, {"$set": analyst}, upsert=True)
                ok_a += 1
        except Exception as e:  # noqa: BLE001
            failed.append(sym)
            print(f"  ! {sym}: {e}")
        if i % 25 == 0:
            print(f"  ...{i}/{len(symbols)} (fund={ok_f} analyst={ok_a} failed={len(failed)})")
    return {"fundamentals": ok_f, "analyst": ok_a, "failed": failed}


async def bootstrap_fundamentals() -> dict:
    await init_db()
    sectors = await all_sectors()
    universe = await scoring_universe()
    symbols = [s for s in universe if sectors.get(s) not in EXCLUDED_SECTORS]
    print(f"Ingesting fundamentals + analysts for {len(symbols)} symbols (banks/insurance excluded)...")
    return await ingest_fundamentals_and_analysts(symbols)
