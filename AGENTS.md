# AGENTS.md — quant-v2

Ajan rehberi CLAUDE.md içindedir; tekrarlanmaz, önce onu oku. En kritik kurallar:

1. `score=None` asla `0` değildir; combiner `missing_as_zero` kalır (`renormalize` yok).
2. Look-ahead yok: her şey `at` üzerinden (`df[df.index <= at]`), dolum t+1 kapanışı.
3. Backtest tek sabit 3 yıl; sonuç yalnız `performance_evidence_valid=true` ise kanıttır.
4. Ağırlık/algoritma yalnız OOS marjı + DSR çift kapısını geçerse scoring'e girer.
5. Beanie/Mongo yalnız `*/repository.py`'de; `domain/` I/O import etmez. Sır commit edilmez.
