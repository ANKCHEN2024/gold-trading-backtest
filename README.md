# 外汇黄金交易回测系统

一个专业的外汇黄金交易回测引擎，支持多策略回测、参数优化和性能分析。

## 🚀 功能特性

### 1. 数据管理
- ✅ 历史数据下载（yfinance API，支持 1 年以上数据）
- ✅ 数据清洗与验证（OHLC 逻辑检查、异常值处理）
- ✅ K 线生成（1m/5m/15m/30m/1h/1d 多周期）
- ✅ 数据存储（CSV + SQLite 双存储）

### 2. 回测引擎
- ✅ 策略信号模拟
- ✅ 订单执行模拟（点差/滑点/手续费）
- ✅ 仓位管理（风险控制、资金管理）
- ✅ P&L 精确计算

### 3. 性能分析
- ✅ 胜率统计
- ✅ 盈亏比统计
- ✅ 最大回撤计算
- ✅ 夏普比率/索提诺比率
- ✅ 盈利因子
- ✅ 连续亏损分析
- ✅ 月度收益统计

### 4. 参数优化
- ✅ 网格搜索
- ✅ 参数敏感性分析
- ✅ 过拟合检测
- ✅ 前进分析（Walk-Forward）

### 5. 可视化
- ✅ 资金曲线
- ✅ 回撤曲线
- ✅ 交易分布
- ✅ 月度收益热力图
- ✅ 胜率分析
- ✅ 连续盈亏分析

## 📦 安装

### 1. 克隆项目
```bash
cd /Users/chenggl/workspace
# 项目已创建在 trading-backtest 目录
```

### 2. 安装依赖
```bash
cd trading-backtest
pip install -r requirements.txt
```

### 3. 验证安装
```bash
python -c "import pandas, numpy, plotly; print('依赖安装成功！')"
```

## 🎯 快速开始

### 基础回测
```bash
# 使用默认参数回测黄金（1 小时周期）
python run_backtest.py --symbol XAUUSD --timeframe 1h --download
```

### 使用不同策略
```bash
# 双均线策略
python run_backtest.py --strategy ma

# 布林带策略
python run_backtest.py --strategy bollinger

# RSI 策略
python run_backtest.py --strategy rsi
```

### 参数优化
```bash
# 自动优化策略参数
python run_backtest.py --optimize
```

### 自定义参数
```bash
# 指定时间范围和资金
python run_backtest.py \
  --symbol XAUUSD \
  --timeframe 1h \
  --start 2025-01-01 \
  --end 2026-03-09 \
  --capital 50000 \
  --download
```

## 📊 内置策略

### 1. 双均线策略 (MA)
- 快慢均线金叉买入，死叉卖出
- 参数：`ma_fast`, `ma_slow`, `stop_loss_pct`, `take_profit_pct`

### 2. 布林带策略 (Bollinger)
- 触及下轨买入，中轨止盈
- 参数：`period`, `std_dev`, `stop_loss_pct`, `take_profit_pct`

### 3. RSI 策略
- 超卖反弹买入，超买卖出
- 参数：`period`, `oversold`, `overbought`, `stop_loss_pct`, `take_profit_pct`

## 📁 项目结构

```
trading-backtest/
├── src/                        # 源代码
│   ├── __init__.py
│   ├── data_manager.py         # 数据管理
│   ├── backtest_engine.py      # 回测引擎
│   ├── performance.py          # 性能分析
│   ├── optimizer.py            # 参数优化
│   └── visualization.py        # 可视化
├── strategies/                 # 交易策略
│   ├── __init__.py
│   ├── ma_strategy.py          # 均线策略
│   ├── bollinger_strategy.py   # 布林带策略
│   └── rsi_strategy.py         # RSI 策略
├── data/                       # 数据目录
│   ├── *.csv                   # CSV 数据文件
│   └── trading_data.db         # SQLite 数据库
├── docs/                       # 文档和图表
│   └── figures/                # 可视化图表
├── tests/                      # 测试
├── requirements.txt            # 依赖
├── run_backtest.py             # 主运行脚本
└── README.md                   # 说明文档
```

## 🔧 高级用法

### 自定义策略
在 `strategies/` 目录创建新策略文件：

```python
from backtest_engine import OrderSide

class MyStrategy:
    def __init__(self, param1=10, param2=20):
        self.param1 = param1
        self.param2 = param2
    
    def execute(self, bar, engine):
        # 实现你的策略逻辑
        if buy_signal:
            engine.open_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
                side=OrderSide.BUY,
            )
        elif sell_signal:
            engine.close_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
            )

def my_strategy(bar, engine, params=None):
    if params is None:
        params = {}
    strategy = MyStrategy(
        param1=params.get('param1', 10),
        param2=params.get('param2', 20),
    )
    strategy.execute(bar, engine)
```

### 编程方式使用
```python
from src.data_manager import DataManager
from src.backtest_engine import BacktestEngine, BacktestConfig
from src.performance import PerformanceAnalyzer
from src.visualization import BacktestVisualizer
from strategies.ma_strategy import ma_strategy

# 加载数据
dm = DataManager()
data = dm.load_from_csv('XAUUSD', '1h')

# 配置回测
config = BacktestConfig(initial_capital=10000)
engine = BacktestEngine(config)
engine.load_data(data, 'XAUUSD')

# 运行回测
results = engine.run(ma_strategy)

# 性能分析
analyzer = PerformanceAnalyzer()
metrics = analyzer.analyze(results['trades'], results['equity_curve'])
analyzer.print_report(metrics)

# 可视化
visualizer = BacktestVisualizer(results)
visualizer.generate_all_plots()
```

## 📈 输出示例

### 性能报告
```
======================================================================
                         性能分析报告
======================================================================

【基础统计】
  总交易次数：           156
  盈利次数：              89 ( 57.1%)
  亏损次数：              67 ( 42.9%)

【盈亏分析】
  总盈亏：         $  3,245.67
  平均盈亏：       $     20.81
  盈利因子：             1.85
  盈亏比：               1.42

【风险指标】
  最大回撤：       $   -856.32 ( -8.56%)
  最大连续亏损：           5 次

【统计指标】
  夏普比率：             1.23
  索提诺比率：           1.67
  卡尔玛比率：           0.89

【资金曲线】
  初始资金：       $ 10,000.00
  最终权益：       $ 13,245.67
  总收益：         $  3,245.67 ( 32.46%)
  年化收益：           28.34%
======================================================================
```

## ⚠️ 风险提示

1. **回测≠实盘**：历史表现不代表未来收益
2. **过拟合风险**：避免过度优化参数
3. **滑点影响**：实盘滑点可能大于回测假设
4. **资金管理**：建议单笔风险不超过 2%
5. **市场变化**：策略可能在不同市场环境失效

## 📝 待办事项

- [ ] 支持 MT5 API 数据源
- [ ] 添加更多技术指标
- [ ] 机器学习策略集成
- [ ] 实时交易接口
- [ ] 多品种组合回测
- [ ] 风险价值 (VaR) 计算
- [ ] 蒙特卡洛模拟

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

## 📄 许可证

MIT License

## 👤 作者

MOSS - AI 合伙人 / Subagent 指挥官

---

**祝交易顺利！📈**
