# 交易回测系统使用指南

## 📖 目录

1. [快速开始](#快速开始)
2. [数据管理](#数据管理)
3. [策略开发](#策略开发)
4. [回测运行](#回测运行)
5. [性能分析](#性能分析)
6. [参数优化](#参数优化)
7. [常见问题](#常见问题)

---

## 快速开始

### 5 分钟上手

```bash
# 1. 进入项目目录
cd /Users/chenggl/workspace/trading-backtest

# 2. 下载数据并运行回测
python run_backtest.py --download

# 3. 查看结果
# - 终端显示性能报告
# - docs/figures/ 目录查看可视化图表
```

### 命令行参数

```bash
python run_backtest.py \
  --symbol XAUUSD \          # 交易对：XAUUSD, EURUSD, GBPUSD 等
  --timeframe 1h \           # 周期：1m, 5m, 15m, 1h, 1d
  --start 2025-01-01 \       # 开始日期
  --end 2026-03-09 \         # 结束日期
  --strategy ma \            # 策略：ma, bollinger, rsi
  --capital 10000 \          # 初始资金
  --download \               # 下载新数据
  --optimize \               # 参数优化
  --no-visualize             # 不生成图表
```

---

## 数据管理

### 下载数据

```python
from src.data_manager import DataManager

dm = DataManager()

# 下载黄金 1 小时数据
data = dm.download_yfinance(
    symbol='XAUUSD',
    start_date='2025-01-01',
    end_date='2026-03-09',
    timeframe='1h'
)

# 下载多周期数据
data_dict = dm.download_and_save(
    symbol='XAUUSD',
    start_date='2025-01-01',
    end_date='2026-03-09',
    timeframes=['1m', '5m', '15m', '1h'],
    save_csv=True,
    save_db=True,
)
```

### 支持的交易对

```python
FOREX_PAIRS = {
    'EURUSD': 'EURUSD=X',
    'GBPUSD': 'GBPUSD=X',
    'USDJPY': 'USDJPY=X',
    'USDCHF': 'USDCHF=X',
    'AUDUSD': 'AUDUSD=X',
    'USDCAD': 'USDCAD=X',
    'NZDUSD': 'NZDUSD=X',
    'XAUUSD': 'GC=F',  # 黄金
    'XAGUSD': 'SI=F',  # 白银
}
```

### 数据清洗

```python
# 自动清洗
cleaned_data = dm.clean_data(raw_data)

# 清洗内容：
# - 删除空值
# - 验证 OHLC 逻辑
# - 删除负价格
# - 删除重复时间戳
# - 按时间排序
```

### 重采样 K 线

```python
# 从 1 分钟生成 1 小时 K 线
hourly_data = dm.resample_kline(minute_data, '1h')

# 支持周期：1m, 5m, 15m, 30m, 1h, 1d, 1w, 1M
```

---

## 策略开发

### 策略模板

```python
from backtest_engine import OrderSide

class MyStrategy:
    def __init__(self, param1=10, param2=20):
        self.param1 = param1
        self.param2 = param2
    
    def execute(self, bar, engine):
        """
        策略执行逻辑
        
        Args:
            bar: 当前 K 线 (pd.Series)
            engine: 回测引擎实例
        """
        # 1. 获取历史数据
        current_idx = engine.data[
            engine.data['timestamp'] == bar['timestamp']
        ].index[0]
        
        hist = engine.data.iloc[:current_idx+1]
        
        # 2. 计算指标
        # ... 你的指标计算 ...
        
        # 3. 生成信号
        if buy_signal:
            # 4. 开仓
            if engine.symbol not in engine.positions:
                engine.open_position(
                    timestamp=bar['timestamp'],
                    price=bar['close'],
                    side=OrderSide.BUY,
                    stop_loss=stop_loss_price,
                    take_profit=take_profit_price,
                )
        
        elif sell_signal:
            # 5. 平仓
            if engine.symbol in engine.positions:
                engine.close_position(
                    timestamp=bar['timestamp'],
                    price=bar['close'],
                    exit_reason='SIGNAL',
                )

# 便捷函数（用于回测）
def my_strategy(bar, engine, params=None):
    if params is None:
        params = {}
    strategy = MyStrategy(
        param1=params.get('param1', 10),
        param2=params.get('param2', 20),
    )
    strategy.execute(bar, engine)
```

### 可用数据

```python
# bar 对象（当前 K 线）
bar['timestamp']   # 时间戳
bar['open']        # 开盘价
bar['high']        # 最高价
bar['low']         # 最低价
bar['close']       # 收盘价
bar['volume']      # 成交量

# engine 对象
engine.data                  # 完整历史数据
engine.symbol                # 交易对
engine.positions             # 当前持仓
engine.capital               # 当前资金
engine.available_capital     # 可用资金
```

### 常用技术指标

```python
# 移动平均线
ma = hist['close'].rolling(period).mean()

# EMA
ema = hist['close'].ewm(span=period).mean()

# RSI
delta = hist['close'].diff()
gain = (delta.where(delta > 0, 0)).rolling(period).mean()
loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
rs = gain / loss
rsi = 100 - (100 / (1 + rs))

# 布林带
middle = hist['close'].rolling(period).mean()
std = hist['close'].rolling(period).std()
upper = middle + std_dev * std
lower = middle - std_dev * std

# MACD
ema12 = hist['close'].ewm(span=12).mean()
ema26 = hist['close'].ewm(span=26).mean()
macd = ema12 - ema26
signal = macd.rolling(9).mean()

# ATR (波动率)
high_low = hist['high'] - hist['low']
high_close = np.abs(hist['high'] - hist['close'].shift())
low_close = np.abs(hist['low'] - hist['close'].shift())
ranges = pd.concat([high_low, high_close, low_close], axis=1)
atr = np.max(ranges, axis=1).rolling(period).mean()
```

---

## 回测运行

### 编程方式

```python
from src.backtest_engine import BacktestEngine, BacktestConfig
from src.data_manager import DataManager
from strategies.ma_strategy import ma_strategy

# 1. 加载数据
dm = DataManager()
data = dm.load_from_csv('XAUUSD', '1h')

# 2. 配置引擎
config = BacktestConfig(
    initial_capital=10000,
    commission_rate=0.0001,
    spread=0.0003,
    slippage=0.0001,
    risk_per_trade=0.02,
)

engine = BacktestEngine(config)
engine.load_data(data, 'XAUUSD')

# 3. 运行回测
results = engine.run(ma_strategy)

# 4. 查看结果
print(f"总收益：${results['total_return']:,.2f}")
print(f"收益率：{results['total_return_pct']:.2f}%")
print(f"最大回撤：{results['max_drawdown_pct']:.2f}%")
```

### 配置选项

```python
BacktestConfig(
    initial_capital=10000,      # 初始资金
    commission_rate=0.0001,     # 手续费率（万分之一）
    spread=0.0003,              # 点差（3 pips）
    slippage=0.0001,            # 滑点（1 pip）
    swap_long=0.0,              # 多头隔夜利息
    swap_short=0.0,             # 空头隔夜利息
    margin_requirement=0.01,    # 保证金要求（1%）
    max_leverage=100.0,         # 最大杠杆
    max_position_size=1.0,      # 最大单笔持仓（手数）
    max_total_exposure=5.0,     # 最大总敞口（手数）
    risk_per_trade=0.02,        # 每笔风险（2%）
    point_value=1.0,            # 每点价值
)
```

---

## 性能分析

### 运行分析

```python
from src.performance import PerformanceAnalyzer

analyzer = PerformanceAnalyzer(initial_capital=10000)
metrics = analyzer.analyze(trades, equity_curve)

# 打印报告
analyzer.print_report(metrics)

# 获取摘要
summary = analyzer.generate_summary(metrics)
```

### 关键指标

| 指标 | 说明 | 优秀标准 |
|------|------|----------|
| 胜率 | 盈利交易占比 | >50% |
| 盈亏比 | 平均盈利/平均亏损 | >1.5 |
| 盈利因子 | 总盈利/总亏损 | >1.5 |
| 夏普比率 | 风险调整后收益 | >1.0 |
| 最大回撤 | 最大资金下跌 | <20% |
| 卡尔玛比率 | 收益/最大回撤 | >1.0 |

### 连续亏损分析

```python
# 重要风险提示
max_consecutive_losses = metrics.max_consecutive_losses
print(f"最大连续亏损：{max_consecutive_losses} 次")

# 建议：确保资金能承受连续亏损
required_capital = max_consecutive_losses * avg_loss * 2
```

---

## 参数优化

### 网格搜索

```python
from src.optimizer import ParameterOptimizer

optimizer = ParameterOptimizer(
    BacktestEngine,
    data,
    'XAUUSD',
    initial_capital=10000,
    n_jobs=4  # 并行数
)

# 参数网格
param_grid = {
    'ma_fast': [5, 10, 20, 30],
    'ma_slow': [50, 100, 200],
    'stop_loss_pct': [0.01, 0.02, 0.03],
    'take_profit_pct': [0.02, 0.03, 0.04],
}

# 运行优化
results_df = optimizer.grid_search(
    strategy_func=ma_strategy,
    param_grid=param_grid,
    verbose=True
)

# 查看最佳参数
print(results_df.head(5))
```

### 敏感性分析

```python
# 分析参数敏感性
sensitivity = optimizer.analyze_sensitivity(
    results_df,
    target_param='ma_fast',
    baseline_value=10
)

print(f"敏感性：{sensitivity['sensitivity']:.4f}")
print(f"稳健性：{sensitivity['robustness']:.4f}")
```

### 过拟合检测

```python
overfitting = optimizer.detect_overfitting(results_df)

print(f"过拟合评分：{overfitting['overfitting_score']:.2f}")
print(f"风险等级：{overfitting['overfitting_risk']}")

# 建议
for rec in overfitting['recommendations']:
    print(rec)
```

### 前进分析

```python
# Walk-Forward 分析
wfa_results = optimizer.walk_forward_analysis(
    strategy_func=ma_strategy,
    params={'ma_fast': 10, 'ma_slow': 50},
    train_window=252,   # 训练窗口（交易日）
    test_window=63,     # 测试窗口
    step=21,            # 滚动步长
)

print(wfa_results)
```

---

## 可视化

### 生成图表

```python
from src.visualization import BacktestVisualizer

visualizer = BacktestVisualizer(results)

# 生成所有图表
visualizer.generate_all_plots()

# 或单独生成
visualizer.plot_equity_curve()        # 资金曲线
visualizer.plot_drawdown_distribution()  # 回撤分布
visualizer.plot_trade_distribution()     # 交易分布
visualizer.plot_monthly_heatmap()        # 月度热力图
visualizer.plot_win_rate_analysis()      # 胜率分析
```

### 图表说明

1. **资金曲线** - 展示权益增长过程
2. **回撤曲线** - 展示风险暴露
3. **交易分布** - 盈亏分布直方图
4. **月度热力图** - 月度收益 heatmap
5. **胜率分析** - 盈亏对比
6. **连续分析** - 连续盈亏序列

---

## 常见问题

### Q1: 数据下载失败？

```bash
# 检查网络
ping yahoo.com

# 使用代理
export HTTP_PROXY=http://proxy:port
export HTTPS_PROXY=http://proxy:port

# 或使用本地缓存数据
python run_backtest.py  # 不加 --download
```

### Q2: 回测结果为空？

```python
# 检查数据
print(len(data))  # 确保有数据

# 检查策略逻辑
# 确保策略在数据范围内产生信号
```

### Q3: 参数优化太慢？

```python
# 减少参数组合
param_grid = {
    'ma_fast': [10, 20],  # 减少选项
    'ma_slow': [50, 100],
}

# 增加并行数
optimizer = ParameterOptimizer(..., n_jobs=8)

# 使用更少数据测试
data = data.iloc[:1000]  # 先用部分数据
```

### Q4: 如何避免过拟合？

1. 减少参数数量
2. 扩大参数搜索范围
3. 进行样本外测试
4. 使用前进分析验证
5. 选择稳健性高的参数

### Q5: 实盘注意事项？

⚠️ **回测≠实盘**

1. 实盘滑点可能更大
2. 流动性影响执行
3. 心理因素影响决策
4. 建议先用模拟盘测试
5. 从小资金开始

---

## 下一步

- [ ] 学习策略开发
- [ ] 回测自己的策略
- [ ] 参数优化
- [ ] 模拟盘测试
- [ ] 实盘部署

**祝交易顺利！📈**
