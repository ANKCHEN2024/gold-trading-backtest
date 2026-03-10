"""
优化版 EMA+ATR 交易策略
- 多周期 EMA 趋势判断（H1 EMA 20/50/200）
- ATR 动态止损
- 分批止盈 + 移动止盈
- 价格行为确认（Pin Bar/吞没形态）
- 趋势回调入场
"""

import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import sys
sys.path.insert(0, '/Users/chenggl/workspace/trading-backtest/src')

from backtest_engine import (
    BacktestEngine, BacktestConfig, OrderSide, PositionSide,
    Order, Position, Trade
)


@dataclass
class PartialExit:
    """分批止盈配置"""
    exit_ratio: float  # 平仓比例（0.5 = 50%）
    profit_multiple: float  # 盈利倍数（1.5 = 1.5R）
    executed: bool = False


@dataclass
class TrailingStopConfig:
    """移动止损配置"""
    activation_multiple: float  # 启动移动止损的盈利倍数（1.0 = 1R）
    trail_step_atr: float  # 追踪步长（ATR 倍数）
    trail_step_price: float  # 价格移动步长（ATR 倍数）


@dataclass
class StrategyConfig:
    """策略配置"""
    # EMA 配置
    ema_fast: int = 20
    ema_medium: int = 50
    ema_slow: int = 200
    
    # ATR 配置
    atr_period: int = 14
    
    # 止损配置
    initial_stop_atr_multiple: float = 1.5  # 初始止损：1.5×ATR
    
    # 止盈配置
    take_profit_multiple: float = 3.0  # 止盈：3×ATR
    
    # 分批止盈
    use_partial_exits: bool = True
    partial_exits: List[PartialExit] = field(default_factory=lambda: [
        PartialExit(exit_ratio=0.5, profit_multiple=1.5),
        PartialExit(exit_ratio=0.5, profit_multiple=3.0),
    ])
    
    # 移动止损
    use_trailing_stop: bool = True
    trailing_stop: TrailingStopConfig = field(default_factory=lambda: TrailingStopConfig(
        activation_multiple=1.0,  # 1R 后启动
        trail_step_atr=0.5,  # 每移动 1ATR，止损上移 0.5ATR
        trail_step_price=1.0,
    ))
    
    # 入场过滤
    min_trend_strength: float = 0.0  # 最小趋势强度
    require_pullback: bool = True  # 要求回调入场
    pullback_depth_atr: float = 0.5  # 回调深度（ATR 倍数）
    
    # 价格行为确认
    require_price_action: bool = True  # 要求 K 线形态确认
    
    # 风险管理
    risk_per_trade: float = 0.02  # 每笔风险 2%


