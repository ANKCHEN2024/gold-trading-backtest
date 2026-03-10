"""
参数网格搜索优化脚本
测试不同参数组合，找到最优配置
"""

import pandas as pd
import numpy as np
from itertools import product
from typing import Dict, List, Tuple
from datetime import datetime
import sys
sys.path.insert(0, '/Users/chenggl/workspace/trading-backtest/src')
sys.path.insert(0, '/Users/chenggl/workspace/trading-backtest/strategies')

from data_manager import DataManager
from optimized_ema_atr_strategy import OptimizedEMAATRStrategy, StrategyConfig, PartialExit, TrailingStopConfig


def run_parameter_grid_search(data: pd.DataFrame, symbol: str = 'XAUUSD') -> pd.DataFrame:
    """
    运行参数网格搜索
    
    Args:
        data: OHLCV 数据
        symbol: 交易对
    
    Returns:
        参数优化结果 DataFrame
    """
    # 参数网格
    atr_periods = [10, 14, 20]
    stop_multiples = [1.0, 1.5, 2.0]
    take_profit_multiples = [2.0, 2.5, 3.0]
    trailing_activation = [1.0, 1.5, 2.0]
    
    results = []
    total_combinations = len(atr_periods) * len(stop_multiples) * len(take_profit_multiples) * len(trailing_activation)
    
    print(f"\n开始参数网格搜索，共 {total_combinations} 种组合...\n")
    
    for i, (atr, stop_mult, tp_mult, trail_act) in enumerate(
        product(atr_periods, stop_multiples, take_profit_multiples, trailing_activation)
    ):
        print(f"[{i+1}/{total_combinations}] 测试：ATR={atr}, SL={stop_mult}×, TP={tp_mult}×, Trail={trail_act}R")
        
        try:
            # 创建策略配置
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
            
            # 运行策略
            strategy = OptimizedEMAATRStrategy(config)
            results_dict = strategy.run_backtest(data, symbol)
            
            # 计算盈利因子
            total_profit = sum([t.pnl for t in results_dict['trades'] if t.pnl > 0])
            total_loss = abs(sum([t.pnl for t in results_dict['trades'] if t.pnl < 0]))
            profit_factor = total_profit / total_loss if total_loss > 0 else 0
            
            # 记录结果
            results.append({
                'atr_period': atr,
                'stop_multiple': stop_mult,
                'take_profit_multiple': tp_mult,
                'trailing_activation': trail_act,
                'total_trades': results_dict['total_trades'],
                'win_rate': results_dict['win_rate'],
                'profit_factor': profit_factor,
                'avg_win': results_dict['avg_win'],
                'avg_loss': results_dict['avg_loss'],
                'total_return_pct': results_dict['total_return_pct'],
                'max_drawdown_pct': results_dict['max_drawdown_pct'],
                'final_equity': results_dict['final_equity'],
            })
            
            print(f"  → 交易：{results_dict['total_trades']}, 胜率：{results_dict['win_rate']:.1f}%, "
                  f"盈亏比：{profit_factor:.2f}, 收益：{results_dict['total_return_pct']:.1f}%, "
                  f"回撤：{results_dict['max_drawdown_pct']:.1f}%")
            
        except Exception as e:
            print(f"  → 错误：{e}")
            continue
    
    # 转换为 DataFrame
    results_df = pd.DataFrame(results)
    
    return results_df


