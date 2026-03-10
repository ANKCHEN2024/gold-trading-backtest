"""
RSI 相对强弱指标策略
"""

import pandas as pd
import numpy as np
from typing import Dict


class RSIStrategy:
    """RSI 超买超卖策略"""
    
    def __init__(self, period: int = 14, oversold: float = 30, overbought: float = 70,
                 stop_loss_pct: float = 0.02, take_profit_pct: float = 0.03):
        """
        初始化策略
        
        Args:
            period: RSI 周期
            oversold: 超卖水平
            overbought: 超买水平
            stop_loss_pct: 止损百分比
            take_profit_pct: 止盈百分比
        """
        self.period = period
        self.oversold = oversold
        self.overbought = overbought
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
    
    def calculate_rsi(self, prices: pd.Series) -> pd.Series:
        """计算 RSI"""
        delta = prices.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=self.period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=self.period).mean()
        
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    def generate_signal(self, bar: pd.Series, engine) -> Dict:
        """生成交易信号"""
        if engine.data is None:
            return {'action': 'hold'}
        
        current_idx = engine.data[engine.data['timestamp'] == bar['timestamp']].index[0]
        
        if current_idx < self.period + 1:
            return {'action': 'hold'}
        
        hist = engine.data.iloc[:current_idx+1]
        rsi = self.calculate_rsi(hist['close'])
        
        current_rsi = rsi.iloc[-1]
        prev_rsi = rsi.iloc[-2]
        
        # RSI 从超卖区反弹，买入
        if prev_rsi < self.oversold and current_rsi >= self.oversold:
            return {
                'action': 'buy',
                'stop_loss': bar['close'] * (1 - self.stop_loss_pct),
                'take_profit': bar['close'] * (1 + self.take_profit_pct),
            }
        
        # RSI 进入超买区，卖出
        elif current_rsi > self.overbought:
            return {'action': 'sell'}
        
        return {'action': 'hold'}
    
    def execute(self, bar: pd.Series, engine):
        """执行策略"""
        from backtest_engine import OrderSide
        
        signal = self.generate_signal(bar, engine)
        action = signal.get('action', 'hold')
        
        if action == 'buy' and engine.symbol not in engine.positions:
            engine.open_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
                side=OrderSide.BUY,
                stop_loss=signal.get('stop_loss'),
                take_profit=signal.get('take_profit'),
            )
        elif action == 'sell' and engine.symbol in engine.positions:
            engine.close_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
                exit_reason='SIGNAL',
            )


def rsi_strategy(bar, engine, params=None):
    """RSI 策略便捷函数"""
    if params is None:
        params = {}
    
    strategy = RSIStrategy(
        period=params.get('period', 14),
        oversold=params.get('oversold', 30),
        overbought=params.get('overbought', 70),
        stop_loss_pct=params.get('stop_loss_pct', 0.02),
        take_profit_pct=params.get('take_profit_pct', 0.03),
    )
    strategy.execute(bar, engine)
