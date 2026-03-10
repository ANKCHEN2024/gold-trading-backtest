"""
回测对比脚本 - 优化前 vs 优化后

对比基础策略和高级优化策略的性能差异
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
import sys
sys.path.append('/Users/chenggl/workspace/trading-backtest')

from src.backtest_engine import BacktestEngine
from src.performance import PerformanceAnalyzer
from strategies.optimized_ema_atr_strategy import OptimizedEMAATRStrategy
from strategies.advanced_optimized_strategy import AdvancedOptimizedStrategy, AdvancedStrategyConfig


def generate_sample_data(n_bars: int = 1000, start_date: str = '2024-01-01') -> pd.DataFrame:
    """
    生成模拟 OHLCV 数据
    
    Args:
        n_bars: K 线数量
        start_date: 开始日期
    
    Returns:
        OHLCV DataFrame
    """
    np.random.seed(42)
    
    dates = pd.date_range(start=start_date, periods=n_bars, freq='15min')
    
    # 生成价格（带趋势和震荡）
    trend = np.cumsum(np.random.randn(n_bars) * 0.001)
    seasonal = 0.005 * np.sin(np.linspace(0, 8 * np.pi, n_bars))
    noise = np.random.randn(n_bars) * 0.002
    
    price = 100 + trend + seasonal + noise
    price = np.maximum(price, 50)  # 确保价格为正
    
    # 生成 OHLCV
    data = pd.DataFrame(index=dates)
    data['close'] = price
    
    # 开盘价
    data['open'] = price + np.random.randn(n_bars) * 0.001
    
    # 最高价和最低价
    data['high'] = np.maximum(data['open'], data['close']) + np.abs(np.random.randn(n_bars)) * 0.002
    data['low'] = np.minimum(data['open'], data['close']) - np.abs(np.random.randn(n_bars)) * 0.002
    
    # 成交量
    data['volume'] = np.random.randint(1000, 10000, n_bars)
    
    return data


def run_comparison_backtest():
    """运行对比回测"""
    print("=" * 80)
    print("策略优化对比回测")
    print("=" * 80)
    
    # 生成测试数据
    print("\n生成测试数据...")
    data = generate_sample_data(n_bars=2000, start_date='2024-01-01')
    print(f"数据范围：{data.index[0]} 至 {data.index[-1]}")
    print(f"K 线数量：{len(data)}")
    
    # === 基础策略回测 ===
    print("\n" + "=" * 80)
    print("1. 基础策略回测 (优化前)")
    print("=" * 80)
    
    base_strategy = OptimizedEMAATRStrategy()
    base_engine = BacktestEngine(
        strategy=base_strategy,
        initial_capital=100000,
        risk_per_trade=0.01
    )
    
    base_results = base_engine.run_backtest(data)
    
    # === 高级优化策略回测 ===
    print("\n" + "=" * 80)
    print("2. 高级优化策略回测 (优化后)")
    print("=" * 80)
    
    advanced_config = AdvancedStrategyConfig(
        initial_capital=100000,
        risk_per_trade=0.01,
        use_multi_timeframe=True,
        use_dynamic_position=True,
        use_smart_exit=True,
        use_multi_strategy=True,
        use_ml_filter=True,
        use_market_state=True
    )
    
    advanced_strategy = AdvancedOptimizedStrategy(advanced_config)
    
    # 简化回测（因为多周期数据需要额外生成）
    advanced_results = advanced_strategy.run_backtest(data)
    
    # === 对比分析 ===
    print("\n" + "=" * 80)
    print("3. 性能对比分析")
    print("=" * 80)
    
    comparison = {
        '指标': ['胜率', '盈亏比', '夏普比率', '最大回撤', '总收益率', '交易次数'],
        '优化前': [
            f"{base_results.get('win_rate', 0):.1%}",
            f"{base_results.get('profit_loss_ratio', 0):.2f}",
            f"{base_results.get('sharpe_ratio', 0):.2f}",
            f"{base_results.get('max_drawdown', 0):.2%}",
            f"{base_results.get('total_return', 0):.2%}",
            f"{base_results.get('total_trades', 0)}"
        ],
        '优化后': [
            f"{advanced_results.get('win_rate', 0):.1%}",
            f"{advanced_results.get('profit_loss_ratio', 0):.2f}",
            f"{advanced_results.get('sharpe_ratio', 0):.2f}",
            f"{advanced_results.get('max_drawdown', 0):.2%}",
            f"{advanced_results.get('total_return', 0):.2%}",
            f"{advanced_results.get('total_trades', 0)}"
        ],
        '提升': []
    }
    
    # 计算提升
    metrics_map = {
        'win_rate': '胜率',
        'profit_loss_ratio': '盈亏比',
        'sharpe_ratio': '夏普比率',
        'max_drawdown': '最大回撤',
        'total_return': '总收益率'
    }
    
    for metric, name in metrics_map.items():
        before = base_results.get(metric, 0)
        after = advanced_results.get(metric, 0)
        
        if metric == 'max_drawdown':
            # 回撤越小越好
            improvement = (before - after) / abs(before) if before != 0 else 0
            sign = '+' if improvement > 0 else ''
        else:
            # 其他越大越好
            improvement = (after - before) / abs(before) if before != 0 else 0
            sign = '+' if improvement > 0 else ''
        
        comparison['提升'].append(f"{sign}{improvement:.1%}")
    
    # 打印对比表格
    print("\n性能对比表:")
    print("-" * 80)
    print(f"{'指标':<15} {'优化前':<15} {'优化后':<15} {'提升':<15}")
    print("-" * 80)
    
    for i in range(len(comparison['指标'])):
        print(f"{comparison['指标'][i]:<15} {comparison['优化前'][i]:<15} {comparison['优化后'][i]:<15} {comparison['提升'][i]:<15}")
    
    print("-" * 80)
    
    # === 目标达成检查 ===
    print("\n" + "=" * 80)
    print("4. 目标达成检查")
    print("=" * 80)
    
    targets = {
        '胜率': {'target': 0.70, 'actual': advanced_results.get('win_rate', 0)},
        '盈亏比': {'target': 3.0, 'actual': advanced_results.get('profit_loss_ratio', 0)},
        '夏普比率': {'target': 2.0, 'actual': advanced_results.get('sharpe_ratio', 0)},
        '最大回撤': {'target': -0.05, 'actual': advanced_results.get('max_drawdown', 0)}
    }
    
    print("\n目标性能:")
    for name, data in targets.items():
        achieved = False
        if name == '最大回撤':
            achieved = data['actual'] >= data['target']  # 回撤越大（负）越差
        else:
            achieved = data['actual'] >= data['target']
        
        status = "✅ 达成" if achieved else "❌ 未达成"
        print(f"  {name}: {data['target']:.2% if name != '盈亏比' and name != '夏普比率' else '.2f'} | 实际：{data['actual']:.2% if name != '盈亏比' and name != '夏普比率' else '.2f'} | {status}")
    
    return base_results, advanced_results


def plot_equity_curves(base_results: Dict, advanced_results: Dict):
    """绘制权益曲线对比图"""
    if 'equity_curve' not in base_results or 'equity_curve' not in advanced_results:
        print("权益曲线数据不可用")
        return
    
    plt.figure(figsize=(14, 7))
    
    # 基础策略
    base_equity = pd.Series(base_results['equity_curve'])
    plt.plot(base_equity.index, base_equity.values, label='基础策略', alpha=0.7, linewidth=2)
    
    # 高级策略
    adv_equity = pd.Series(advanced_results['equity_curve'])
    plt.plot(adv_equity.index, adv_equity.values, label='高级优化策略', alpha=0.7, linewidth=2)
    
    plt.xlabel('交易次数')
    plt.ylabel('资金 ($)')
    plt.title('策略权益曲线对比')
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    # 保存图表
    plt.savefig('/Users/chenggl/workspace/trading-backtest/reports/equity_comparison.png', dpi=150)
    print("\n权益曲线对比图已保存至：reports/equity_comparison.png")


if __name__ == '__main__':
    base_results, advanced_results = run_comparison_backtest()
    
    # 绘制图表
    try:
        plot_equity_curves(base_results, advanced_results)
    except Exception as e:
        print(f"绘图失败：{e}")
    
    print("\n" + "=" * 80)
    print("回测对比完成!")
    print("=" * 80)
