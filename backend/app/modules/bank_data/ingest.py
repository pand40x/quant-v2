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
import re
import unicodedata
from datetime import UTC, datetime, timedelta

from app.core.config import SEED_DIR
from app.core.db import init_db
from app.modules.universe.models import BankRatio

DISCLOSURE_DELAY_DAYS = 75
ANNUAL_DISCLOSURE_DELAY_DAYS = 180

# TBB Turkish column header fragments → our field (lower-cased contains-match).
COLUMN_MAP = {
    "car_ratio": ["sermaye yeterlilik", "syr"],
    "npl_ratio": ["takipteki", "tgr", "npl"],
    "roe": ["özkaynak kar", "ozkaynak kar", "roe", "özkaynak getiri"],
    "nim": ["net faiz mar", "nim"],
    "cost_to_income": ["gider/gelir", "gider / gelir", "maliyet/gelir", "cost"],
}

ANNUAL_SHEET_MAP = {
    "Sermaye Yeterliliği": {
        "car_ratio": ["sermaye yeterliliği oranı", "sermaye yeterliligi orani"],
    },
    "Aktif Kalitesi": {
        "npl_ratio": ["donuk alacaklar / toplam krediler", "donuk alacaklar", "takipteki"],
    },
    "Karlılık": {
        "roa": ["ortalama aktif karlılığı", "ortalama aktif karliligi"],
        "roe": ["ortalama özkaynak karlılığı", "ortalama ozkaynak karliligi"],
    },
    "Gelir-Gider Yapısı": {
        "nim": [
            "özel karşılıklar sonrası net faiz geliri / toplam varlıklar",
            "ozel karsiliklar sonrasi net faiz geliri / toplam varliklar",
            "net faiz geliri / toplam varlıklar",
            "net faiz geliri / toplam varliklar",
        ],
        "cost_to_income": [
            "diğer faaliyet giderleri / faaliyet brüt karı",
            "diger faaliyet giderleri / faaliyet brut kari",
        ],
    },
}

# Bank short-name fragment → BIST ticker (TBB lists full bank names).
BANK_NAME_TO_TICKER = {
    "akbank": "AKBNK", "garanti": "GARAN", "yapı ve kredi": "YKBNK", "yapi ve kredi": "YKBNK",
    "iş bankası": "ISCTR", "is bankasi": "ISCTR", "türkiye iş": "ISCTR",
    "vakıflar": "VAKBN", "vakif": "VAKBN", "halk bank": "HALKB", "halkbank": "HALKB",
    "şekerbank": "SKBNK", "sekerbank": "SKBNK", "tskb": "TSKB", "kalkınma": "TSKB",
    "qnb": "QNBTR", "albaraka": "ALBRK", "i̇cbc": "ICBCT", "icbc": "ICBCT",
}


