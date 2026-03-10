#!/usr/bin/env python3
"""
回测系统测试脚本
"""

import sys
from pathlib import Path

# 添加 src 到路径
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from datetime import datetime, timedelta
import pandas as pd
import numpy as np


def test_data_manager():
    """测试数据管理模块"""
    print("\n【测试数据管理器】")
    
    from data_manager import DataManager
    
    dm = DataManager()
    
    # 测试数据库初始化
    assert Path(dm.db_path).exists(), "数据库未创建"
    print("✓ 数据库初始化成功")
    
    # 测试数据下载（小样本）
    end_date = datetime.now().strftime('%Y-%m-%d')
    start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
    
    data = dm.download_yfinance('XAUUSD', start_date, end_date, '1h')
    
    if not data.empty:
        print(f"✓ 数据下载成功：{len(data)} 条")
        assert 'open' in data.columns
        assert 'high' in data.columns
        assert 'low' in data.columns
        assert 'close' in data.columns
        print("✓ 数据列完整")
        
        # 测试数据清洗
        cleaned = dm.clean_data(data)
        print(f"✓ 数据清洗完成：{len(cleaned)} 条")
        
        # 测试保存
        dm.save_to_csv(cleaned, 'XAUUSD', '1h')
        print("✓ CSV 保存成功")
        
        # 测试加载
        loaded = dm.load_from_csv('XAUUSD', '1h')
        assert len(loaded) == len(cleaned)
        print("✓ CSV 加载成功")
    else:
        print("⚠ 数据下载失败（可能网络问题）")
    
    print("数据管理器测试完成\n")


def test_backtest_engine():
    """测试回测引擎"""
    print("\n【测试回测引擎】")
    
    from backtest_engine import BacktestEngine, BacktestConfig, OrderSide
    from data_manager import DataManager
    
    # 创建测试数据
    dates = pd.date_range(start='2025-01-01', periods=1000, freq='1H')
    np.random.seed(42)
    
    # 生成随机价格序列（随机游走）
    prices = 2000 + np.cumsum(np.random.randn(1000) * 2)
    
    test_data = pd.DataFrame({
        'timestamp': dates,
        'open': prices + np.random.randn(1000) * 0.5,
        'high': prices + np.abs(np.random.randn(1000) * 0.5),
        'low': prices - np.abs(np.random.randn(1000) * 0.5),
        'close': prices,
        'volume': np.random.randint(100, 1000, 1000),
    })
    
    test_data['symbol'] = 'XAUUSD'
    test_data['timeframe'] = '1h'
    
    print(f"✓ 测试数据生成：{len(test_data)} 条")
    
    # 测试回测引擎
    config = BacktestConfig(initial_capital=10000)
    engine = BacktestEngine(config)
    engine.load_data(test_data, 'XAUUSD')
    
    # 简单策略：每 100 根 K 线交易一次
    trade_counter = [0]
    
    def simple_strategy(bar, eng):
        current_idx = eng.data[eng.data['timestamp'] == bar['timestamp']].index[0]
        
        if current_idx % 100 == 0 and eng.symbol not in eng.positions:
            eng.open_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
                side=OrderSide.BUY,
                stop_loss=bar['close'] * 0.99,
                take_profit=bar['close'] * 1.02,
            )
            trade_counter[0] += 1
        elif current_idx % 100 == 50 and eng.symbol in eng.positions:
            eng.close_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
                exit_reason='TEST',
            )
    
    results = engine.run(simple_strategy)
    
    assert 'total_trades' in results
    assert 'equity_curve' in results
    print(f"✓ 回测运行成功：{results['total_trades']} 笔交易")
    print(f"✓ 最终权益：${results['final_equity']:,.2f}")
    print(f"✓ 收益率：{results['total_return_pct']:.2f}%")
    
    print("回测引擎测试完成\n")


def test_performance_analyzer():
    """测试性能分析器"""
    print("\n【测试性能分析器】")
    
    from backtest_engine import BacktestEngine, BacktestConfig, OrderSide, Trade
    from performance import PerformanceAnalyzer
    from datetime import datetime
    import pandas as pd
    
    # 创建模拟交易记录
    trades = []
    base_time = datetime(2025, 1, 1)
    
    for i in range(50):
        pnl = np.random.randn() * 100  # 随机盈亏
        trade = Trade(
            id=f'TRD_{i}',
            symbol='XAUUSD',
            side='long',
            entry_time=base_time + timedelta(hours=i*2),
            entry_price=2000,
            exit_time=base_time + timedelta(hours=i*2+1),
            exit_price=2000 + pnl,
            size=0.1,
            pnl=pnl,
            pnl_percent=pnl / 10000 * 100,
            commission=1,
            swap=0,
            bars_held=1,
        )
        trades.append(trade)
    
    # 创建权益曲线
    equity_data = []
    equity = 10000
    for i in range(1000):
        equity += np.random.randn() * 10
        equity_data.append({
            'timestamp': base_time + timedelta(hours=i),
            'equity': equity,
            'capital': 10000,
            'unrealized_pnl': 0,
            'positions': 0,
        })
    
    equity_curve = pd.DataFrame(equity_data)
    
    # 测试分析器
    analyzer = PerformanceAnalyzer(initial_capital=10000)
    metrics = analyzer.analyze(trades, equity_curve)
    
    assert metrics.total_trades == 50
    assert metrics.win_rate >= 0 and metrics.win_rate <= 100
    print(f"✓ 性能分析完成")
    print(f"  总交易：{metrics.total_trades}")
    print(f"  胜率：{metrics.win_rate:.1f}%")
    print(f"  夏普比率：{metrics.sharpe_ratio:.2f}")
    
    print("性能分析器测试完成\n")


def test_strategies():
    """测试策略模块"""
    print("\n【测试策略模块】")
    
    from strategies.ma_strategy import MAStrategy
    from strategies.bollinger_strategy import BollingerStrategy
    from strategies.rsi_strategy import RSIStrategy
    
    # 测试 MA 策略
    ma_strategy = MAStrategy(ma_fast=10, ma_slow=50)
    assert ma_strategy.ma_fast == 10
    assert ma_strategy.ma_slow == 50
    print("✓ MA 策略初始化成功")
    
    # 测试布林带策略
    bb_strategy = BollingerStrategy(period=20, std_dev=2.0)
    assert bb_strategy.period == 20
    print("✓ 布林带策略初始化成功")
    
    # 测试 RSI 策略
    rsi_strategy = RSIStrategy(period=14, oversold=30, overbought=70)
    assert rsi_strategy.period == 14
    print("✓ RSI 策略初始化成功")
    
    print("策略模块测试完成\n")


def run_all_tests():
    """运行所有测试"""
    print("\n" + "="*70)
    print(" " * 25 + "回测系统测试")
    print("="*70)
    
    try:
        test_data_manager()
        test_backtest_engine()
        test_performance_analyzer()
        test_strategies()
        
        print("\n" + "="*70)
        print(" " * 25 + "✅ 所有测试通过！")
        print("="*70 + "\n")
        return True
        
    except Exception as e:
        print(f"\n❌ 测试失败：{e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)
