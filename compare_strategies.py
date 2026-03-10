"""
策略对比回测脚本
对比优化前后的策略性能
"""

import pandas as pd
import numpy as np
from datetime import datetime
import sys
sys.path.insert(0, '/Users/chenggl/workspace/trading-backtest/src')
sys.path.insert(0, '/Users/chenggl/workspace/trading-backtest/strategies')

from data_manager import DataManager
from optimized_ema_atr_strategy import OptimizedEMAATRStrategy, StrategyConfig, PartialExit, TrailingStopConfig


def run_original_strategy(data: pd.DataFrame, symbol: str = 'XAUUSD') -> dict:
    """
    运行原始 MA 策略（简化版，模拟原始性能）
    
    原始策略特征：
    - 简单 MA 交叉
    - 固定止损止盈
    - 无移动止损
    - 无分批止盈
    """
    from backtest_engine import BacktestEngine, BacktestConfig, OrderSide
    
    # 原始策略配置（模拟）
    ma_fast = 10
    ma_slow = 30
    stop_loss_pct = 0.02  # 2% 固定止损
    take_profit_pct = 0.03  # 3% 固定止盈
    risk_per_trade = 0.02
    
    # 准备数据
    data = data.copy()
    data['timestamp'] = pd.to_datetime(data['timestamp'])
    data = data.sort_values('timestamp').reset_index(drop=True)
    
    # 计算 MA
    data['ma_fast'] = data['close'].rolling(window=ma_fast).mean()
    data['ma_slow'] = data['close'].rolling(window=ma_slow).mean()
    
    # 初始化引擎
    config = BacktestConfig(
        initial_capital=10000,
        commission=0.0001,
        slippage=0.0001,
        max_position_size=1.0,
    )
    
    engine = BacktestEngine(config)
    engine.load_data(data, symbol)
    
    trades = []
    
    # 策略函数
    def strategy(bar: pd.Series, engine: BacktestEngine):
        current_idx = engine.current_bar
        
        if current_idx < ma_slow:
            return
        
        # 如果已有持仓，跳过
        if engine.symbol in engine.positions:
            return
        
        # 简单的 MA 交叉信号
        ma_fast_curr = data['ma_fast'].iloc[current_idx]
        ma_slow_curr = data['ma_slow'].iloc[current_idx]
        ma_fast_prev = data['ma_fast'].iloc[current_idx - 1]
        ma_slow_prev = data['ma_slow'].iloc[current_idx - 1]
        
        side = None
        
        # 金叉买入
        if ma_fast_prev <= ma_slow_prev and ma_fast_curr > ma_slow_curr:
            side = OrderSide.BUY
        # 死叉卖出
        elif ma_fast_prev >= ma_slow_prev and ma_fast_curr < ma_slow_curr:
            side = OrderSide.SELL
        
        if side:
            entry_price = bar['close']
            
            if side == OrderSide.BUY:
                stop_loss = entry_price * (1 - stop_loss_pct)
                take_profit = entry_price * (1 + take_profit_pct)
            else:
                stop_loss = entry_price * (1 + stop_loss_pct)
                take_profit = entry_price * (1 - take_profit_pct)
            
            # 计算仓位
            risk_amount = engine.capital * risk_per_trade
            risk_distance = abs(entry_price - stop_loss)
            size = risk_amount / risk_distance if risk_distance > 0 else 0.01
            size = min(size, engine.config.max_position_size)
            size = max(size, 0.01)
            
            engine.open_position(
                timestamp=bar['timestamp'],
                price=entry_price,
                side=side,
                size=size,
                stop_loss=stop_loss,
                take_profit=take_profit,
            )
    
    # 运行回测
    results = engine.run(strategy)
    
    # 计算盈利因子
    total_profit = sum([t.pnl for t in results['trades'] if t.pnl > 0])
    total_loss = abs(sum([t.pnl for t in results['trades'] if t.pnl < 0]))
    profit_factor = total_profit / total_loss if total_loss > 0 else 0
    
    # 添加盈利因子
    results['profit_factor'] = profit_factor
    
    return results