def _norm_text(v: object) -> str:
    text = unicodedata.normalize("NFKD", str(v).casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip()


def _ticker_from_bank_name(name: object) -> str | None:
    low = _norm_text(name)
    return next((t for frag, t in BANK_NAME_TO_TICKER.items() if _norm_text(frag) in low), None)


def _norm_fraction(v: float | None) -> float | None:
    if v is None:
        return None
    return v / 100.0 if abs(v) > 1.5 else v  # TBB gives %; store as fraction


def _available_at_for_period(period: str, period_end: datetime) -> datetime:
    delay = ANNUAL_DISCLOSURE_DELAY_DAYS if period.endswith("Y") else DISCLOSURE_DELAY_DAYS
    return period_end + timedelta(days=delay)


def _period_end_from_str(period: str) -> datetime | None:
    """Derive a period-end date from a label like '2026Q1', '2024Y' or '2024Y-IY'."""
    qm = re.match(r"(\d{4})Q([1-4])", period)
    if qm:
        y, q = int(qm.group(1)), int(qm.group(2))
        end = datetime(y, q * 3, 1, tzinfo=UTC) + timedelta(days=31)
        return end.replace(day=1) - timedelta(days=1)
    ym = re.match(r"(\d{4})Y", period)
    if ym:
        return datetime(int(ym.group(1)), 12, 31, tzinfo=UTC)
    return None


def _year_cell(v: object) -> int | None:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _parse_tbb_annual_workbook(xl, period: str, period_end: datetime) -> list[dict]:
    import pandas as pd

    year_match = re.match(r"(\d{4})", period)
    if not year_match:
        return []
    target_year = int(year_match.group(1))
    docs: dict[str, dict] = {}
    available_at = _available_at_for_period(period, period_end)

    for sheet, field_map in ANNUAL_SHEET_MAP.items():
        if sheet not in xl.sheet_names:
            continue
        raw = pd.read_excel(xl, sheet_name=sheet, header=None)
        if raw.empty:
            continue

        year_row = None
        for i in range(min(10, len(raw))):
            years = [_year_cell(v) for v in raw.iloc[i].tolist()]
            if years.count(target_year) >= 1:
                year_row = i
                break
        if year_row is None or year_row == 0:
            continue
        metric_row = year_row - 1

        field_cols: dict[str, int] = {}
        active_metric = ""
        for col in range(1, raw.shape[1]):
            metric = raw.iat[metric_row, col]
            if pd.notna(metric) and str(metric).strip():
                active_metric = _norm_text(metric)
            if _year_cell(raw.iat[year_row, col]) != target_year:
                continue
            for field, fragments in field_map.items():
                if any(_norm_text(fragment) in active_metric for fragment in fragments):
                    field_cols.setdefault(field, col)

        if not field_cols:
            continue

        for _, row in raw.iloc[year_row + 1:].iterrows():
            ticker = _ticker_from_bank_name(row.iloc[0])
            if not ticker:
                continue
            doc = docs.setdefault(
                ticker,
                {
                    "symbol": ticker,
                    "period": period,
                    "period_end": period_end,
                    "available_at": available_at,
                    "source": "tbb",
                },
            )
            for field, col in field_cols.items():
                try:
                    val = float(row.iloc[col]) / 100.0
                except (ValueError, TypeError):
                    val = None
                if val is not None:
                    doc[field] = val

    return [d for d in docs.values() if any(k in d for k in ("car_ratio", "npl_ratio", "roe", "roa", "nim", "cost_to_income"))]


def parse_tbb_excel(path: str, period: str, period_end: datetime) -> list[dict]:
    """Parse one TBB per-bank ratios workbook. Best-effort header matching."""
    import pandas as pd

    xl = pd.ExcelFile(path)
    annual_docs = _parse_tbb_annual_workbook(xl, period, period_end)
    if annual_docs:
        return annual_docs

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
    avail = _available_at_for_period(period, period_end)
    for _, row in df.iterrows():
        ticker = _ticker_from_bank_name(row.get(name_col, ""))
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
    files = sorted(glob.glob(str(SEED_DIR / "tbb_*.xlsx")) + glob.glob(str(SEED_DIR / "tbb_*.xls")))
    total = 0
    for f in files:
        # expect period in filename: tbb_secilmis_rasyolar_2025Q1.xlsx or tbb_2024Y.xls
        m = re.search(r"(\d{4})Q([1-4])", f)
        annual = re.search(r"(\d{4})(?:Y)?(?=\.[^.]+$)", f)
        if not m:
            if not annual:
                print(f"  ! {f}: filename needs YYYYQn or YYYY period; skipped")
                continue
            y = int(annual.group(1))
            period, period_end = f"{y}Y", datetime(y, 12, 31, tzinfo=UTC)
        else:
            y, q = int(m.group(1)), int(m.group(2))
            period = f"{y}Q{q}"
            period_end = datetime(y, q * 3, 1, tzinfo=UTC) + timedelta(days=31)
            period_end = period_end.replace(day=1) - timedelta(days=1)  # quarter month-end-ish
        n = await ingest_tbb_file(f, period, period_end)
        print(f"  {f} → {n} banks")
        total += n
    if not files:
        existing = await BankRatio.find_all().count()
        print("  No TBB .xlsx in data/seed/ (drop 'tbb_*_YYYYQn.xlsx' to expand).")
        print(f"  bank_quality currently runs on {existing} seed rows.")
    # PIT integrity: stamp available_at on any row missing it (legacy IR-seed rows store
    # None = "seed/unknown"). Derive period_end from the period label, then cap at today —
    # if we already hold the row it is public now, so available_at must be <= today.
    col = BankRatio.get_pymongo_collection()
    now = datetime.now(UTC)
    backfilled = 0
    async for d in col.find({"available_at": None}):
        pe = d.get("period_end") or _period_end_from_str(d.get("period", ""))
        if pe is None:
            continue
        if pe.tzinfo is None:
            pe = pe.replace(tzinfo=UTC)
        avail = min(_available_at_for_period(d.get("period", ""), pe), now)
        await col.update_one({"_id": d["_id"]}, {"$set": {"period_end": pe, "available_at": avail}})
        backfilled += 1
    if backfilled:
        print(f"  PIT backfill: stamped available_at on {backfilled} row(s)")
    return {"isyatirim_banks": iy["isyatirim_banks"], "tbb_files": len(files),
            "tbb_rows": total, "pit_backfilled": backfilled}
