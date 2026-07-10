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
    ResidualMomentum(),
]

# Observability algorithms run every pass and populate Signal.scores, but do NOT
# enter combined_score. Bank quality is diagnostic only; no insurance-quality
# algorithm exists until point-in-time insurer data is supplied.
OBSERVABILITY: list[Algorithm] = [
    MomentumAcceleration(),
    MeanReversionRSI(),
    ShortMomentum3_1(),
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
    HealthScore(),
]

ALL: list[Algorithm] = SCORING + OBSERVABILITY
BY_ID: dict[str, Algorithm] = {a.id: a for a in ALL}
SCORE_KEY: dict[str, str] = {a.id: a.score_key for a in ALL}