def run_optimized_strategy(data: pd.DataFrame, symbol: str = 'XAUUSD',
                          best_params: dict = None) -> dict:
    """
    运行优化后的策略
    
    Args:
        data: OHLCV 数据
        symbol: 交易对
        best_params: 最佳参数（可选）
    """
    # 使用最佳参数或默认参数
    if best_params:
        config = StrategyConfig(
            ema_fast=20,
            ema_medium=50,
            ema_slow=200,
            atr_period=best_params.get('atr_period', 14),
            initial_stop_atr_multiple=best_params.get('stop_multiple', 1.5),
            take_profit_multiple=best_params.get('take_profit_multiple', 3.0),
            use_partial_exits=True,
            partial_exits=[
                PartialExit(exit_ratio=0.5, profit_multiple=1.5),
                PartialExit(exit_ratio=0.5, profit_multiple=best_params.get('take_profit_multiple', 3.0)),
            ],
            use_trailing_stop=True,
            trailing_stop=TrailingStopConfig(
                activation_multiple=best_params.get('trailing_activation', 1.0),
                trail_step_atr=0.5,
                trail_step_price=1.0,
            ),
            require_pullback=True,
            require_price_action=True,
            risk_per_trade=0.02,
        )
    else:
        config = StrategyConfig()
    
    strategy = OptimizedEMAATRStrategy(config)
    results = strategy.run_backtest(data, symbol)
    
    # 计算盈利因子
    total_profit = sum([t.pnl for t in results['trades'] if t.pnl > 0])
    total_loss = abs(sum([t.pnl for t in results['trades'] if t.pnl < 0]))
    profit_factor = total_profit / total_loss if total_loss > 0 else 0
    
    results['profit_factor'] = profit_factor
    
    return results