def find_best_parameters(results_df: pd.DataFrame, 
                        min_win_rate: float = 50.0,
                        min_profit_factor: float = 2.0,
                        max_drawdown: float = 10.0) -> Dict:
    """
    找到最佳参数组合
    
    Args:
        results_df: 参数搜索结果
        min_win_rate: 最小胜率
        min_profit_factor: 最小盈利因子
        max_drawdown: 最大回撤
    
    Returns:
        最佳参数配置
    """
    # 过滤符合条件的参数
    filtered = results_df[
        (results_df['win_rate'] >= min_win_rate) &
        (results_df['profit_factor'] >= min_profit_factor) &
        (results_df['max_drawdown_pct'] >= -max_drawdown)
    ]
    
    if filtered.empty:
        print("\n⚠️  没有找到符合所有条件的参数组合，放宽条件...")
        # 放宽条件
        filtered = results_df[
            (results_df['win_rate'] >= min_win_rate - 5) &
            (results_df['profit_factor'] >= min_profit_factor - 0.5) &
            (results_df['max_drawdown_pct'] >= -max_drawdown - 5)
        ]
    
    if filtered.empty:
        print("⚠️  即使放宽条件也没有找到合适的参数")
        return None
    
    # 按盈利因子排序
    best = filtered.sort_values('profit_factor', ascending=False).iloc[0]
    
    return {
        'atr_period': int(best['atr_period']),
        'stop_multiple': best['stop_multiple'],
        'take_profit_multiple': best['take_profit_multiple'],
        'trailing_activation': best['trailing_activation'],
        'metrics': {
            'total_trades': int(best['total_trades']),
            'win_rate': best['win_rate'],
            'profit_factor': best['profit_factor'],
            'total_return_pct': best['total_return_pct'],
            'max_drawdown_pct': best['max_drawdown_pct'],
            'final_equity': best['final_equity'],
        }
    }


def generate_optimization_report(results_df: pd.DataFrame, 
                                best_params: Dict,
                                output_file: str = None) -> str:
    """
    生成参数优化报告
    
    Args:
        results_df: 参数搜索结果
        best_params: 最佳参数
        output_file: 输出文件路径
    
    Returns:
        报告内容
    """
    report = []
    report.append("=" * 80)
    report.append("交易策略参数优化报告")
    report.append("=" * 80)
    report.append(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("")
    
    # 最佳参数
    report.append("-" * 80)
    report.append("🏆 最佳参数组合")
    report.append("-" * 80)
    report.append(f"ATR 周期：          {best_params['atr_period']}")
    report.append(f"止损倍数：          {best_params['stop_multiple']}× ATR")
    report.append(f"止盈倍数：          {best_params['take_profit_multiple']}× ATR")
    report.append(f"移动止盈启动点：    {best_params['trailing_activation']}R")
    report.append("")
    
    # 性能指标
    metrics = best_params['metrics']
    report.append("-" * 80)
    report.append("📊 性能指标")
    report.append("-" * 80)
    report.append(f"总交易次数：        {metrics['total_trades']}")
    report.append(f"胜率：              {metrics['win_rate']:.2f}%")
    report.append(f"盈亏比：            {metrics['profit_factor']:.2f}:1")
    report.append(f"总收益率：          {metrics['total_return_pct']:.2f}%")
    report.append(f"最大回撤：          {abs(metrics['max_drawdown_pct']):.2f}%")
    report.append(f"最终权益：          ${metrics['final_equity']:,.2f}")
    report.append("")
    
    # 参数敏感性分析
    report.append("-" * 80)
    report.append("📈 参数敏感性分析（Top 10）")
    report.append("-" * 80)
    
    top_10 = results_df.nlargest(10, 'profit_factor')
    for idx, row in top_10.iterrows():
        report.append(f"#{idx+1}: ATR={row['atr_period']}, SL={row['stop_multiple']}×, "
                     f"TP={row['take_profit_multiple']}×, Trail={row['trailing_activation']}R → "
                     f"PF={row['profit_factor']:.2f}, WR={row['win_rate']:.1f}%, "
                     f"Ret={row['total_return_pct']:.1f}%, DD={abs(row['max_drawdown_pct']):.1f}%")
    
    report.append("")
    
    # 参数分布统计
    report.append("-" * 80)
    report.append("📉 参数分布统计")
    report.append("-" * 80)
    
    for param in ['atr_period', 'stop_multiple', 'take_profit_multiple', 'trailing_activation']:
        grouped = results_df.groupby(param)['profit_factor'].mean()
        best_val = grouped.idxmax()
        report.append(f"{param}: 最优值 = {best_val}, 平均 PF = {grouped.max():.2f}")
    
    report.append("")
    report.append("=" * 80)
    
    report_text = "\n".join(report)
    
    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"\n报告已保存到：{output_file}")
    
    return report_text


