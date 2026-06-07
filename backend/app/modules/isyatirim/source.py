"""İş Yatırım data adapter — the ONLY place that knows İş Yatırım's (unofficial)
AJAX endpoints. MaliTablo is anonymous; screener + capital events need a session
cookie obtained by first GETting the relevant page.

NOTE: these are unofficial endpoints; schema may change. SSL verify is disabled
(İş Yatırım's cert chain is flaky) — acceptable for a personal scanner; document.
"""
from __future__ import annotations

import json

import requests
import urllib3

_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120 Safari/537.36"
)
_BASE = "https://www.isyatirim.com.tr"
_SCREENER_PAGE = f"{_BASE}/tr-tr/analiz/hisse/Sayfalar/gelismis-hisse-arama.aspx"
_CARD_PAGE = f"{_BASE}/tr-tr/analiz/hisse/Sayfalar/sirket-karti.aspx"

_session: requests.Session | None = None


def _sess() -> requests.Session:
    global _session
    if _session is None:
        # Suppress the verify=False warning only here, when İş Yatırım is actually used —
        # not at import time, so unrelated HTTPS clients keep their SSL warnings.
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        s = requests.Session()
        s.headers.update({"User-Agent": _UA})
        s.verify = False
        s.get(_SCREENER_PAGE, timeout=25)  # seed ASP.NET_SessionId
        _session = s
    return _session


def _post_webmethod(url: str, body: dict, referer: str) -> list[dict]:
    s = _sess()
    hdr = {
        "Content-Type": "application/json; charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": referer,
    }
    r = s.post(url, data=json.dumps(body), headers=hdr, timeout=30)
    r.raise_for_status()
    d = r.json()
    payload = d.get("d", d)
    return json.loads(payload) if isinstance(payload, str) else payload


# ---- MaliTablo (anonymous GET) ----
def fetch_mali_tablo(symbol: str, periods: list[tuple[int, int]], financial_group: str = "XI_29") -> list[dict]:
    """Combined balance/income/cashflow. `periods` = up to 4 (year, period) pairs.
    value1..value4 map to periods[0..3]. financial_group: XI_29 (industrials) | UFRS (banks)."""
    params = {"companyCode": symbol, "exchange": "TRY", "financialGroup": financial_group}
    for i, (y, p) in enumerate(periods[:4], 1):
        params[f"year{i}"] = y
        params[f"period{i}"] = p
    url = f"{_BASE}/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"
    r = requests.get(url, params=params, headers={"User-Agent": _UA}, timeout=30, verify=False)
    r.raise_for_status()
    return r.json().get("value", []) or []


# ---- Screener (session POST) — whole universe in one call ----
# Criteria IDs (see docs/research/isyatirim-data.md)
SCREEN_FIELDS = {
    "close": "7", "foreign_ratio": "40", "foreign_chg_1w": "44", "foreign_chg_1m": "45",
    "pe": "28", "pb": "30", "ev_ebitda": "29", "roe": "422", "roa": "423",
    "target_price": "51", "upside": "61",
}


def fetch_screener(field_ids: list[str] | None = None) -> list[dict]:
    ids = field_ids or list(SCREEN_FIELDS.values())
    crit = [[fid, "-1000000000", "1000000000", "False"] for fid in ids]
    crit[0] = ["7", "0.0001", "1000000000", "False"]  # close gate ensures rows return
    url = f"{_BASE}/tr-tr/analiz/_Layouts/15/IsYatirim.Website/StockInfo/CompanyInfoAjax.aspx/getScreenerDataNEW"
    body = {"sektor": "", "endeks": "", "takip": "", "oneri": "", "criterias": crit, "lang": "1055"}
    return _post_webmethod(url, body, _SCREENER_PAGE)


# ---- Capital events / dividends (session POST, per symbol) ----
def fetch_capital_events(symbol: str) -> list[dict]:
    url = f"{_BASE}/_layouts/15/IsYatirim.Website/StockInfo/CompanyInfoAjax.aspx/GetSermayeArttirimlari"
    body = {"hisseKodu": symbol, "hisseTanimKodu": "", "yil": 0, "zaman": "HEPSI",
            "endeksKodu": "09", "sektorKodu": ""}
    return _post_webmethod(url, body, f"{_CARD_PAGE}?hisse={symbol}")


def parse_tr_number(v) -> float | None:
    """İş Yatırım emits dot-decimal strings ("22.06") in the screener and JSON numbers
    in MaliTablo. Try plain float first; fall back to tr-format ("1.234,56") only if that
    fails — so dot-decimals are never mis-read as thousands separators."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    try:
        return float(s)
    except ValueError:
        pass
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None
