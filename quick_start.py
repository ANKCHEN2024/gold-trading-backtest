#!/usr/bin/env python3
"""
快速启动脚本 - 高级策略优化回测

使用方法:
    python quick_start.py

输出:
    - 控制台：实时回测进度和结果
    - reports/：绩效报告和图表
"""

import sys
import os
from pathlib import Path

# 添加项目路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

import pandas as pd
import numpy as np
from datetime import datetime

from strategies.advanced_optimized_strategy import AdvancedOptimizedStrategy, AdvancedStrategyConfig


def generate_test_data(n_bars: int = 2000, seed: int = 42) -> pd.DataFrame:
    """生成测试数据"""
    np.random.seed(seed)
    
    dates = pd.date_range(start='2024-01-01', periods=n_bars, freq='15min')
    
    # 生成带趋势的价格
    trend = np.cumsum(np.random.randn(n_bars) * 0.001)
    seasonal = 0.005 * np.sin(np.linspace(0, 10 * np.pi, n_bars))
    noise = np.random.randn(n_bars) * 0.002
    
    price = 100 + trend + seasonal + noise
    price = np.maximum(price, 50)
    
    data = pd.DataFrame(index=dates)
    data['close'] = price
    data['open'] = price + np.random.randn(n_bars) * 0.001
    data['high'] = np.maximum(data['open'], data['close']) + np.abs(np.random.randn(n_bars)) * 0.002
    data['low'] = np.minimum(data['open'], data['close']) - np.abs(np.random.randn(n_bars)) * 0.002
    data['volume'] = np.random.randint(1000, 10000, n_bars)
    
    return data


def run_quick_backtest():
    """运行快速回测"""
    print("=" * 80)
    print("高级策略优化 - 快速回测")
    print("=" * 80)
    print()
    
    # 生成数据
    print("📊 生成测试数据...")
    data = generate_test_data(n_bars=2000)
    print(f"   数据范围：{data.index[0]} 至 {data.index[-1]}")
    print(f"   K 线数量：{len(data)}")
    print()
    
    # 创建策略
    print("⚙️  初始化策略...")
    config = AdvancedStrategyConfig(
        initial_capital=100000,
        risk_per_trade=0.01,
        use_multi_timeframe=True,
        use_dynamic_position=True,
        use_smart_exit=True,
        use_multi_strategy=True,
        use_ml_filter=True,
        use_market_state=True
    )
    
    strategy = AdvancedOptimizedStrategy(config)
    print("   ✅ 策略初始化完成")
    print()
    
    # 运行回测
    print("🚀 运行回测...")
    print("-" * 80)
    
    results = strategy.run_backtest(data)
    
    print()
    print("=" * 80)
    print("📈 回测结果")
    print("=" * 80)
    print()
    
    # 显示结果
    print(f"💰 初始资金：    ${config.initial_capital:>12,.2f}")
    print(f"💰 最终资金：    ${results['final_capital']:>12,.2f}")
    print(f"📊 总收益率：    {results['total_return']:>12.2%}")
    print()
    
    print(f"📊 交易次数：    {results['total_trades']:>12d}")
    print(f"✅ 盈利交易：    {results['wins']:>12d}")
    print(f"❌ 亏损交易：    {results['losses']:>12d}")
    print(f"🎯 胜率：        {results['win_rate']:>12.1%}")
    print()
    
    print(f"💵 平均盈利：    ${results['avg_win']:>12,.2f}")
    print(f"💸 平均亏损：    ${results['avg_loss']:>12,.2f}")
    print(f"📊 盈亏比：      {results['profit_loss_ratio']:>12.2f}")
    print()
    
    print(f"📈 夏普比率：    {results['sharpe_ratio']:>12.2f}")
    print(f"📉 最大回撤：    {results['max_drawdown']:>12.2%}")
    print()
    
    # 目标检查
    print("=" * 80)
    print("🎯 目标达成检查")
    print("=" * 80)
    print()
    
    targets = [
        ("胜率 ≥70%", results['win_rate'] >= 0.70),
        ("盈亏比 ≥3:1", results['profit_loss_ratio'] >= 3.0),
        ("夏普比率 >2.0", results['sharpe_ratio'] > 2.0),
        ("最大回撤 <5%", results['max_drawdown'] >= -0.05),
    ]
    
    all_passed = True
    for target, passed in targets:
        status = "✅" if passed else "❌"
        print(f"  {status} {target}")
        if not passed:
            all_passed = False
    
    print()
    if all_passed:
        print("🎉 恭喜！所有目标已达成!")
    else:
        print("⚠️  部分目标未达成，建议进一步优化")
    
    print()
    print("=" * 80)
    
    # 保存结果
    reports_dir = project_root / 'reports'
    reports_dir.mkdir(exist_ok=True)
    
    # 保存绩效摘要
    summary_file = reports_dir / 'quick_backtest_summary.txt'
    with open(summary_file, 'w', encoding='utf-8') as f:
        f.write("高级策略优化 - 快速回测结果\n")
        f.write("=" * 60 + "\n\n")
        f.write(f"回测时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"数据范围：{data.index[0]} 至 {data.index[-1]}\n")
        f.write(f"K 线数量：{len(data)}\n\n")
        
        f.write("绩效指标\n")
        f.write("-" * 60 + "\n")
        for key, value in results.items():
            if key != 'equity_curve':
                f.write(f"{key}: {value}\n")
    
    print(f"📁 结果已保存至：{summary_file}")
    print()
    
    return results


if __name__ == '__main__':
    try:
        run_quick_backtest()
    except KeyboardInterrupt:
        print("\n\n⚠️  回测被用户中断")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ 回测失败：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
