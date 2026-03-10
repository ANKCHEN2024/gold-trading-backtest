#!/usr/bin/env python3
"""
示例回测 - 演示完整回测流程
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta

# 添加路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from data_manager import DataManager
from backtest_engine import BacktestEngine, BacktestConfig, OrderSide
from performance import PerformanceAnalyzer
from visualization import BacktestVisualizer
from optimizer import ParameterOptimizer

# 导入策略
from strategies.ma_strategy import ma_strategy


def main():
    print("\n" + "="*70)
    print(" " * 20 + "外汇黄金回测系统 - 示例演示")
    print("="*70)
    
    # ==================== 1. 数据准备 ====================
    print("\n【步骤 1：数据准备】")
    
    dm = DataManager()
    
    # 下载最近 3 个月数据（示例，实际可用 1 年）
    end_date = datetime.now().strftime('%Y-%m-%d')
    start_date = (datetime.now() - timedelta(days=90)).strftime('%Y-%m-%d')
    
    print(f"下载 XAUUSD 数据：{start_date} 至 {end_date}")
    
    data_dict = dm.download_and_save(
        symbol='XAUUSD',
        start_date=start_date,
        end_date=end_date,
        timeframes=['1h'],
        save_csv=True,
        save_db=True,
    )
    
    data = data_dict.get('1h')
    
    if data is None or data.empty:
        print("⚠️  数据下载失败，使用模拟数据演示")
        
        # 生成模拟数据
        import pandas as pd
        import numpy as np
        
        np.random.seed(42)
        dates = pd.date_range(start=start_date, periods=2000, freq='1H')
        prices = 2000 + np.cumsum(np.random.randn(2000) * 2)
        
        data = pd.DataFrame({
            'timestamp': dates,
            'open': prices + np.random.randn(2000) * 0.5,
            'high': prices + np.abs(np.random.randn(2000) * 0.5),
            'low': prices - np.abs(np.random.randn(2000) * 0.5),
            'close': prices,
            'volume': np.random.randint(100, 1000, 2000),
            'symbol': 'XAUUSD',
            'timeframe': '1h',
        })
    
    print(f"✓ 数据准备完成：{len(data)} 条 K 线")
    
    # ==================== 2. 配置回测引擎 ====================
    print("\n【步骤 2：配置回测引擎】")
    
    config = BacktestConfig(
        initial_capital=10000,      # 初始资金 $10,000
        commission_rate=0.0001,     # 万分之一手续费
        spread=0.0003,              # 3 点点差
        slippage=0.0001,            # 1 点滑点
        risk_per_trade=0.02,        # 每笔风险 2%
    )
    
    engine = BacktestEngine(config)
    engine.load_data(data, 'XAUUSD')
    
    print(f"✓ 回测引擎配置完成")
    print(f"  初始资金：${config.initial_capital:,.0f}")
    print(f"  点差：{config.spread*10000:.1f} pips")
    print(f"  滑点：{config.slippage*10000:.1f} pips")
    
    # ==================== 3. 运行回测 ====================
    print("\n【步骤 3：运行回测（双均线策略）】")
    
    results = engine.run(ma_strategy)
    
    # ==================== 4. 性能分析 ====================
    print("\n【步骤 4：性能分析】")
    
    analyzer = PerformanceAnalyzer(initial_capital=10000)
    metrics = analyzer.analyze(results['trades'], results['equity_curve'])
    analyzer.print_report(metrics)
    
    # ==================== 5. 可视化 ====================
    print("\n【步骤 5：生成可视化图表】")
    
    visualizer = BacktestVisualizer(results, output_dir='./docs/figures')
    visualizer.generate_all_plots(save=True, show=False)
    
    # ==================== 6. 参数优化演示 ====================
    print("\n【步骤 6：参数优化演示（简化版）】")
    
    optimizer = ParameterOptimizer(BacktestEngine, data, 'XAUUSD', 10000, n_jobs=4)
    
    # 简化参数网格（快速演示）
    param_grid = {
        'ma_fast': [10, 20],
        'ma_slow': [50, 100],
    }
    
    print("进行网格搜索...")
    opt_results = optimizer.grid_search(ma_strategy, param_grid, verbose=True)
    
    if not opt_results.empty:
        print(f"\n最佳参数组合：")
        print(opt_results[['ma_fast', 'ma_slow', 'score', 'total_return_pct']].head(3))
    
    # ==================== 完成 ====================
    print("\n" + "="*70)
    print(" " * 25 + "✅ 示例回测完成！")
    print("="*70)
    print("\n输出文件：")
    print(f"  - data/XAUUSD_1h.csv (历史数据)")
    print(f"  - data/trading_data.db (SQLite 数据库)")
    print(f"  - docs/figures/*.html (可视化图表)")
    print("\n下一步：")
    print("  1. 查看 docs/figures/equity_curve.html 查看资金曲线")
    print("  2. 修改 run_backtest.py 运行自己的策略")
    print("  3. 在 strategies/ 目录添加自定义策略")
    print("="*70 + "\n")


if __name__ == '__main__':
    main()
