"""Synthetic sector indices (SYNTH_<sector>) — equal-weighted total-return proxy
built from constituent adj_close. Feeds sector_rotation_short.

We lack point-in-time shares-outstanding, so an equal-weighted return index is the
honest, deterministic choice (documented). What sector_rotation needs is the sector's
*relative* short-term move vs the index, which an EW return index captures cleanly.
"""
from __future__ import annotations

import re

import pandas as pd

_TR = str.maketrans("ÇĞİÖŞÜ", "CGIOSU")


def synth_symbol(sector: str) -> str:
    slug = sector.translate(_TR).upper()
    slug = re.sub(r"[^A-Z0-9]+", "_", slug).strip("_")
    return f"SYNTH_{slug}"


def build_sector_indices(
    panel: dict[str, pd.DataFrame], sector_of: dict[str, str]
) -> dict[str, pd.DataFrame]:
    by_sector: dict[str, list[str]] = {}
    for sym, sec in sector_of.items():
        if sym in panel:
            by_sector.setdefault(sec, []).append(sym)

    out: dict[str, pd.DataFrame] = {}
    for sector, syms in by_sector.items():
        rets = []
        vols = []
        for s in syms:
            df = panel[s]
            rets.append(df["adj_close"].pct_change())
            vols.append(df["volume"])
        if not rets:
            continue
        mean_ret = pd.concat(rets, axis=1).mean(axis=1).fillna(0.0)
        level = 100.0 * (1.0 + mean_ret).cumprod()
        volume = pd.concat(vols, axis=1).sum(axis=1)
        idx = pd.DataFrame(
            {
                "open": level,
                "high": level,
                "low": level,
                "close": level,
                "adj_close": level,
                "volume": volume,
            }
        )
        out[synth_symbol(sector)] = idx.dropna()
    return out
