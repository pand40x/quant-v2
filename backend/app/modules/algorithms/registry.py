"""Algorithm registry — instantiates the engine's algorithms and groups them.

Scoring vs observability is a property of THIS list, not of the algorithm class.
Promotion of an observability algo to scoring is a Phase-2 backtest decision.
"""
from __future__ import annotations

from app.modules.algorithms.base import Algorithm
from app.modules.algorithms.observability.analyst import AnalystConsensus
from app.modules.algorithms.observability.bank_quality import BankQuality
from app.modules.algorithms.observability.dilution_flag import DilutionFlag
from app.modules.algorithms.observability.foreign_flow import ForeignFlow
from app.modules.algorithms.observability.gross_profitability import GrossProfitability
from app.modules.algorithms.observability.health_score import HealthScore
from app.modules.algorithms.observability.low_risk_momentum import LowRiskMomentum
from app.modules.algorithms.observability.low_volatility import LowVolatility
from app.modules.algorithms.observability.piotroski import PiotroskiFScore
from app.modules.algorithms.observability.quality_value_momentum import QualityValueMomentum
from app.modules.algorithms.observability.residual_momentum import ResidualMomentum
from app.modules.algorithms.observability.value_composite import ValueComposite
from app.modules.algorithms.scoring.fifty_two_week import FiftyTwoWeek
from app.modules.algorithms.scoring.mean_reversion_rsi import MeanReversionRSI
from app.modules.algorithms.scoring.momentum_12_1 import Momentum12_1
from app.modules.algorithms.scoring.momentum_acceleration import MomentumAcceleration
from app.modules.algorithms.scoring.relative_breakout import RelativeBreakoutVsIndex
from app.modules.algorithms.scoring.sector_rotation_short import SectorRotationShort
from app.modules.algorithms.scoring.short_momentum_3_1 import ShortMomentum3_1
from app.modules.algorithms.scoring.trend_leaders import TrendLeaders
from app.modules.algorithms.vol_filter import VolFilter

SCORING: list[Algorithm] = [
    Momentum12_1(),
    TrendLeaders(),
    FiftyTwoWeek(),
    SectorRotationShort(),
    RelativeBreakoutVsIndex(),
    ResidualMomentum(),  # Faz 4/H6 — promoted from observability (OOS+DSR passed);
                         # Faz 5 — re-weighted 0.03→0.14 (OOS+DSR validated).
]

# Observability algorithms run every pass and populate Signal.scores, but do NOT
# enter combined_score. (Bank/insurance quality are intentionally absent — disabled
# until their point-in-time data is supplied.)
OBSERVABILITY: list[Algorithm] = [
    # De-scored in Faz 5: negative-IC / pure-noise on real BIST data (OOS-validated removal).
    MomentumAcceleration(),  # IC -0.044, t=-2.09 (significant negative)
    MeanReversionRSI(),       # IC +0.003, t=0.17 (noise)
    ShortMomentum3_1(),       # IC -0.001, t=-0.05 (noise)
    VolFilter(),
    LowRiskMomentum(),
    PiotroskiFScore(),
    AnalystConsensus(),
    QualityValueMomentum(),
    ValueComposite(),
    GrossProfitability(),
    LowVolatility(),
    ForeignFlow(),
    DilutionFlag(),
    BankQuality(),
    HealthScore(),  # 6-component health composite — tested for scoring (regime-cond + flat),
                    # neither passed the OOS gate; kept as observation (defensive-tilt research)
]

ALL: list[Algorithm] = SCORING + OBSERVABILITY
BY_ID: dict[str, Algorithm] = {a.id: a for a in ALL}
SCORE_KEY: dict[str, str] = {a.id: a.score_key for a in ALL}
