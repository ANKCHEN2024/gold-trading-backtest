"""
双均线交叉策略
"""

import pandas as pd
from typing import Dict


class MAStrategy:
    """双均线策略"""
    
    def __init__(self, ma_fast: int = 10, ma_slow: int = 50,
                 stop_loss_pct: float = 0.01, take_profit_pct: float = 0.02):
        """
        初始化策略
        
        Args:
            ma_fast: 快线周期
            ma_slow: 慢线周期
            stop_loss_pct: 止损百分比
            take_profit_pct: 止盈百分比
        """
        self.ma_fast = ma_fast
        self.ma_slow = ma_slow
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
    
    def generate_signal(self, bar: pd.Series, engine) -> Dict:
        """
        生成交易信号
        
        Returns:
            {'action': 'buy'/'sell'/'hold', 'size': float}
        """
        if engine.data is None:
            return {'action': 'hold'}
        
        current_idx = engine.data[engine.data['timestamp'] == bar['timestamp']].index[0]
        
        if current_idx < self.ma_slow:
            return {'action': 'hold'}
        
        hist = engine.data.iloc[:current_idx+1]
        
        ma_fast_curr = hist['close'].rolling(self.ma_fast).mean().iloc[-1]
        ma_slow_curr = hist['close'].rolling(self.ma_slow).mean().iloc[-1]
        ma_fast_prev = hist['close'].rolling(self.ma_fast).mean().iloc[-2]
        ma_slow_prev = hist['close'].rolling(self.ma_slow).mean().iloc[-2]
        
        # 金叉
        if ma_fast_prev <= ma_slow_prev and ma_fast_curr > ma_slow_curr:
            return {
                'action': 'buy',
                'stop_loss': bar['close'] * (1 - self.stop_loss_pct),
                'take_profit': bar['close'] * (1 + self.take_profit_pct),
            }
        
        # 死叉
        elif ma_fast_prev >= ma_slow_prev and ma_fast_curr < ma_slow_curr:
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


# 便捷函数
def ma_strategy(bar, engine, params=None):
    """均线策略便捷函数"""
    if params is None:
        params = {}
    
    strategy = MAStrategy(
        ma_fast=params.get('ma_fast', 10),
        ma_slow=params.get('ma_slow', 50),
        stop_loss_pct=params.get('stop_loss_pct', 0.01),
        take_profit_pct=params.get('take_profit_pct', 0.02),
    )
    strategy.execute(bar, engine)
