"""
布林带策略
"""

import pandas as pd
import numpy as np
from typing import Dict


class BollingerStrategy:
    """布林带均值回归策略"""
    
    def __init__(self, period: int = 20, std_dev: float = 2.0,
                 stop_loss_pct: float = 0.02, take_profit_pct: float = 0.01):
        """
        初始化策略
        
        Args:
            period: 布林带周期
            std_dev: 标准差倍数
            stop_loss_pct: 止损百分比
            take_profit_pct: 止盈百分比
        """
        self.period = period
        self.std_dev = std_dev
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
    
    def calculate_bollinger(self, prices: pd.Series) -> tuple:
        """计算布林带"""
        middle = prices.rolling(self.period).mean()
        std = prices.rolling(self.period).std()
        upper = middle + self.std_dev * std
        lower = middle - self.std_dev * std
        return upper, middle, lower
    
    def generate_signal(self, bar: pd.Series, engine) -> Dict:
        """生成交易信号"""
        if engine.data is None:
            return {'action': 'hold'}
        
        current_idx = engine.data[engine.data['timestamp'] == bar['timestamp']].index[0]
        
        if current_idx < self.period:
            return {'action': 'hold'}
        
        hist = engine.data.iloc[:current_idx+1]
        upper, middle, lower = self.calculate_bollinger(hist['close'])
        
        current_price = bar['close']
        upper_curr = upper.iloc[-1]
        lower_curr = lower.iloc[-1]
        middle_curr = middle.iloc[-1]
        
        # 触及下轨，买入
        if current_price <= lower_curr:
            return {
                'action': 'buy',
                'stop_loss': current_price * (1 - self.stop_loss_pct),
                'take_profit': middle_curr,  # 目标：中轨
            }
        
        # 触及上轨，卖出
        elif current_price >= upper_curr:
            return {'action': 'sell'}
        
        # 穿越中轨，平仓
        elif engine.symbol in engine.positions:
            position = engine.positions[engine.symbol]
            if position.side.value == 'long' and current_price >= middle_curr:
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


def bollinger_strategy(bar, engine, params=None):
    """布林带策略便捷函数"""
    if params is None:
        params = {}
    
    strategy = BollingerStrategy(
        period=params.get('period', 20),
        std_dev=params.get('std_dev', 2.0),
        stop_loss_pct=params.get('stop_loss_pct', 0.02),
        take_profit_pct=params.get('take_profit_pct', 0.01),
    )
    strategy.execute(bar, engine)
