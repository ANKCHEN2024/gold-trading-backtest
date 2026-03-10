#!/usr/bin/env python3
"""
交易策略优化主脚本
执行完整的优化流程：
1. 参数网格搜索
2. 找到最佳参数
3. 对比回测（优化前 vs 优化后）
4. 生成性能分析报告
"""

import pandas as pd
import numpy as np
from datetime import datetime
import sys
import os

# 添加路径
sys.path.insert(0, '/Users/chenggl/workspace/trading-backtest/src')
sys.path.insert(0, '/Users/chenggl/workspace/trading-backtest/strategies')

from data_manager import DataManager
from optimized_ema_atr_strategy import OptimizedEMAATRStrategy, StrategyConfig, PartialExit, TrailingStopConfig
from compare_strategies import run_original_strategy, run_optimized_strategy, generate_comparison_report


def generate_sample_data() -> pd.DataFrame:
    """
    生成模拟的黄金交易数据（用于测试）
    
    Returns:
        OHLCV 数据 DataFrame
    """
    np.random.seed(42)
    
    # 生成 2 年的小时数据
    start_date = datetime(2024, 1, 1)
    periods = 24 * 365 * 2  # 2 年
    
    # 生成时间序列
    timestamps = pd.date_range(start=start_date, periods=periods, freq='H')
    
    # 生成价格序列（随机游走 + 趋势）
    initial_price = 2000  # 黄金初始价格
    
    # 生成收益率（带均值回归和趋势）
    returns = np.random.normal(0, 0.001, periods)
    
    # 添加一些趋势
    trend = np.sin(np.linspace(0, 4 * np.pi, periods)) * 0.0005
    returns = returns + trend
    
    # 计算收盘价
    close = initial_price * np.cumprod(1 + returns)
    
    # 生成 OHLCV
    data = pd.DataFrame({
        'timestamp': timestamps,
        'open': close * (1 + np.random.uniform(-0.001, 0.001, periods)),
        'high': close * (1 + np.random.uniform(0, 0.002, periods)),
        'low': close * (1 - np.random.uniform(0, 0.002, periods)),
        'close': close,
        'volume': np.random.uniform(100, 1000, periods),
    })
    
    # 确保 high >= close, open 且 low <= close, open
    data['high'] = data[['high', 'open', 'close']].max(axis=1)
    data['low'] = data[['low', 'open', 'close']].min(axis=1)
    
    return data


