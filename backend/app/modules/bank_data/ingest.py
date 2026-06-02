"""TBB per-bank quarterly ratios → BankRatio (PIT-stamped).

TBB does NOT expose the per-bank "Seçilmiş Rasyolar" workbook as a static .xlsx link
(its site uses a JS report viewer / verisistemi.tbb.org.tr report API). So this ingests
from a local .xlsx you drop in data/seed/ (or pass a path): download the quarterly
"Banka Bazında Seçilmiş Rasyolar" workbook from tbb.org.tr. The parser maps Turkish
ratio columns → {car_ratio, npl_ratio, roe, nim, cost_to_income}, normalises %→fraction,
and stamps available_at = period_end + 75 days (conservative disclosure lag).

Until a TBB file is provided, bank_quality runs on the seed (data/seed/bank_ratios.csv,
7 major banks). This module expands coverage + adds PIT history when fed a TBB workbook.
"""
from __future__ import annotations

import asyncio
import glob
from datetime import UTC, datetime, timedelta

from app.core.config import SEED_DIR
from app.core.db import init_db
from app.modules.universe.models import BankRatio

DISCLOSURE_DELAY_DAYS = 75

# TBB Turkish column header fragments → our field (lower-cased contains-match).
COLUMN_MAP = {
    "car_ratio": ["sermaye yeterlilik", "syr"],
    "npl_ratio": ["takipteki", "tgr", "npl"],
    "roe": ["özkaynak kar", "ozkaynak kar", "roe", "özkaynak getiri"],
    "nim": ["net faiz mar", "nim"],
    "cost_to_income": ["gider/gelir", "gider / gelir", "maliyet/gelir", "cost"],
}

# Bank short-name fragment → BIST ticker (TBB lists full bank names).
BANK_NAME_TO_TICKER = {
    "akbank": "AKBNK", "garanti": "GARAN", "yapı ve kredi": "YKBNK", "yapi ve kredi": "YKBNK",
    "iş bankası": "ISCTR", "is bankasi": "ISCTR", "türkiye iş": "ISCTR",
    "vakıflar": "VAKBN", "vakif": "VAKBN", "halk bank": "HALKB", "halkbank": "HALKB",
    "şekerbank": "SKBNK", "sekerbank": "SKBNK", "tskb": "TSKB", "kalkınma": "TSKB",
    "qnb": "QNBTR", "albaraka": "ALBRK", "i̇cbc": "ICBCT", "icbc": "ICBCT",
}


def _norm_fraction(v: float | None) -> float | None:
    if v is None:
        return None
    return v / 100.0 if abs(v) > 1.5 else v  # TBB gives %; store as fraction


def parse_tbb_excel(path: str, period: str, period_end: datetime) -> list[dict]:
    """Parse one TBB per-bank ratios workbook. Best-effort header matching."""
    import pandas as pd

    raw = pd.read_excel(path, header=None)
    # find the header row (the one containing 'banka' or the ratio names)
    header_row = None
    for i in range(min(15, len(raw))):
        joined = " ".join(str(x).lower() for x in raw.iloc[i].tolist())
        if "banka" in joined or "sermaye yeterlilik" in joined:
            header_row = i
            break
    if header_row is None:
        return []
    df = pd.read_excel(path, header=header_row)
    cols = {str(c).lower().strip(): c for c in df.columns}

    def find_col(fragments):
        for low, orig in cols.items():
            if any(fr in low for fr in fragments):
                return orig
        return None

    name_col = next((cols[low] for low in cols if "banka" in low or "ünvan" in low), df.columns[0])
    field_cols = {f: find_col(fr) for f, fr in COLUMN_MAP.items()}

    out = []
    avail = period_end + timedelta(days=DISCLOSURE_DELAY_DAYS)
    for _, row in df.iterrows():
        name = str(row.get(name_col, "")).lower().strip()
        ticker = next((t for frag, t in BANK_NAME_TO_TICKER.items() if frag in name), None)
        if not ticker:
            continue
        doc = {"symbol": ticker, "period": period, "period_end": period_end,
               "available_at": avail, "source": "tbb"}
        has = False
        for field, col in field_cols.items():
            if col is None:
                continue
            try:
                val = _norm_fraction(float(row[col]))
            except (ValueError, TypeError):
                val = None
            doc[field] = val
            has = has or val is not None
        if has:
            out.append(doc)
    return out