class OptimizedEMAATRStrategy:
    """优化版 EMA+ATR 策略"""
    
    def __init__(self, config: Optional[StrategyConfig] = None):
        """
        初始化策略
        
        Args:
            config: 策略配置
        """
        self.config = config or StrategyConfig()
        self.positions: Dict[str, Dict] = {}  # 自定义持仓跟踪
        self.trade_stats: List[Dict] = []
        
    def calculate_ema(self, prices: pd.Series, period: int) -> pd.Series:
        """计算 EMA"""
        return prices.ewm(span=period, adjust=False).mean()
    
    def calculate_atr(self, data: pd.DataFrame, period: int) -> pd.Series:
        """
        计算 ATR
        
        Args:
            data: OHLCV 数据
            period: ATR 周期
        
        Returns:
            ATR 序列
        """
        high = data['high']
        low = data['low']
        close = data['close']
        
        # 计算 TR
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        
        # 计算 ATR
        atr = tr.ewm(span=period, adjust=False).mean()
        
        return atr
    
    def detect_pin_bar(self, bar: pd.Series, prev_bar: pd.Series) -> Optional[str]:
        """
        检测 Pin Bar 形态
        
        Returns:
            'bullish' / 'bearish' / None
        """
        body = abs(bar['close'] - bar['open'])
        high_wick = bar['high'] - max(bar['open'], bar['close'])
        low_wick = min(bar['open'], bar['close']) - bar['low']
        total_range = bar['high'] - bar['low']
        
        if total_range == 0:
            return None
        
        # Pin Bar 条件：影线 > 2×实体，且影线 > 50% 总范围
        if high_wick > 2 * body and high_wick > 0.5 * total_range:
            return 'bearish'  # 上影线长，看跌
        elif low_wick > 2 * body and low_wick > 0.5 * total_range:
            return 'bullish'  # 下影线长，看涨
        
        return None
    
    def detect_engulfing(self, bar: pd.Series, prev_bar: pd.Series) -> Optional[str]:
        """
        检测吞没形态
        
        Returns:
            'bullish' / 'bearish' / None
        """
        prev_body = prev_bar['close'] - prev_bar['open']
        curr_body = bar['close'] - bar['open']
        
        # 看涨吞没：前阴后阳，且当前实体完全吞没前一根
        if prev_body < 0 and curr_body > 0:
            if bar['open'] < prev_bar['close'] and bar['close'] > prev_bar['open']:
                return 'bullish'
        
        # 看跌吞没：前阳后阴，且当前实体完全吞没前一根
        if prev_body > 0 and curr_body < 0:
            if bar['open'] > prev_bar['close'] and bar['close'] < prev_bar['open']:
                return 'bearish'
        
        return None
    
    def detect_price_action(self, bar: pd.Series, prev_bar: pd.Series) -> Optional[str]:
        """
        检测价格行为信号
        
        Returns:
            'bullish' / 'bearish' / None
        """
        # 优先检测吞没形态（更强信号）
        engulfing = self.detect_engulfing(bar, prev_bar)
        if engulfing:
            return engulfing
        
        # 其次检测 Pin Bar
        pin_bar = self.detect_pin_bar(bar, prev_bar)
        if pin_bar:
            return pin_bar
        
        return None
    
    def get_trend_direction(self, data: pd.DataFrame, current_idx: int) -> Tuple[str, float]:
        """
        判断趋势方向
        
        Args:
            data: OHLCV 数据
            current_idx: 当前 K 线索引
        
        Returns:
            (趋势方向，趋势强度)
        """
        if current_idx < self.config.ema_slow:
            return 'neutral', 0.0
        
        hist = data.iloc[:current_idx+1]
        close = hist['close'].iloc[-1]
        
        # 计算 EMA
        ema_fast = self.calculate_ema(hist['close'], self.config.ema_fast).iloc[-1]
        ema_medium = self.calculate_ema(hist['close'], self.config.ema_medium).iloc[-1]
        ema_slow = self.calculate_ema(hist['close'], self.config.ema_slow).iloc[-1]
        
        # 判断趋势
        if close > ema_fast > ema_medium > ema_slow:
            # 强多头
            strength = (close - ema_slow) / ema_slow
            return 'bullish', strength
        elif close < ema_fast < ema_medium < ema_slow:
            # 强空头
            strength = (ema_slow - close) / ema_slow
            return 'bearish', strength
        elif close > ema_medium > ema_slow:
            # 温和多头
            strength = (close - ema_slow) / ema_slow * 0.5
            return 'bullish', strength
        elif close < ema_medium < ema_slow:
            # 温和空头
            strength = (ema_slow - close) / ema_slow * 0.5
            return 'bearish', strength
        else:
            return 'neutral', 0.0
    
    def check_pullback(self, data: pd.DataFrame, current_idx: int, 
                      trend: str, atr: float) -> bool:
        """
        检查是否回调到合理位置
        
        Args:
            data: OHLCV 数据
            current_idx: 当前 K 线索引
            trend: 趋势方向
            atr: 当前 ATR 值
        
        Returns:
            是否回调到位
        """
        if not self.config.require_pullback:
            return True
        
        hist = data.iloc[:current_idx+1]
        close = hist['close'].iloc[-1]
        
        # 计算 EMA
        ema_fast = self.calculate_ema(hist['close'], self.config.ema_fast).iloc[-1]
        ema_medium = self.calculate_ema(hist['close'], self.config.ema_medium).iloc[-1]
        
        if trend == 'bullish':
            # 多头趋势：回调到 EMA 附近
            distance_to_ema_fast = (close - ema_fast) / close
            distance_to_ema_medium = (close - ema_medium) / close
            
            # 回调到 EMA 附近（±0.5%）或低于 EMA
            if distance_to_ema_fast <= 0.005 or distance_to_ema_medium <= 0.005:
                return True
            elif close < ema_fast:
                return True
        else:
            # 空头趋势：反弹到 EMA 附近
            distance_to_ema_fast = (ema_fast - close) / close
            distance_to_ema_medium = (ema_medium - close) / close
            
            if distance_to_ema_fast <= 0.005 or distance_to_ema_medium <= 0.005:
                return True
            elif close > ema_fast:
                return True
        
        return False
    
    def calculate_position_size(self, engine: BacktestEngine, 
                               entry_price: float, stop_loss: float) -> float:
        """
        计算仓位大小（基于风险）
        
        Args:
            engine: 回测引擎
            entry_price: 入场价格
            stop_loss: 止损价格
        
        Returns:
            仓位大小（手数）
        """
        risk_per_trade = engine.capital * self.config.risk_per_trade
        risk_distance = abs(entry_price - stop_loss)
        
        if risk_distance == 0:
            return 0.01
        
        # 计算手数（简化：假设每点价值$10）
        size = risk_per_trade / (risk_distance * 10)
        
        # 应用限制
        size = min(size, engine.config.max_position_size)
        size = max(size, 0.01)
        
        return round(size, 2)
    
    def open_position_with_tracking(self, engine: BacktestEngine, 
                                   bar: pd.Series, side: OrderSide,
                                   entry_price: float, stop_loss: float,
                                   take_profit: float, size: float):
        """
        开仓并跟踪自定义信息
        
        Args:
            engine: 回测引擎
            bar: 当前 K 线
            side: 方向
            entry_price: 入场价格
            stop_loss: 止损价格
            take_profit: 止盈价格
            size: 仓位大小
        """
        # 调用引擎开仓
        engine.open_position(
            timestamp=bar['timestamp'],
            price=entry_price,
            side=side,
            size=size,
            stop_loss=stop_loss,
            take_profit=take_profit,
        )
        
        # 跟踪自定义信息
        self.positions[engine.symbol] = {
            'entry_price': entry_price,
            'initial_stop': stop_loss,
            'initial_atr': engine.data['atr'].iloc[engine.current_bar],
            'highest_price': entry_price if side == OrderSide.BUY else entry_price,
            'lowest_price': entry_price if side == OrderSide.SELL else entry_price,
            'partial_exits': [PartialExit(**{k: v for k, v in pe.__dict__.items() if k != 'executed'}) 
                             for pe in self.config.partial_exits] if self.config.use_partial_exits else [],
            'partial_sizes': [],  # 记录分批平仓的尺寸
            'trailing_active': False,
            'side': side,
        }
    
    def update_trailing_stop(self, engine: BacktestEngine, bar: pd.Series, atr: float):
        """
        更新移动止损
        
        Args:
            engine: 回测引擎
            bar: 当前 K 线
            atr: 当前 ATR
        """
        if engine.symbol not in self.positions or engine.symbol not in engine.positions:
            return
        
        pos_info = self.positions[engine.symbol]
        engine_pos = engine.positions[engine.symbol]
        
        entry_price = pos_info['entry_price']
        side = pos_info['side']
        initial_atr = pos_info['initial_atr']
        
        # 计算当前盈利倍数（R）
        if side == OrderSide.BUY:
            current_profit = (bar['close'] - entry_price) / (entry_price * 0.001)  # 简化：假设 1R = 0.1%
            pos_info['highest_price'] = max(pos_info['highest_price'], bar['high'])
        else:
            current_profit = (entry_price - bar['close']) / (entry_price * 0.001)
            pos_info['lowest_price'] = min(pos_info['lowest_price'], bar['low'])
        
        # 检查是否激活移动止损
        if not pos_info['trailing_active'] and current_profit >= self.config.trailing_stop.activation_multiple:
            pos_info['trailing_active'] = True
        
        # 更新移动止损
        if pos_info['trailing_active']:
            if side == OrderSide.BUY:
                # 多头：止损上移
                new_stop = pos_info['highest_price'] - self.config.trailing_stop.trail_step_atr * atr
                if new_stop > engine_pos.stop_loss:
                    engine_pos.stop_loss = new_stop
            else:
                # 空头：止损下移
                new_stop = pos_info['lowest_price'] + self.config.trailing_stop.trail_step_atr * atr
                if engine_pos.stop_loss is None or new_stop < engine_pos.stop_loss:
                    engine_pos.stop_loss = new_stop
    
    def check_partial_exits(self, engine: BacktestEngine, bar: pd.Series, atr: float):
        """
        检查分批止盈
        
        Args:
            engine: 回测引擎
            bar: 当前 K 线
            atr: 当前 ATR
        """
        if engine.symbol not in self.positions or engine.symbol not in engine.positions:
            return
        
        pos_info = self.positions[engine.symbol]
        engine_pos = engine.positions[engine.symbol]
        
        entry_price = pos_info['entry_price']
        side = pos_info['side']
        initial_risk = abs(entry_price - pos_info['initial_stop'])
        
        # 计算当前盈利（R 倍数）
        if side == OrderSide.BUY:
            current_profit = (bar['close'] - entry_price) / initial_risk
        else:
            current_profit = (entry_price - bar['close']) / initial_risk
        
        # 检查每个分批止盈点
        for partial_exit in pos_info['partial_exits']:
            if partial_exit.executed:
                continue
            
            if current_profit >= partial_exit.profit_multiple:
                # 执行分批止盈
                partial_exit.executed = True
                
                # 计算平仓尺寸
                remaining_size = engine_pos.size - sum(pos_info['partial_sizes'])
                partial_size = remaining_size * partial_exit.exit_ratio
                pos_info['partial_sizes'].append(partial_size)
                
                # 注意：当前引擎不支持部分平仓，这里仅记录
                print(f"  触发分批止盈 @ {partial_exit.profit_multiple}R, 平仓 {partial_exit.exit_ratio*100}%")
                
                # 达到最后一个止盈点，全部平仓
                if partial_exit == pos_info['partial_exits'][-1]:
                    print(f"  达到最终止盈点，准备平仓")
    
    def run_backtest(self, data: pd.DataFrame, symbol: str, 
                    config: Optional[BacktestConfig] = None) -> Dict:
        """
        运行回测
        
        Args:
            data: OHLCV 数据
            symbol: 交易对
            config: 回测配置
        
        Returns:
            回测结果
        """
        # 预处理数据：计算指标
        data = data.copy()
        data['timestamp'] = pd.to_datetime(data['timestamp'])
        data = data.sort_values('timestamp').reset_index(drop=True)
        
        # 计算 EMA
        data['ema_fast'] = self.calculate_ema(data['close'], self.config.ema_fast)
        data['ema_medium'] = self.calculate_ema(data['close'], self.config.ema_medium)
        data['ema_slow'] = self.calculate_ema(data['close'], self.config.ema_slow)
        
        # 计算 ATR
        data['atr'] = self.calculate_atr(data, self.config.atr_period)
        
        # 初始化引擎
        engine = BacktestEngine(config)
        engine.load_data(data, symbol)
        
        # 策略函数
        def strategy(bar: pd.Series, engine: BacktestEngine):
            current_idx = engine.current_bar
            
            # 等待足够数据
            if current_idx < self.config.ema_slow + 10:
                return
            
            # 获取指标
            atr = data['atr'].iloc[current_idx]
            
            # 如果已有持仓，更新移动止损和检查分批止盈
            if engine.symbol in engine.positions:
                self.update_trailing_stop(engine, bar, atr)
                self.check_partial_exits(engine, bar, atr)
                return
            
            # 获取趋势方向
            trend, trend_strength = self.get_trend_direction(data, current_idx)
            
            if trend == 'neutral':
                return
            
            # 检查趋势强度
            if trend_strength < self.config.min_trend_strength:
                return
            
            # 检查回调
            if not self.check_pullback(data, current_idx, trend, atr):
                return
            
            # 价格行为确认
            if self.config.require_price_action and current_idx > 0:
                prev_bar = data.iloc[current_idx - 1]
                pa_signal = self.detect_price_action(bar, prev_bar)
                
                # 信号必须与趋势一致
                if pa_signal != trend:
                    return
            
            # 计算入场参数
            if trend == 'bullish':
                side = OrderSide.BUY
                entry_price = bar['close']
                stop_loss = entry_price - self.config.initial_stop_atr_multiple * atr
                take_profit = entry_price + self.config.take_profit_multiple * atr
            else:
                side = OrderSide.SELL
                entry_price = bar['close']
                stop_loss = entry_price + self.config.initial_stop_atr_multiple * atr
                take_profit = entry_price - self.config.take_profit_multiple * atr
            
            # 计算仓位
            size = self.calculate_position_size(engine, entry_price, stop_loss)
            
            # 开仓
            self.open_position_with_tracking(
                engine=engine,
                bar=bar,
                side=side,
                entry_price=entry_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                size=size,
            )
            
            print(f"{bar['timestamp']} - {trend.upper()} 入场 @ {entry_price:.2f}, "
                  f"SL: {stop_loss:.2f}, TP: {take_profit:.2f}, Size: {size}")
        
        # 运行回测
        results = engine.run(strategy)
        
        return results