def compare_strategies(original_results: Dict, optimized_results: Dict) -> str:
    """
    对比优化前后的策略性能
    
    Args:
        original_results: 原始策略结果
        optimized_results: 优化后策略结果
    
    Returns:
        对比报告
    """
    report = []
    report.append("\n" + "=" * 80)
    report.append("策略优化对比分析")
    report.append("=" * 80)
    report.append("")
    
    report.append(f"{'指标':<20} {'优化前':>15} {'优化后':>15} {'改善':>15}")
    report.append("-" * 80)
    
    metrics = [
        ('总收益率 (%)', 'total_return_pct'),
        ('胜率 (%)', 'win_rate'),
        ('盈亏比', 'profit_factor'),
        ('最大回撤 (%)', 'max_drawdown_pct'),
        ('总交易次数', 'total_trades'),
    ]
    
    for name, key in metrics:
        orig = original_results.get(key, 0)
        opt = optimized_results.get(key, 0)
        
        if key in ['max_drawdown_pct']:
            # 回撤越小越好
            improvement = abs(orig) - abs(opt)
            sign = "✅" if improvement > 0 else "❌"
        else:
            # 其他越大越好
            improvement = opt - orig
            sign = "✅" if improvement > 0 else "❌"
        
        improvement_pct = (improvement / abs(orig) * 100) if orig != 0 else 0
        
        report.append(f"{name:<20} {orig:>14.2f} {opt:>15.2f} {sign} {improvement:>+8.2f} ({improvement_pct:>+6.1f}%)")
    
    report.append("")
    report.append("-" * 80)
    
    # 计算盈利因子改善
    orig_pf = original_results.get('profit_factor', 0)
    opt_pf = optimized_results.get('profit_factor', 0)
    
    if opt_pf >= 2.5:
        report.append("✅ 盈亏比达到目标（≥2.5:1）")
    else:
        report.append(f"⚠️  盈亏比 {opt_pf:.2f}:1，距离目标 3:1 还有差距")
    
    if optimized_results.get('win_rate', 0) >= 50:
        report.append("✅ 胜率达标（≥50%）")
    
    if abs(optimized_results.get('max_drawdown_pct', 0)) < 10:
        report.append("✅ 最大回撤控制在目标内（<10%）")
    
    report.append("=" * 80)
    
    report_text = "\n".join(report)
    print(report_text)
    
    return report_text


def main():
    """主函数"""
    print("=" * 80)
    print("外汇黄金交易策略参数优化")
    print("=" * 80)
    
    # 加载数据
    dm = DataManager()
    data = dm.load_from_csv('XAUUSD', '1h')
    
    if data.empty:
        print("❌ 未找到数据，请先下载")
        return
    
    print(f"✅ 数据加载完成：{len(data)} 条 K 线")
    print(f"   时间范围：{data['timestamp'].min()} 至 {data['timestamp'].max()}")
    
    # 运行参数网格搜索
    results_df = run_parameter_grid_search(data)
    
    # 保存完整结果
    results_df.to_csv('/Users/chenggl/workspace/trading-backtest/docs/parameter_search_results.csv', index=False)
    print(f"\n✅ 完整结果已保存到：parameter_search_results.csv")
    
    # 找到最佳参数
    best_params = find_best_parameters(results_df)
    
    if best_params:
        print("\n" + "=" * 80)
        print("🎯 最佳参数组合")
        print("=" * 80)
        print(f"ATR 周期：{best_params['atr_period']}")
        print(f"止损倍数：{best_params['stop_multiple']}× ATR")
        print(f"止盈倍数：{best_params['take_profit_multiple']}× ATR")
        print(f"移动止盈启动：{best_params['trailing_activation']}R")
        print("")
        print("性能指标:")
        print(f"  胜率：{best_params['metrics']['win_rate']:.2f}%")
        print(f"  盈亏比：{best_params['metrics']['profit_factor']:.2f}:1")
        print(f"  总收益：{best_params['metrics']['total_return_pct']:.2f}%")
        print(f"  最大回撤：{abs(best_params['metrics']['max_drawdown_pct']):.2f}%")
        
        # 生成报告
        report = generate_optimization_report(
            results_df, 
            best_params,
            output_file='/Users/chenggl/workspace/trading-backtest/docs/optimization_report.md'
        )
        
        print("\n" + report)
    
    return results_df, best_params


if __name__ == '__main__':
    main()
