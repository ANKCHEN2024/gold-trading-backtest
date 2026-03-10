#!/usr/bin/env python3
"""
交易回测系统 - 主运行脚本
"""

import argparse
import sys
from pathlib import Path

# 添加 src 到路径
sys.path.insert(0, str(Path(__file__).parent / 'src'))

from data_manager import DataManager
from backtest_engine import BacktestEngine, BacktestConfig, OrderSide
from performance import PerformanceAnalyzer
from visualization import BacktestVisualizer
from optimizer import ParameterOptimizer

# 导入策略
from strategies.ma_strategy import ma_strategy, MAStrategy
from strategies.bollinger_strategy import bollinger_strategy, BollingerStrategy
from strategies.rsi_strategy import rsi_strategy, RSIStrategy


def run_backtest(symbol: str, timeframe: str, start_date: str, end_date: str,
                 strategy_name: str = 'ma', initial_capital: float = 10000.0,
                 download: bool = False, optimize: bool = False,
                 visualize: bool = True):
    """
    运行回测
    
    Args:
        symbol: 交易对符号
        timeframe: 时间周期
        start_date: 开始日期
        end_date: 结束日期
        strategy_name: 策略名称
        initial_capital: 初始资金
        download: 是否下载新数据
        optimize: 是否优化参数
        visualize: 是否生成可视化
    """
    print("\n" + "="*70)
    print(" " * 20 + "外汇黄金交易回测系统")
    print("="*70)
    
    # 1. 数据准备
    print("\n【1. 数据准备】")
    dm = DataManager()
    
    if download:
        print(f"下载 {symbol} 数据...")
        data_dict = dm.download_and_save(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            timeframes=[timeframe],
            save_csv=True,
            save_db=True,
        )
        data = data_dict.get(timeframe, dm.load_from_csv(symbol, timeframe))
    else:
        data = dm.load_from_csv(symbol, timeframe)
        if data.empty:
            print(f"未找到本地数据，请添加 --download 参数下载数据")
            return
    
    print(f"数据量：{len(data)} 条 K 线")
    print(f"时间范围：{data['timestamp'].min()} 至 {data['timestamp'].max()}")
    
    # 2. 配置回测引擎
    print("\n【2. 回测配置】")
    config = BacktestConfig(
        initial_capital=initial_capital,
        commission_rate=0.0001,
        spread=0.0003,
        slippage=0.0001,
        risk_per_trade=0.02,
    )
    
    engine = BacktestEngine(config)
    engine.load_data(data, symbol)
    
    # 3. 选择策略
    print("\n【3. 策略选择】")
    strategy_map = {
        'ma': ma_strategy,
        'bollinger': bollinger_strategy,
        'rsi': rsi_strategy,
    }
    
    if strategy_name not in strategy_map:
        print(f"未知策略：{strategy_name}")
        print(f"可用策略：{list(strategy_map.keys())}")
        return
    
    strategy_func = strategy_map[strategy_name]
    print(f"使用策略：{strategy_name}")
    
    # 4. 参数优化（可选）
    if optimize:
        print("\n【4. 参数优化】")
        param_grid = {
            'ma_fast': [5, 10, 20],
            'ma_slow': [50, 100, 200],
            'stop_loss_pct': [0.01, 0.02, 0.03],
            'take_profit_pct': [0.02, 0.03, 0.04],
        }
        
        optimizer = ParameterOptimizer(BacktestEngine, data, symbol, initial_capital)
        
        def strategy_with_params(bar, eng, params):
            if strategy_name == 'ma':
                ma_strategy(bar, eng, params)
            elif strategy_name == 'bollinger':
                bollinger_strategy(bar, eng, params)
            elif strategy_name == 'rsi':
                rsi_strategy(bar, eng, params)
        
        results_df = optimizer.grid_search(strategy_with_params, param_grid)
        
        if not results_df.empty:
            best_params = {
                k: results_df.iloc[0][k] 
                for k in ['ma_fast', 'ma_slow', 'stop_loss_pct', 'take_profit_pct'] 
                if k in results_df.columns
            }
            print(f"\n最佳参数：{best_params}")
            
            # 使用最佳参数回测
            def optimized_strategy(bar, eng):
                strategy_with_params(bar, eng, best_params)
            
            results = engine.run(optimized_strategy)
        else:
            results = engine.run(strategy_func)
    else:
        # 4. 运行回测
        print("\n【4. 运行回测】")
        results = engine.run(strategy_func)
    
    # 5. 性能分析
    print("\n【5. 性能分析】")
    analyzer = PerformanceAnalyzer(initial_capital=initial_capital)
    metrics = analyzer.analyze(results['trades'], results['equity_curve'])
    analyzer.print_report(metrics)
    
    # 6. 可视化
    if visualize:
        print("\n【6. 生成可视化】")
        visualizer = BacktestVisualizer(results)
        visualizer.generate_all_plots(save=True, show=False)
    
    print("\n" + "="*70)
    print("回测完成！")
    print("="*70 + "\n")
    
    return results, metrics


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='外汇黄金交易回测系统')
    
    parser.add_argument('--symbol', type=str, default='XAUUSD',
                       help='交易对符号 (默认：XAUUSD)')
    parser.add_argument('--timeframe', type=str, default='1h',
                       help='时间周期 (默认：1h)')
    parser.add_argument('--start', type=str, default=None,
                       help='开始日期 (YYYY-MM-DD, 默认：1 年前)')
    parser.add_argument('--end', type=str, default=None,
                       help='结束日期 (YYYY-MM-DD, 默认：今天)')
    parser.add_argument('--strategy', type=str, default='ma',
                       help='策略名称：ma, bollinger, rsi (默认：ma)')
    parser.add_argument('--capital', type=float, default=10000.0,
                       help='初始资金 (默认：10000)')
    parser.add_argument('--download', action='store_true',
                       help='下载新数据')
    parser.add_argument('--optimize', action='store_true',
                       help='参数优化')
    parser.add_argument('--no-visualize', action='store_true',
                       help='不生成可视化')
    
    args = parser.parse_args()
    
    # 设置默认日期
    from datetime import datetime, timedelta
    if args.end is None:
        args.end = datetime.now().strftime('%Y-%m-%d')
    if args.start is None:
        args.start = (datetime.now() - timedelta(days=365)).strftime('%Y-%m-%d')
    
    # 运行回测
    run_backtest(
        symbol=args.symbol,
        timeframe=args.timeframe,
        start_date=args.start,
        end_date=args.end,
        strategy_name=args.strategy,
        initial_capital=args.capital,
        download=args.download,
        optimize=args.optimize,
        visualize=not args.no_visualize,
    )


if __name__ == '__main__':
    main()