def run_optimized_strategy(data_file: str = None):
    """运行优化策略示例"""
    import sys
    sys.path.insert(0, '/Users/chenggl/workspace/trading-backtest/src')
    from data_manager import DataManager
    
    # 加载数据
    dm = DataManager()
    if data_file:
        data = dm.load_from_csv('XAUUSD', '1h', data_file)
    else:
        data = dm.load_from_csv('XAUUSD', '1h')
    
    if data.empty:
        print("未找到数据")
        return
    
    # 创建策略
    config = StrategyConfig(
        ema_fast=20,
        ema_medium=50,
        ema_slow=200,
        atr_period=14,
        initial_stop_atr_multiple=1.5,
        take_profit_multiple=3.0,
        use_partial_exits=True,
        use_trailing_stop=True,
        require_pullback=True,
        require_price_action=True,
        risk_per_trade=0.02,
    )
    
    strategy = OptimizedEMAATRStrategy(config)
    
    # 运行回测
    results = strategy.run_backtest(data, 'XAUUSD')
    
    # 打印结果
    print("\n" + "="*60)
    print("优化策略回测结果")
    print("="*60)
    print(f"初始资金：     ${results['initial_capital']:>12,.2f}")
    print(f"最终权益：     ${results['final_equity']:>12,.2f}")
    print(f"总收益率：     {results['total_return_pct']:>12.2f}%")
    print("-"*60)
    print(f"总交易次数：   {results['total_trades']:>12}")
    print(f"盈利次数：     {results['winning_trades']:>12}")
    print(f"亏损次数：     {results['losing_trades']:>12}")
    print(f"胜率：         {results['win_rate']:>11.2f}%")
    print("-"*60)
    print(f"平均盈利：     ${results['avg_win']:>12,.2f}")
    print(f"平均亏损：     ${results['avg_loss']:>12,.2f}")
    print(f"盈亏比：       {results['profit_factor']:>11.2f}:1")
    print("-"*60)
    print(f"最大回撤：     {results['max_drawdown_pct']:>11.2f}%")
    print("="*60)
    
    return results


if __name__ == '__main__':
    run_optimized_strategy()
