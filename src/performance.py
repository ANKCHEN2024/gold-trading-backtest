"""
性能分析模块
- 胜率统计
- 盈亏比统计
- 最大回撤
- 夏普比率
- 盈利因子
- 连续亏损分析
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional
from dataclasses import dataclass
import scipy.stats as stats


@dataclass
class PerformanceMetrics:
    """性能指标数据类"""
    # 基础指标
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    breakeven_trades: int = 0
    
    # 胜率相关
    win_rate: float = 0.0
    loss_rate: float = 0.0
    
    # 盈亏相关
    total_pnl: float = 0.0
    avg_pnl: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    profit_factor: float = 0.0
    payoff_ratio: float = 0.0
    
    # 风险指标
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    avg_drawdown: float = 0.0
    max_consecutive_losses: int = 0
    max_consecutive_wins: int = 0
    
    # 统计指标
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    calmar_ratio: float = 0.0
    sterling_ratio: float = 0.0
    
    # 资金曲线
    initial_capital: float = 0.0
    final_equity: float = 0.0
    total_return: float = 0.0
    total_return_pct: float = 0.0
    cagr: float = 0.0
    
    # 交易质量
    avg_bars_held: float = 0.0
    avg_trade_duration: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    
    # 月度统计
    monthly_returns: Dict[str, float] = None
    
    def __post_init__(self):
        if self.monthly_returns is None:
            self.monthly_returns = {}


class PerformanceAnalyzer:
    """性能分析器"""
    
    def __init__(self, initial_capital: float = 10000.0, risk_free_rate: float = 0.02):
        """
        初始化性能分析器
        
        Args:
            initial_capital: 初始资金
            risk_free_rate: 无风险利率（年化）
        """
        self.initial_capital = initial_capital
        self.risk_free_rate = risk_free_rate
    
    def analyze(self, trades: List, equity_curve: pd.DataFrame) -> PerformanceMetrics:
        """
        全面分析回测性能
        
        Args:
            trades: 交易记录列表
            equity_curve: 权益曲线 DataFrame
        
        Returns:
            PerformanceMetrics 对象
        """
        metrics = PerformanceMetrics()
        metrics.initial_capital = self.initial_capital
        
        if not trades:
            return metrics
        
        # 转换交易记录为 DataFrame
        trades_df = pd.DataFrame([
            {
                'pnl': t.pnl,
                'pnl_percent': t.pnl_percent,
                'bars_held': t.bars_held,
                'entry_time': t.entry_time,
                'exit_time': t.exit_time,
                'side': t.side,
                'exit_reason': t.exit_reason,
            }
            for t in trades
        ])
        
        # 基础统计
        metrics.total_trades = len(trades_df)
        metrics.winning_trades = len(trades_df[trades_df['pnl'] > 0])
        metrics.losing_trades = len(trades_df[trades_df['pnl'] < 0])
        metrics.breakeven_trades = len(trades_df[trades_df['pnl'] == 0])
        
        # 胜率
        metrics.win_rate = metrics.winning_trades / metrics.total_trades * 100
        metrics.loss_rate = metrics.losing_trades / metrics.total_trades * 100
        
        # 盈亏统计
        metrics.total_pnl = trades_df['pnl'].sum()
        metrics.avg_pnl = trades_df['pnl'].mean()
        metrics.avg_win = trades_df[trades_df['pnl'] > 0]['pnl'].mean() if metrics.winning_trades > 0 else 0
        metrics.avg_loss = abs(trades_df[trades_df['pnl'] < 0]['pnl'].mean()) if metrics.losing_trades > 0 else 0
        
        # 盈亏比
        gross_profit = trades_df[trades_df['pnl'] > 0]['pnl'].sum()
        gross_loss = abs(trades_df[trades_df['pnl'] < 0]['pnl'].sum())
        metrics.profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0
        metrics.payoff_ratio = metrics.avg_win / metrics.avg_loss if metrics.avg_loss > 0 else 0
        
        # 最大最小盈亏
        metrics.largest_win = trades_df['pnl'].max()
        metrics.largest_loss = trades_df['pnl'].min()
        
        # 连续盈亏分析
        metrics.max_consecutive_wins, metrics.max_consecutive_losses = self._analyze_consecutive(trades_df)
        
        # 平均持仓时间
        metrics.avg_bars_held = trades_df['bars_held'].mean()
        
        # 权益曲线分析
        if not equity_curve.empty:
            self._analyze_equity_curve(equity_curve, metrics)
        
        # 月度收益
        metrics.monthly_returns = self._calculate_monthly_returns(trades_df)
        
        return metrics
    
    def _analyze_consecutive(self, trades_df: pd.DataFrame) -> tuple:
        """分析连续盈利/亏损"""
        pnl_sign = np.sign(trades_df['pnl'])
        
        max_consecutive_wins = 0
        max_consecutive_losses = 0
        current_wins = 0
        current_losses = 0
        
        for sign in pnl_sign:
            if sign > 0:
                current_wins += 1
                current_losses = 0
                max_consecutive_wins = max(max_consecutive_wins, current_wins)
            elif sign < 0:
                current_losses += 1
                current_wins = 0
                max_consecutive_losses = max(max_consecutive_losses, current_losses)
            else:
                current_wins = 0
                current_losses = 0
        
        return max_consecutive_wins, max_consecutive_losses
    
    def _analyze_equity_curve(self, equity_curve: pd.DataFrame, metrics: PerformanceMetrics):
        """分析权益曲线"""
        equity = equity_curve['equity']
        
        # 最终权益
        metrics.final_equity = equity.iloc[-1]
        metrics.total_return = metrics.final_equity - self.initial_capital
        metrics.total_return_pct = (metrics.final_equity / self.initial_capital - 1) * 100
        
        # 最大回撤
        peak = equity.cummax()
        drawdown = equity - peak
        drawdown_pct = drawdown / peak * 100
        
        metrics.max_drawdown = drawdown.min()
        metrics.max_drawdown_pct = drawdown_pct.min()
        metrics.avg_drawdown = abs(drawdown[drawdown < 0].mean()) if (drawdown < 0).any() else 0
        
        # 计算 CAGR
        if len(equity_curve) > 1:
            start_date = equity_curve['timestamp'].iloc[0]
            end_date = equity_curve['timestamp'].iloc[-1]
            years = (end_date - start_date).total_seconds() / (365.25 * 24 * 3600)
            if years > 0:
                metrics.cagr = ((metrics.final_equity / self.initial_capital) ** (1 / years) - 1) * 100
        
        # 夏普比率
        returns = equity.pct_change().dropna()
        if len(returns) > 1:
            excess_returns = returns - self.risk_free_rate / 252  # 日化
            if returns.std() > 0:
                metrics.sharpe_ratio = np.sqrt(252) * excess_returns.mean() / returns.std()
            
            # 索提诺比率（只考虑下行波动）
            downside_returns = returns[returns < 0]
            if len(downside_returns) > 0 and downside_returns.std() > 0:
                metrics.sortino_ratio = np.sqrt(252) * excess_returns.mean() / downside_returns.std()
            
            # 卡尔玛比率
            if metrics.max_drawdown_pct != 0:
                metrics.calmar_ratio = metrics.cagr / abs(metrics.max_drawdown_pct)
    
    def _calculate_monthly_returns(self, trades_df: pd.DataFrame) -> Dict[str, float]:
        """计算月度收益"""
        if trades_df.empty:
            return {}
        
        trades_df = trades_df.copy()
        trades_df['month'] = trades_df['exit_time'].dt.to_period('M')
        monthly = trades_df.groupby('month')['pnl'].sum()
        
        return {str(k): v for k, v in monthly.items()}
    
    def print_report(self, metrics: PerformanceMetrics):
        """打印性能报告"""
        print("\n" + "="*70)
        print(" " * 25 + "性能分析报告")
        print("="*70)
        
        # 基础统计
        print("\n【基础统计】")
        print(f"  总交易次数：     {metrics.total_trades:>10}")
        print(f"  盈利次数：       {metrics.winning_trades:>10} ({metrics.win_rate:>5.1f}%)")
        print(f"  亏损次数：       {metrics.losing_trades:>10} ({metrics.loss_rate:>5.1f}%)")
        print(f"  保本次数：       {metrics.breakeven_trades:>10}")
        
        # 盈亏分析
        print("\n【盈亏分析】")
        print(f"  总盈亏：         ${metrics.total_pnl:>12,.2f}")
        print(f"  平均盈亏：       ${metrics.avg_pnl:>12,.2f}")
        print(f"  平均盈利：       ${metrics.avg_win:>12,.2f}")
        print(f"  平均亏损：       ${metrics.avg_loss:>12,.2f}")
        print(f"  最大单笔盈利：   ${metrics.largest_win:>12,.2f}")
        print(f"  最大单笔亏损：   ${metrics.largest_loss:>12,.2f}")
        print(f"  盈利因子：       {metrics.profit_factor:>12.2f}")
        print(f"  盈亏比：         {metrics.payoff_ratio:>12.2f}")
        
        # 风险指标
        print("\n【风险指标】")
        print(f"  最大回撤：       ${metrics.max_drawdown:>12,.2f} ({metrics.max_drawdown_pct:>6.2f}%)")
        print(f"  平均回撤：       ${metrics.avg_drawdown:>12,.2f}")
        print(f"  最大连续亏损：   {metrics.max_consecutive_losses:>12} 次")
        print(f"  最大连续盈利：   {metrics.max_consecutive_wins:>12} 次")
        
        # 统计指标
        print("\n【统计指标】")
        print(f"  夏普比率：       {metrics.sharpe_ratio:>12.2f}")
        print(f"  索提诺比率：     {metrics.sortino_ratio:>12.2f}")
        print(f"  卡尔玛比率：     {metrics.calmar_ratio:>12.2f}")
        
        # 资金曲线
        print("\n【资金曲线】")
        print(f"  初始资金：       ${metrics.initial_capital:>12,.2f}")
        print(f"  最终权益：       ${metrics.final_equity:>12,.2f}")
        print(f"  总收益：         ${metrics.total_return:>12,.2f} ({metrics.total_return_pct:>6.2f}%)")
        print(f"  年化收益：       {metrics.cagr:>12.2f}%")
        
        # 交易质量
        print("\n【交易质量】")
        print(f"  平均持仓 K 线数： {metrics.avg_bars_held:>12.1f}")
        
        # 月度收益
        if metrics.monthly_returns:
            print("\n【月度收益】")
            for month, ret in sorted(metrics.monthly_returns.items()):
                sign = '+' if ret >= 0 else ''
                print(f"  {month}: {sign}${ret:,.2f}")
        
        print("\n" + "="*70 + "\n")
    
    def generate_summary(self, metrics: PerformanceMetrics) -> Dict:
        """生成性能摘要字典"""
        return {
            'total_trades': metrics.total_trades,
            'win_rate': metrics.win_rate,
            'total_return_pct': metrics.total_return_pct,
            'profit_factor': metrics.profit_factor,
            'max_drawdown_pct': metrics.max_drawdown_pct,
            'sharpe_ratio': metrics.sharpe_ratio,
            'cagr': metrics.cagr,
            'avg_win': metrics.avg_win,
            'avg_loss': metrics.avg_loss,
            'largest_win': metrics.largest_win,
            'largest_loss': metrics.largest_loss,
            'max_consecutive_losses': metrics.max_consecutive_losses,
        }


if __name__ == '__main__':
    # 测试性能分析
    from backtest_engine import BacktestEngine, moving_average_strategy
    from data_manager import DataManager
    
    dm = DataManager()
    data = dm.load_from_csv('XAUUSD', '1h')
    
    if not data.empty:
        engine = BacktestEngine()
        engine.load_data(data, 'XAUUSD')
        results = engine.run(moving_average_strategy)
        
        analyzer = PerformanceAnalyzer(initial_capital=10000)
        metrics = analyzer.analyze(results['trades'], results['equity_curve'])
        analyzer.print_report(metrics)