def run_full_optimization(use_sample_data: bool = True):
    """
    运行完整的优化流程
    
    Args:
        use_sample_data: 是否使用模拟数据
    
    Returns:
        优化结果字典
    """
    print("=" * 80)
    print("外汇黄金交易策略优化系统")
    print("=" * 80)
    print(f"开始时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("")
    
    # 加载数据
    dm = DataManager()
    
    if use_sample_data:
        print("⚠️  使用模拟数据（真实数据不可用）")
        data = generate_sample_data()
        print(f"✅ 生成模拟数据：{len(data)} 条 K 线")
    else:
        data = dm.load_from_csv('XAUUSD', '1h')
        if data.empty:
            print("⚠️  未找到真实数据，使用模拟数据")
            data = generate_sample_data()
        else:
            print(f"✅ 加载真实数据：{len(data)} 条 K 线")
    
    print(f"   时间范围：{data['timestamp'].min()} 至 {data['timestamp'].max()}")
    print("")
    
    # ========== 步骤 1: 参数网格搜索 ==========
    print("=" * 80)
    print("步骤 1: 参数网格搜索")
    print("=" * 80)
    print("")
    
    from parameter_optimization import run_parameter_grid_search, find_best_parameters, generate_optimization_report
    
    # 简化参数网格（加快测试）
    atr_periods = [10, 14]
    stop_multiples = [1.0, 1.5]
    take_profit_multiples = [2.5, 3.0]
    trailing_activation = [1.0, 1.5]
    
    results = []
    total_combinations = len(atr_periods) * len(stop_multiples) * len(take_profit_multiples) * len(trailing_activation)
    
    print(f"测试 {total_combinations} 种参数组合...\n")
    
    for i, (atr, stop_mult, tp_mult, trail_act) in enumerate(
        __import__('itertools').product(atr_periods, stop_multiples, take_profit_multiples, trailing_activation)
    ):
        print(f"[{i+1}/{total_combinations}] ATR={atr}, SL={stop_mult}×, TP={tp_mult}×, Trail={trail_act}R")
        
        try:
            config = StrategyConfig(
                ema_fast=20,
                ema_medium=50,
                ema_slow=200,
                atr_period=atr,
                initial_stop_atr_multiple=stop_mult,
                take_profit_multiple=tp_mult,
                use_partial_exits=True,
                partial_exits=[
                    PartialExit(exit_ratio=0.5, profit_multiple=1.5),
                    PartialExit(exit_ratio=0.5, profit_multiple=tp_mult),
                ],
                use_trailing_stop=True,
                trailing_stop=TrailingStopConfig(
                    activation_multiple=trail_act,
                    trail_step_atr=0.5,
                    trail_step_price=1.0,
                ),
                require_pullback=True,
                require_price_action=True,
                risk_per_trade=0.02,
            )
            
            strategy = OptimizedEMAATRStrategy(config)
            result = strategy.run_backtest(data, 'XAUUSD')
            
            # 计算盈利因子
            total_profit = sum([t.pnl for t in result['trades'] if t.pnl > 0])
            total_loss = abs(sum([t.pnl for t in result['trades'] if t.pnl < 0]))
            profit_factor = total_profit / total_loss if total_loss > 0 else 0
            
            results.append({
                'atr_period': atr,
                'stop_multiple': stop_mult,
                'take_profit_multiple': tp_mult,
                'trailing_activation': trail_act,
                'total_trades': result['total_trades'],
                'win_rate': result['win_rate'],
                'profit_factor': profit_factor,
                'total_return_pct': result['total_return_pct'],
                'max_drawdown_pct': result['max_drawdown_pct'],
                'final_equity': result['final_equity'],
            })
            
            print(f"  → 交易：{result['total_trades']}, 胜率：{result['win_rate']:.1f}%, "
                  f"盈亏比：{profit_factor:.2f}, 收益：{result['total_return_pct']:.1f}%, "
                  f"回撤：{abs(result['max_drawdown_pct']):.1f}%\n")
            
        except Exception as e:
            print(f"  → 错误：{e}\n")
            continue
    
    results_df = pd.DataFrame(results)
    
    # 保存结果
    os.makedirs('/Users/chenggl/workspace/trading-backtest/docs', exist_ok=True)
    results_df.to_csv('/Users/chenggl/workspace/trading-backtest/docs/parameter_search_results.csv', index=False)
    print(f"✅ 参数搜索结果已保存")
    print("")
    
    # ========== 步骤 2: 找到最佳参数 ==========
    print("=" * 80)
    print("步骤 2: 确定最佳参数组合")
    print("=" * 80)
    print("")
    
    best_params = find_best_parameters(
        results_df,
        min_win_rate=50.0,
        min_profit_factor=2.0,
        max_drawdown=10.0
    )
    
    if not best_params:
        print("⚠️  未找到符合条件的参数，选择盈亏比最高的组合")
        best_idx = results_df['profit_factor'].idxmax()
        best_row = results_df.loc[best_idx]
        best_params = {
            'atr_period': int(best_row['atr_period']),
            'stop_multiple': best_row['stop_multiple'],
            'take_profit_multiple': best_row['take_profit_multiple'],
            'trailing_activation': best_row['trailing_activation'],
            'metrics': {
                'total_trades': int(best_row['total_trades']),
                'win_rate': best_row['win_rate'],
                'profit_factor': best_row['profit_factor'],
                'total_return_pct': best_row['total_return_pct'],
                'max_drawdown_pct': best_row['max_drawdown_pct'],
                'final_equity': best_row['final_equity'],
            }
        }
    
    print("🏆 最佳参数组合:")
    print(f"   ATR 周期：{best_params['atr_period']}")
    print(f"   止损倍数：{best_params['stop_multiple']}× ATR")
    print(f"   止盈倍数：{best_params['take_profit_multiple']}× ATR")
    print(f"   移动止盈启动：{best_params['trailing_activation']}R")
    print("")
    print("预期性能:")
    print(f"   胜率：{best_params['metrics']['win_rate']:.2f}%")
    print(f"   盈亏比：{best_params['metrics']['profit_factor']:.2f}:1")
    print(f"   总收益：{best_params['metrics']['total_return_pct']:.2f}%")
    print(f"   最大回撤：{abs(best_params['metrics']['max_drawdown_pct']):.2f}%")
    print("")
    
    # ========== 步骤 3: 对比回测 ==========
    print("=" * 80)
    print("步骤 3: 对比回测（优化前 vs 优化后）")
    print("=" * 80)
    print("")
    
    print("运行原始策略...")
    original_results = run_original_strategy(data)
    print(f"✅ 原始策略完成")
    print(f"   交易次数：{original_results['total_trades']}")
    print(f"   胜率：{original_results['win_rate']:.1f}%")
    print(f"   盈亏比：{original_results.get('profit_factor', 0):.2f}:1")
    print(f"   总收益：{original_results['total_return_pct']:.2f}%")
    print(f"   最大回撤：{abs(original_results['max_drawdown_pct']):.2f}%")
    print("")
    
    print("运行优化策略...")
    optimized_results = run_optimized_strategy(data, best_params=best_params)
    print(f"✅ 优化策略完成")
    print(f"   交易次数：{optimized_results['total_trades']}")
    print(f"   胜率：{optimized_results['win_rate']:.1f}%")
    print(f"   盈亏比：{optimized_results.get('profit_factor', 0):.2f}:1")
    print(f"   总收益：{optimized_results['total_return_pct']:.2f}%")
    print(f"   最大回撤：{abs(optimized_results['max_drawdown_pct']):.2f}%")
    print("")
    
    # ========== 步骤 4: 生成报告 ==========
    print("=" * 80)
    print("步骤 4: 生成性能分析报告")
    print("=" * 80)
    print("")
    
    # 生成对比报告
    comparison_report = generate_comparison_report(
        original_results,
        optimized_results,
        output_file='/Users/chenggl/workspace/trading-backtest/docs/strategy_comparison.md'
    )
    
    # 生成优化报告
    optimization_report = generate_optimization_report(
        results_df,
        best_params,
        output_file='/Users/chenggl/workspace/trading-backtest/docs/optimization_report.md'
    )
    
    # ========== 总结 ==========
    print("=" * 80)
    print("优化完成！")
    print("=" * 80)
    print("")
    print("📁 交付物:")
    print("   1. 优化后的策略代码:")
    print("      /Users/chenggl/workspace/trading-backtest/strategies/optimized_ema_atr_strategy.py")
    print("   2. 参数优化报告:")
    print("      /Users/chenggl/workspace/trading-backtest/docs/optimization_report.md")
    print("   3. 对比回测报告:")
    print("      /Users/chenggl/workspace/trading-backtest/docs/strategy_comparison.md")
    print("   4. 参数搜索结果:")
    print("      /Users/chenggl/workspace/trading-backtest/docs/parameter_search_results.csv")
    print("")
    
    # 目标达成检查
    print("=" * 80)
    print("🎯 目标达成检查")
    print("=" * 80)
    print("")
    
    targets = [
        ('胜率 ≥50%', optimized_results['win_rate'] >= 50),
        ('盈亏比 ≥2.5:1', optimized_results.get('profit_factor', 0) >= 2.5),
        ('最大回撤 <10%', abs(optimized_results['max_drawdown_pct']) < 10),
        ('盈利因子 >2.0', optimized_results.get('profit_factor', 0) > 2.0),
    ]
    
    all_passed = True
    for target, passed in targets:
        status = "✅" if passed else "❌"
        print(f"{status} {target}")
        if not passed:
            all_passed = False
    
    print("")
    if all_passed:
        print("🎉 所有目标已达成！")
    else:
        print("⚠️  部分目标未达成，建议进一步优化")
    
    print("")
    print(f"完成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    
    return {
        'best_params': best_params,
        'original_results': original_results,
        'optimized_results': optimized_results,
        'parameter_search': results_df,
    }


if __name__ == '__main__':
    results = run_full_optimization(use_sample_data=True)