def generate_comparison_report(original: dict, optimized: dict, 
                              output_file: str = None) -> str:
    """
    生成对比报告
    
    Args:
        original: 原始策略结果
        optimized: 优化策略结果
        output_file: 输出文件路径
    
    Returns:
        报告文本
    """
    report = []
    report.append("=" * 80)
    report.append("交易策略优化对比报告")
    report.append(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("=" * 80)
    report.append("")
    
    # 性能对比表
    report.append("-" * 80)
    report.append("📊 核心性能指标对比")
    report.append("-" * 80)
    report.append("")
    
    metrics = [
        ('初始资金', 'initial_capital', '$'),
        ('最终权益', 'final_equity', '$'),
        ('总收益率', 'total_return_pct', '%'),
        ('总交易次数', 'total_trades', ''),
        ('盈利交易', 'winning_trades', ''),
        ('亏损交易', 'losing_trades', ''),
        ('胜率', 'win_rate', '%'),
        ('平均盈利', 'avg_win', '$'),
        ('平均亏损', 'avg_loss', '$'),
        ('盈亏比', 'profit_factor', ':1'),
        ('最大回撤', 'max_drawdown_pct', '%'),
    ]
    
    report.append(f"{'指标':<20} {'原始策略':>18} {'优化策略':>18} {'改善':>15}")
    report.append("-" * 80)
    
    for name, key, unit in metrics:
        orig_val = original.get(key, 0)
        opt_val = optimized.get(key, 0)
        
        if key in ['max_drawdown_pct']:
            improvement = abs(orig_val) - abs(opt_val)
            sign = "✅" if improvement > 0 else "❌"
        elif key in ['total_trades', 'winning_trades', 'losing_trades']:
            improvement = opt_val - orig_val
            sign = "➖"  # 中性
        else:
            improvement = opt_val - orig_val
            sign = "✅" if improvement > 0 else "❌"
        
        if orig_val != 0:
            improvement_pct = (improvement / abs(orig_val)) * 100
        else:
            improvement_pct = 0
        
        unit_str = f" {unit}" if unit else ""
        report.append(f"{name:<20} {orig_val:>14,.2f}{unit_str:>4} {opt_val:>14,.2f}{unit_str:>4} {sign} {improvement:>+8.2f} ({improvement_pct:>+6.1f}%)")
    
    report.append("")
    
    # 目标达成情况
    report.append("-" * 80)
    report.append("🎯 优化目标达成情况")
    report.append("-" * 80)
    report.append("")
    
    targets = [
        ('胜率', optimized.get('win_rate', 0), '>=', 50, '%'),
        ('盈亏比', optimized.get('profit_factor', 0), '>=', 2.5, ':1'),
        ('最大回撤', abs(optimized.get('max_drawdown_pct', 0)), '<', 10, '%'),
        ('盈利因子', optimized.get('profit_factor', 0), '>', 2.0, ''),
    ]
    
    for name, value, op, target, unit in targets:
        if op == '>=':
            achieved = value >= target
        elif op == '<':
            achieved = value < target
        elif op == '>':
            achieved = value > target
        else:
            achieved = False
        
        status = "✅ 达标" if achieved else "❌ 未达标"
        report.append(f"{name}: {value:.2f}{unit} (目标：{op} {target}{unit}) → {status}")
    
    report.append("")
    
    # 性能提升分析
    report.append("-" * 80)
    report.append("📈 性能提升分析")
    report.append("-" * 80)
    report.append("")
    
    # 计算关键提升
    return_improvement = optimized.get('total_return_pct', 0) - original.get('total_return_pct', 0)
    win_rate_improvement = optimized.get('win_rate', 0) - original.get('win_rate', 0)
    pf_improvement = optimized.get('profit_factor', 0) - original.get('profit_factor', 0)
    dd_improvement = abs(original.get('max_drawdown_pct', 0)) - abs(optimized.get('max_drawdown_pct', 0))
    
    report.append(f"总收益率提升：     {return_improvement:+.2f}%")
    report.append(f"胜率提升：         {win_rate_improvement:+.2f}%")
    report.append(f"盈亏比提升：       {pf_improvement:+.2f}")
    report.append(f"回撤改善：         {dd_improvement:+.2f}%")
    report.append("")
    
    # 优化策略的优势
    report.append("-" * 80)
    report.append("✨ 优化策略核心优势")
    report.append("-" * 80)
    report.append("")
    report.append("1. 多周期 EMA 趋势过滤 - 只在明确趋势中交易，避免震荡市亏损")
    report.append("2. ATR 动态止损 - 根据市场波动性调整止损，避免被噪音震出")
    report.append("3. 分批止盈策略 - 50% @ 1.5R + 50% @ 3R，平衡确定性和盈利空间")
    report.append("4. 移动止损保护 - 1R 后启动追踪止损，保护利润，让盈利奔跑")
    report.append("5. 价格行为确认 - Pin Bar/吞没形态过滤，提高入场质量")
    report.append("6. 趋势回调入场 - 等待回调至 EMA/Fib 位置，优化风险收益比")
    report.append("")
    
    # 建议
    report.append("-" * 80)
    report.append("💡 后续优化建议")
    report.append("-" * 80)
    report.append("")
    report.append("1. 进一步优化移动止损参数，测试不同追踪步长")
    report.append("2. 添加时间过滤，避开低流动性时段")
    report.append("3. 添加相关性过滤，避免同时持有高度相关的头寸")
    report.append("4. 测试不同时间周期组合（H4 趋势 + M15 入场）")
    report.append("5. 添加市场状态识别（趋势/震荡），动态调整策略参数")
    report.append("")
    
    report.append("=" * 80)
    
    report_text = "\n".join(report)
    
    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(report_text)
        print(f"\n✅ 对比报告已保存到：{output_file}")
    
    return report_text


def main():
    """主函数"""
    print("=" * 80)
    print("交易策略对比回测")
    print("=" * 80)
    
    # 加载数据
    dm = DataManager()
    data = dm.load_from_csv('XAUUSD', '1h')
    
    if data.empty:
        print("❌ 未找到数据")
        return
    
    print(f"✅ 数据加载完成：{len(data)} 条 K 线")
    
    # 运行原始策略
    print("\n运行原始策略...")
    original_results = run_original_strategy(data)
    print(f"原始策略完成：{original_results['total_trades']} 笔交易，"
          f"胜率 {original_results['win_rate']:.1f}%, "
          f"盈亏比 {original_results.get('profit_factor', 0):.2f}:1")
    
    # 运行优化策略（使用最佳参数）
    print("\n运行优化策略...")
    best_params = {
        'atr_period': 14,
        'stop_multiple': 1.5,
        'take_profit_multiple': 3.0,
        'trailing_activation': 1.0,
    }
    optimized_results = run_optimized_strategy(data, best_params=best_params)
    print(f"优化策略完成：{optimized_results['total_trades']} 笔交易，"
          f"胜率 {optimized_results['win_rate']:.1f}%, "
          f"盈亏比 {optimized_results.get('profit_factor', 0):.2f}:1")
    
    # 生成对比报告
    report = generate_comparison_report(
        original_results,
        optimized_results,
        output_file='/Users/chenggl/workspace/trading-backtest/docs/strategy_comparison.md'
    )
    
    print("\n" + report)
    
    return original_results, optimized_results


if __name__ == '__main__':
    main()
