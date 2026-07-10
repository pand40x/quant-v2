"""Official Borsa İstanbul listing/delisting workbook adapter."""
from __future__ import annotations

import warnings
from datetime import UTC, datetime
from io import BytesIO
from zipfile import ZipFile

import openpyxl
import requests
import xlrd

LISTINGS_URL = "https://www.borsaistanbul.com/datum/ilkislem.zip"
DELISTINGS_URL = (
    "https://www.borsaistanbul.com/datum/IslemSirasiKapananSirketler.xls"
)


def _symbol(value: object) -> str | None:
    text = str(value or "").strip().upper()
    if not text.endswith(".E"):
        return None
    ticker = text[:-2]
    return ticker if ticker.isalnum() and 2 <= len(ticker) <= 8 else None


def _utc(value: object, *, datemode: int | None = None) -> datetime | None:
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC)
    if isinstance(value, (int, float)) and datemode is not None:
        parts = xlrd.xldate_as_datetime(value, datemode)
        return parts.replace(tzinfo=UTC)
    return None


def parse_listing_workbook(payload: bytes) -> dict[str, dict]:
    archive = ZipFile(BytesIO(payload))
    workbook_name = next(name for name in archive.namelist() if name.endswith(".xlsx"))
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message="Workbook contains no default style", category=UserWarning
        )
        workbook = openpyxl.load_workbook(
            BytesIO(archive.read(workbook_name)), read_only=True, data_only=True
        )
    sheet = workbook[workbook.sheetnames[0]]
    out: dict[str, dict] = {}
    for row in sheet.iter_rows(min_row=2, values_only=True):
        symbol = _symbol(row[1] if len(row) > 1 else None)
        listed_at = _utc(row[4] if len(row) > 4 else None) or _utc(
            row[3] if len(row) > 3 else None
        )
        if symbol is None or listed_at is None:
            continue
        out[symbol] = {
            "symbol": symbol,
            "listed_at": listed_at,
            "delisted_at": None,
            "company_name": str(row[2]).strip() if len(row) > 2 and row[2] else None,
            "source": "borsa_istanbul_first_trading_date",
        }
    return out


def parse_delisting_workbook(payload: bytes) -> dict[str, datetime]:
    workbook = xlrd.open_workbook(file_contents=payload)
    sheet = workbook.sheet_by_index(0)
    out: dict[str, datetime] = {}
    for index in range(4, sheet.nrows):
        row = sheet.row_values(index)
        symbol = _symbol(row[0] if row else None)
        delisted_at = _utc(row[2] if len(row) > 2 else None, datemode=workbook.datemode)
        if symbol is not None and delisted_at is not None:
            out[symbol] = delisted_at
    return out


def fetch_listing_periods(timeout: float = 30.0) -> list[dict]:
    listings_response = requests.get(LISTINGS_URL, timeout=timeout)
    listings_response.raise_for_status()
    delistings_response = requests.get(DELISTINGS_URL, timeout=timeout)
    delistings_response.raise_for_status()
    listings = parse_listing_workbook(listings_response.content)
    delistings = parse_delisting_workbook(delistings_response.content)
    for symbol, delisted_at in delistings.items():
        row = listings.get(symbol)
        if row is not None:
            row["delisted_at"] = delisted_at
        else:
            # The first-trade workbook can omit very old renamed codes. Retain
            # the delisting event with a conservative early epoch; price-history
            # availability remains the actual entry gate.
            listings[symbol] = {
                "symbol": symbol,
                "listed_at": datetime(1900, 1, 1, tzinfo=UTC),
                "delisted_at": delisted_at,
                "company_name": None,
                "source": "borsa_istanbul_delisted_only",
            }
    return sorted(listings.values(), key=lambda row: row["symbol"])
