"""
strategies
==========
Modul strategi trading price-action, machine learning, dan multi-strategy engine.
"""

from strategies.base import (
    MarketRegime,
    StrategyProvider,
    StrategySignal,
    classify_session,
    compute_market_regime,
    simple_atr,
)
from strategies.bollinger_reversion import BollingerMeanReversionStrategy
from strategies.candle_pattern import CandlePatternStrategy
from strategies.divergence import DivergenceStrategy
from strategies.donchian_breakout import DonchianBreakoutStrategy
from strategies.dxy_correlation import DXYCorrelationStrategy
from strategies.elliott_wave import ElliottWaveStrategy
from strategies.fibonacci_retrace import FibonacciRetraceStrategy
from strategies.fvg import FVGStrategy
from strategies.ichimoku_cloud import IchimokuCloudStrategy
from strategies.ict_killzone import ICTKillZoneStrategy
from strategies.liquidity import LiquidityStrategy
from strategies.market_structure import MarketStructureStrategy
from strategies.multi_strategy_engine import (
    STRATEGY_MAGIC_NUMBERS,
    MultiStrategyEngine,
)
from strategies.observer import MultiStrategyObserver
from strategies.order_block import OrderBlockStrategy
from strategies.premium_discount import PremiumDiscountStrategy
from strategies.session_breakout import SessionBreakoutStrategy
from strategies.snr import SNRStrategy

__all__ = [
    "StrategySignal",
    "StrategyProvider",
    "MarketRegime",
    "classify_session",
    "compute_market_regime",
    "simple_atr",
    "SNRStrategy",
    "FVGStrategy",
    "OrderBlockStrategy",
    "LiquidityStrategy",
    "ElliottWaveStrategy",
    "MarketStructureStrategy",
    "DivergenceStrategy",
    "SessionBreakoutStrategy",
    "DXYCorrelationStrategy",
    "BollingerMeanReversionStrategy",
    "PremiumDiscountStrategy",
    "FibonacciRetraceStrategy",
    "ICTKillZoneStrategy",
    "CandlePatternStrategy",
    "DonchianBreakoutStrategy",
    "IchimokuCloudStrategy",
    "MultiStrategyObserver",
    "MultiStrategyEngine",
    "STRATEGY_MAGIC_NUMBERS",
]