async def ingest_tbb_file(path: str, period: str, period_end: datetime) -> int:
    from pymongo import UpdateOne

    docs = parse_tbb_excel(path, period, period_end)
    if not docs:
        return 0
    col = BankRatio.get_pymongo_collection()
    await col.bulk_write(
        [UpdateOne({"symbol": d["symbol"], "period": d["period"]}, {"$set": d}, upsert=True) for d in docs],
        ordered=False,
    )
    return len(docs)


async def ingest_isyatirim_bank_ratios() -> dict:
    """Derive ROE/ROA per bank from İş Yatırım UFRS MaliTablo (latest annual).
    Fills banks the TBB/seed lacks (e.g. ICBCT/SKBNK/TSKB) so bank_quality covers all banks.
    UFRS codes: 3Z=net income, 2O=equity, 1Z=total assets."""
    from app.modules.isyatirim.source import fetch_mali_tablo
    from app.modules.universe.repository import all_sectors

    sectors = await all_sectors()
    banks = sorted([s for s, v in sectors.items() if v == "Banka"])
    cur_year = datetime.now(UTC).year
    periods = [(cur_year - 1 - k, 12) for k in range(4)]
    y0 = periods[0][0]
    col = BankRatio.get_pymongo_collection()
    n = 0
    for sym in banks:
        try:
            rows = await asyncio.to_thread(fetch_mali_tablo, sym, periods, "UFRS")
            m = {r.get("itemCode"): r.get("value1") for r in rows}
            ni, eq, ta = m.get("3Z"), m.get("2O"), m.get("1Z")
            ni = float(ni) if ni not in (None, "") else None
            eq = float(eq) if eq not in (None, "") else None
            ta = float(ta) if ta not in (None, "") else None
            roe = (ni / eq) if (ni is not None and eq) else None
            roa = (ni / ta) if (ni is not None and ta) else None
            if roe is None and roa is None:
                continue
            pe = datetime(y0, 12, 31, tzinfo=UTC)
            await col.update_one(
                {"symbol": sym, "period": f"{y0}Y-IY"},
                {"$set": {"symbol": sym, "period": f"{y0}Y-IY", "roe": roe, "roa": roa,
                          "period_end": pe, "available_at": pe + timedelta(days=DISCLOSURE_DELAY_DAYS),
                          "source": "isyatirim"}},
                upsert=True,
            )
            n += 1
        except Exception as e:  # noqa: BLE001
            print(f"  ! {sym}: {e}")
    print(f"  İş Yatırım UFRS bank ROE/ROA: {n}/{len(banks)} banka")
    return {"isyatirim_banks": n}


async def bootstrap_bank_ratios() -> dict:
    """Ingest any TBB workbooks dropped in data/seed/ + İş Yatırım UFRS ROE/ROA fallback."""
    await init_db()
    iy = await ingest_isyatirim_bank_ratios()
    files = sorted(glob.glob(str(SEED_DIR / "tbb_*.xlsx")))
    total = 0
    for f in files:
        # expect period in filename, e.g. tbb_secilmis_rasyolar_2025Q1.xlsx
        import re
        m = re.search(r"(\d{4})Q([1-4])", f)
        if not m:
            print(f"  ! {f}: filename needs YYYYQn period; skipped")
            continue
        y, q = int(m.group(1)), int(m.group(2))
        period_end = datetime(y, q * 3, 1, tzinfo=UTC) + timedelta(days=31)
        period_end = period_end.replace(day=1) - timedelta(days=1)  # quarter month-end-ish
        n = await ingest_tbb_file(f, f"{y}Q{q}", period_end)
        print(f"  {f} → {n} banks")
        total += n
    if not files:
        existing = await BankRatio.find_all().count()
        print("  No TBB .xlsx in data/seed/ (drop 'tbb_*_YYYYQn.xlsx' to expand).")
        print(f"  bank_quality currently runs on {existing} seed rows.")
    return {"isyatirim_banks": iy["isyatirim_banks"], "tbb_files": len(files), "tbb_rows": total}
