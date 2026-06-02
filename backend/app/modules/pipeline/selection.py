"""Sector-aware pick selection. Soft cap per sector so the top-N isn't one sector."""
from __future__ import annotations

from app.domain.enums import Label
from app.domain.types import ScoredSymbol

BUYABLE = {Label.STRONG_BUY.value, Label.BUY.value}


def select_sector_aware(
    scored: list[ScoredSymbol], top_n: int, sector_cap: int
) -> list[ScoredSymbol]:
    candidates = [s for s in scored if s.label in BUYABLE and s.combined_score is not None]
    # `scored` is already deterministically ordered by (-combined, symbol).
    picks: list[ScoredSymbol] = []
    per_sector: dict[str, int] = {}
    for s in candidates:
        sec = s.sector or "?"
        if per_sector.get(sec, 0) >= sector_cap:
            continue
        picks.append(s)
        per_sector[sec] = per_sector.get(sec, 0) + 1
        if len(picks) >= top_n:
            break
    # relax the cap if we couldn't fill top_n
    if len(picks) < top_n:
        chosen = {s.symbol for s in picks}
        for s in candidates:
            if s.symbol in chosen:
                continue
            picks.append(s)
            if len(picks) >= top_n:
                break
    return picks[:top_n]
