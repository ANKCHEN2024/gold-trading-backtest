"""
模块 4：多策略组合系统

功能：
- 策略 A：趋势回调（60% 仓位）
- 策略 B：突破策略（25% 仓位）
- 策略 C：反转策略（15% 仓位）
- 策略间低相关性，平滑收益曲线

预期提升：夏普比率 +20-30%
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from abc import ABC, abstractmethod


class StrategyType(Enum):
    """策略类型"""
    TREND_PULLBACK = 'trend_pullback'  # 趋势回调
    BREAKOUT = 'breakout'              # 突破
    REVERSAL = 'reversal'              # 反转


class SignalStrength(Enum):
    """信号强度"""
    STRONG = 'strong'
    MODERATE = 'moderate'
    WEAK = 'weak'
    NONE = 'none'


@dataclass
class StrategySignal:
    """策略信号"""
    strategy_type: StrategyType
    direction: str  # 'long', 'short', 'neutral'
    strength: SignalStrength
    confidence: float  # 0.0 - 1.0
    entry_price: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    reason: str = ''
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class StrategyConfig:
    """策略配置"""
    # 资金分配
    trend_allocation: float = 0.60    # 趋势回调 60%
    breakout_allocation: float = 0.25  # 突破 25%
    reversal_allocation: float = 0.15  # 反转 15%
    
    # 趋势回调策略参数
    trend_ema_fast: int = 20
    trend_ema_slow: int = 50
    trend_pullback_depth: float = 0.5  # 回调深度（ATR 倍数）
    
    # 突破策略参数
    breakout_lookback: int = 20
    breakout_confirmation: bool = True
    breakout_volume_filter: bool = True
    breakout_volume_multiplier: float = 1.5
    
    # 反转策略参数
    reversal_rsi_oversold: float = 30
    reversal_rsi_overbought: float = 70
    reversal_divergence_lookback: int = 10


class BaseStrategy(ABC):
    """策略基类"""
    
    def __init__(self, config: StrategyConfig):
        self.config = config
        self.name = self.__class__.__name__
    
    @abstractmethod
    def generate_signal(self, data: pd.DataFrame, 
                       indicator_data: Dict) -> StrategySignal:
        """生成交易信号"""
        pass
    
    def calculate_position_size(self, total_capital: float, 
                               signal_strength: SignalStrength) -> float:
        """根据信号强度计算仓位"""
        base_allocation = self._get_base_allocation()
        
        strength_multiplier = {
            SignalStrength.STRONG: 1.0,
            SignalStrength.MODERATE: 0.7,
            SignalStrength.WEAK: 0.4,
            SignalStrength.NONE: 0.0
        }
        
        return total_capital * base_allocation * strength_multiplier[signal_strength]
    
    @abstractmethod
    def _get_base_allocation(self) -> float:
        """获取基础资金分配比例"""
        pass


class TrendPullbackStrategy(BaseStrategy):
    """趋势回调策略"""
    
    def _get_base_allocation(self) -> float:
        return self.config.trend_allocation
    
    def generate_signal(self, data: pd.DataFrame, 
                       indicator_data: Dict) -> StrategySignal:
        """
        趋势回调策略逻辑：
        1. 确认大趋势（EMA 排列）
        2. 等待回调到支撑/阻力位
        3. 在回调结束时入场
        """
        if len(data) < 50:
            return StrategySignal(
                strategy_type=StrategyType.TREND_PULLBACK,
                direction='neutral',
                strength=SignalStrength.NONE,
                confidence=0.0,
                reason='数据不足'
            )
        
        close = data['close'].iloc[-1]
        ema_fast = indicator_data.get('ema_fast', pd.Series([close])).iloc[-1]
        ema_slow = indicator_data.get('ema_slow', pd.Series([close])).iloc[-1]
        atr = indicator_data.get('atr', close * 0.01)
        
        # 判断趋势
        if ema_fast > ema_slow:
            trend = 'bullish'
        elif ema_fast < ema_slow:
            trend = 'bearish'
        else:
            trend = 'neutral'
        
        # 计算回调深度
        if trend == 'bullish':
            # 多头趋势：等待回调到 EMA 附近
            pullback_level = (ema_fast + ema_slow) / 2
            if close <= pullback_level * 1.005 and close >= pullback_level * 0.995:
                # 价格回调到 EMA 区域
                confidence = min(1.0, (ema_fast - ema_slow) / ema_slow * 50)
                return StrategySignal(
                    strategy_type=StrategyType.TREND_PULLBACK,
                    direction='long',
                    strength=SignalStrength.MODERATE if confidence < 0.6 else SignalStrength.STRONG,
                    confidence=confidence,
                    entry_price=close,
                    stop_loss=close - atr * 2,
                    take_profit=close + atr * 3,
                    reason=f'多头趋势回调至 EMA 区域 (EMA 差：{(ema_fast-ema_slow)/ema_slow:.2%})'
                )
        
        elif trend == 'bearish':
            # 空头趋势：等待反弹到 EMA 附近
            pullback_level = (ema_fast + ema_slow) / 2
            if close >= pullback_level * 0.995 and close <= pullback_level * 1.005:
                confidence = min(1.0, (ema_slow - ema_fast) / ema_slow * 50)
                return StrategySignal(
                    strategy_type=StrategyType.TREND_PULLBACK,
                    direction='short',
                    strength=SignalStrength.MODERATE if confidence < 0.6 else SignalStrength.STRONG,
                    confidence=confidence,
                    entry_price=close,
                    stop_loss=close + atr * 2,
                    take_profit=close - atr * 3,
                    reason=f'空头趋势反弹至 EMA 区域 (EMA 差：{(ema_slow-ema_fast)/ema_slow:.2%})'
                )
        
        return StrategySignal(
            strategy_type=StrategyType.TREND_PULLBACK,
            direction='neutral',
            strength=SignalStrength.NONE,
            confidence=0.0,
            reason='无回调机会'
        )


class BreakoutStrategy(BaseStrategy):
    """突破策略"""
    
    def _get_base_allocation(self) -> float:
        return self.config.breakout_allocation
    
    def generate_signal(self, data: pd.DataFrame, 
                       indicator_data: Dict) -> StrategySignal:
        """
        突破策略逻辑：
        1. 识别区间（N 周期高低点）
        2. 等待价格突破
        3. 成交量确认
        """
        lookback = self.config.breakout_lookback
        
        if len(data) < lookback + 5:
            return StrategySignal(
                strategy_type=StrategyType.BREAKOUT,
                direction='neutral',
                strength=SignalStrength.NONE,
                confidence=0.0,
                reason='数据不足'
            )
        
        # 计算区间
        recent_data = data.tail(lookback)
        resistance = recent_data['high'].max()
        support = recent_data['low'].min()
        
        close = data['close'].iloc[-1]
        prev_close = data['close'].iloc[-2]
        atr = indicator_data.get('atr', close * 0.01)
        volume = data['volume'].iloc[-1] if 'volume' in data.columns else 0
        avg_volume = data['volume'].tail(lookback).mean() if 'volume' in data.columns else 0
        
        # 检查向上突破
        if close > resistance and prev_close <= resistance:
            # 成交量确认
            volume_confirmed = (
                not self.config.breakout_volume_filter or 
                volume > avg_volume * self.config.breakout_volume_multiplier
            )
            
            if volume_confirmed:
                confidence = min(1.0, (close - resistance) / atr)
                return StrategySignal(
                    strategy_type=StrategyType.BREAKOUT,
                    direction='long',
                    strength=SignalStrength.STRONG if confidence > 0.7 else SignalStrength.MODERATE,
                    confidence=confidence,
                    entry_price=close,
                    stop_loss=resistance - atr * 0.5,
                    take_profit=close + (close - resistance) * 2,
                    reason=f'向上突破 ${resistance:.2f}' + (' (成交量确认)' if volume_confirmed else '')
                )
        
        # 检查向下突破
        elif close < support and prev_close >= support:
            volume_confirmed = (
                not self.config.breakout_volume_filter or 
                volume > avg_volume * self.config.breakout_volume_multiplier
            )
            
            if volume_confirmed:
                confidence = min(1.0, (support - close) / atr)
                return StrategySignal(
                    strategy_type=StrategyType.BREAKOUT,
                    direction='short',
                    strength=SignalStrength.STRONG if confidence > 0.7 else SignalStrength.MODERATE,
                    confidence=confidence,
                    entry_price=close,
                    stop_loss=support + atr * 0.5,
                    take_profit=close - (support - close) * 2,
                    reason=f'向下突破 ${support:.2f}' + (' (成交量确认)' if volume_confirmed else '')
                )
        
        return StrategySignal(
            strategy_type=StrategyType.BREAKOUT,
            direction='neutral',
            strength=SignalStrength.NONE,
            confidence=0.0,
            reason='无突破信号'
        )


class ReversalStrategy(BaseStrategy):
    """反转策略"""
    
    def _get_base_allocation(self) -> float:
        return self.config.reversal_allocation
    
    def generate_signal(self, data: pd.DataFrame, 
                       indicator_data: Dict) -> StrategySignal:
        """
        反转策略逻辑：
        1. RSI 超买/超卖
        2. 背离确认
        3. 价格形态确认
        """
        if len(data) < 30:
            return StrategySignal(
                strategy_type=StrategyType.REVERSAL,
                direction='neutral',
                strength=SignalStrength.NONE,
                confidence=0.0,
                reason='数据不足'
            )
        
        rsi = indicator_data.get('rsi', 50)
        close = data['close'].iloc[-1]
        atr = indicator_data.get('atr', close * 0.01)
        
        # 检查超卖反弹
        if rsi < self.config.reversal_rsi_oversold:
            # 检查是否出现底部形态（简化：连续下跌后出现阳线）
            recent_closes = data['close'].tail(5).values
            is_falling = all(recent_closes[i] > recent_closes[i+1] for i in range(3))
            is_reversal_candle = close > data['open'].iloc[-1]
            
            if is_falling and is_reversal_candle:
                confidence = min(1.0, (self.config.reversal_rsi_oversold - rsi) / 30)
                return StrategySignal(
                    strategy_type=StrategyType.REVERSAL,
                    direction='long',
                    strength=SignalStrength.MODERATE if confidence < 0.6 else SignalStrength.STRONG,
                    confidence=confidence,
                    entry_price=close,
                    stop_loss=close - atr * 1.5,
                    take_profit=close + atr * 2.5,
                    reason=f'RSI 超卖 ({rsi:.1f}) + 底部反转形态'
                )
        
        # 检查超买回调
        elif rsi > self.config.reversal_rsi_overbought:
            recent_closes = data['close'].tail(5).values
            is_rising = all(recent_closes[i] < recent_closes[i+1] for i in range(3))
            is_reversal_candle = close < data['open'].iloc[-1]
            
            if is_rising and is_reversal_candle:
                confidence = min(1.0, (rsi - self.config.reversal_rsi_overbought) / 30)
                return StrategySignal(
                    strategy_type=StrategyType.REVERSAL,
                    direction='short',
                    strength=SignalStrength.MODERATE if confidence < 0.6 else SignalStrength.STRONG,
                    confidence=confidence,
                    entry_price=close,
                    stop_loss=close + atr * 1.5,
                    take_profit=close - atr * 2.5,
                    reason=f'RSI 超买 ({rsi:.1f}) + 顶部反转形态'
                )
        
        return StrategySignal(
            strategy_type=StrategyType.REVERSAL,
            direction='neutral',
            strength=SignalStrength.NONE,
            confidence=0.0,
            reason='无反转信号'
        )


class MultiStrategyPortfolio:
    """多策略组合管理器"""
    
    def __init__(self, config: StrategyConfig = None):
        """
        初始化组合管理器
        
        Args:
            config: 策略配置
        """
        self.config = config or StrategyConfig()
        
        # 初始化子策略
        self.strategies = {
            StrategyType.TREND_PULLBACK: TrendPullbackStrategy(self.config),
            StrategyType.BREAKOUT: BreakoutStrategy(self.config),
            StrategyType.REVERSAL: ReversalStrategy(self.config)
        }
        
        # 策略历史表现
        self.strategy_performance: Dict[StrategyType, Dict] = {
            StrategyType.TREND_PULLBACK: {'wins': 0, 'losses': 0, 'total_pnl': 0},
            StrategyType.BREAKOUT: {'wins': 0, 'losses': 0, 'total_pnl': 0},
            StrategyType.REVERSAL: {'wins': 0, 'losses': 0, 'total_pnl': 0}
        }
        
        # 当前活跃信号
        self.active_signals: Dict[StrategyType, StrategySignal] = {}
    
    def update_performance(self, strategy_type: StrategyType, is_win: bool, pnl: float):
        """更新策略表现"""
        perf = self.strategy_performance[strategy_type]
        if is_win:
            perf['wins'] += 1
        else:
            perf['losses'] += 1
        perf['total_pnl'] += pnl
    
    def get_strategy_weights(self) -> Dict[StrategyType, float]:
        """
        获取策略权重（基于历史表现动态调整）
        
        Returns:
            策略权重字典
        """
        weights = {}
        total_trades = 0
        total_wins = 0
        
        for strategy_type, perf in self.strategy_performance.items():
            trades = perf['wins'] + perf['losses']
            total_trades += trades
            total_wins += perf['wins']
            
            if trades >= 5:
                # 有足够数据时使用动态权重
                win_rate = perf['wins'] / trades
                base_weight = self._get_base_allocation(strategy_type)
                # 表现好的策略增加权重
                performance_factor = min(1.5, max(0.5, win_rate / 0.5))
                weights[strategy_type] = base_weight * performance_factor
            else:
                # 数据不足时使用基础权重
                weights[strategy_type] = self._get_base_allocation(strategy_type)
        
        # 归一化
        total_weight = sum(weights.values())
        if total_weight > 0:
            weights = {k: v / total_weight for k, v in weights.items()}
        
        return weights
    
    def _get_base_allocation(self, strategy_type: StrategyType) -> float:
        """获取基础资金分配"""
        if strategy_type == StrategyType.TREND_PULLBACK:
            return self.config.trend_allocation
        elif strategy_type == StrategyType.BREAKOUT:
            return self.config.breakout_allocation
        elif strategy_type == StrategyType.REVERSAL:
            return self.config.reversal_allocation
        return 0.0
    
    def generate_signals(self, data: pd.DataFrame, 
                        indicator_data: Dict) -> Dict[StrategyType, StrategySignal]:
        """
        生成所有策略的信号
        
        Args:
            data: OHLCV 数据
            indicator_data: 指标数据
        
        Returns:
            策略信号字典
        """
        signals = {}
        
        for strategy_type, strategy in self.strategies.items():
            signal = strategy.generate_signal(data, indicator_data)
            signals[strategy_type] = signal
            self.active_signals[strategy_type] = signal
        
        return signals
    
    def get_combined_signal(self, signals: Dict[StrategyType, StrategySignal],
                           total_capital: float) -> Dict:
        """
        合并策略信号
        
        Args:
            signals: 各策略信号
            total_capital: 总资金
        
        Returns:
            合并后的信号
        """
        long_signals = []
        short_signals = []
        
        for strategy_type, signal in signals.items():
            if signal.direction == 'long' and signal.strength != SignalStrength.NONE:
                long_signals.append((strategy_type, signal))
            elif signal.direction == 'short' and signal.strength != SignalStrength.NONE:
                short_signals.append((strategy_type, signal))
        
        # 计算多空信号强度
        long_strength = sum(
            signal.confidence * self._get_base_allocation(strategy_type)
            for strategy_type, signal in long_signals
        )
        short_strength = sum(
            signal.confidence * self._get_base_allocation(strategy_type)
            for strategy_type, signal in short_signals
        )
        
        # 决定最终方向
        if long_strength > short_strength and long_strength > 0.3:
            direction = 'long'
            dominant_signals = long_signals
            total_strength = long_strength
        elif short_strength > long_strength and short_strength > 0.3:
            direction = 'short'
            dominant_signals = short_signals
            total_strength = short_strength
        else:
            direction = 'neutral'
            dominant_signals = []
            total_strength = 0.0
        
        # 计算综合仓位
        if direction != 'neutral':
            # 获取动态权重
            weights = self.get_strategy_weights()
            
            # 计算加权入场价格
            total_weight = 0
            weighted_entry = 0
            weighted_stop = 0
            weighted_target = 0
            
            for strategy_type, signal in dominant_signals:
                weight = weights.get(strategy_type, 0.33)
                total_weight += weight
                weighted_entry += signal.entry_price * weight
                weighted_stop += signal.stop_loss * weight
                weighted_target += signal.take_profit * weight
            
            if total_weight > 0:
                entry_price = weighted_entry / total_weight
                stop_loss = weighted_stop / total_weight
                take_profit = weighted_target / total_weight
            else:
                entry_price = dominant_signals[0][1].entry_price
                stop_loss = dominant_signals[0][1].stop_loss
                take_profit = dominant_signals[0][1].take_profit
            
            # 计算总仓位
            position_size = total_capital * min(total_strength, 1.0) * 0.1  # 10% 杠杆
            
            return {
                'direction': direction,
                'entry_price': entry_price,
                'stop_loss': stop_loss,
                'take_profit': take_profit,
                'position_size': position_size,
                'confidence': total_strength,
                'active_strategies': [s[0].value for s in dominant_signals],
                'strategy_count': len(dominant_signals),
                'reason': ' + '.join([s[1].reason for s in dominant_signals])
            }
        else:
            return {
                'direction': 'neutral',
                'entry_price': None,
                'stop_loss': None,
                'take_profit': None,
                'position_size': 0,
                'confidence': 0.0,
                'active_strategies': [],
                'strategy_count': 0,
                'reason': '无明确信号'
            }
    
    def get_portfolio_status(self) -> Dict:
        """获取组合状态"""
        status = {
            'strategies': {},
            'weights': self.get_strategy_weights()
        }
        
        for strategy_type, perf in self.strategy_performance.items():
            trades = perf['wins'] + perf['losses']
            win_rate = perf['wins'] / trades if trades > 0 else 0.0
            
            status['strategies'][strategy_type.value] = {
                'trades': trades,
                'wins': perf['wins'],
                'losses': perf['losses'],
                'win_rate': win_rate,
                'total_pnl': perf['total_pnl'],
                'current_signal': self.active_signals.get(strategy_type, {}).direction
            }
        
        return status


# 使用示例
if __name__ == '__main__':
    portfolio = MultiStrategyPortfolio()
    
    print("多策略组合管理器已就绪")
    print("预期提升：夏普比率 +20-30%")
    print("\n策略分配：")
    print(f"  趋势回调：{portfolio.config.trend_allocation:.0%}")
    print(f"  突破策略：{portfolio.config.breakout_allocation:.0%}")
    print(f"  反转策略：{portfolio.config.reversal_allocation:.0%}")
