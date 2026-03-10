"""
回测引擎核心模块
- 策略信号模拟
- 订单执行模拟（考虑点差/滑点）
- 仓位管理
- P&L 计算
"""

import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
import copy


class OrderType(Enum):
    """订单类型"""
    MARKET = 'market'
    LIMIT = 'limit'
    STOP = 'stop'


class OrderSide(Enum):
    """订单方向"""
    BUY = 'buy'
    SELL = 'sell'


class PositionSide(Enum):
    """持仓方向"""
    LONG = 'long'
    SHORT = 'short'
    FLAT = 'flat'


@dataclass
class Order:
    """订单数据类"""
    id: str
    timestamp: datetime
    symbol: str
    side: OrderSide
    type: OrderType
    size: float  # 交易手数
    price: float  # 入场价格
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    filled: bool = False
    fill_price: Optional[float] = None
    fill_timestamp: Optional[datetime] = None
    commission: float = 0.0
    swap: float = 0.0
    
    def __post_init__(self):
        if isinstance(self.side, str):
            self.side = OrderSide(self.side)
        if isinstance(self.type, str):
            self.type = OrderType(self.type)


@dataclass
class Position:
    """持仓数据类"""
    symbol: str
    side: PositionSide
    size: float
    entry_price: float
    entry_time: datetime
    current_price: float
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    commission: float = 0.0
    swap: float = 0.0
    
    def update_pnl(self, current_price: float, point_value: float = 1.0):
        """更新未实现盈亏"""
        self.current_price = current_price
        if self.side == PositionSide.LONG:
            self.unrealized_pnl = (current_price - self.entry_price) * self.size * point_value
        else:
            self.unrealized_pnl = (self.entry_price - current_price) * self.size * point_value
        
        self.unrealized_pnl -= self.commission + self.swap
    
    def close(self, exit_price: float, point_value: float = 1.0) -> float:
        """平仓并返回实现盈亏"""
        if self.side == PositionSide.LONG:
            self.realized_pnl = (exit_price - self.entry_price) * self.size * point_value
        else:
            self.realized_pnl = (self.entry_price - exit_price) * self.size * point_value
        
        self.realized_pnl -= self.commission + self.swap
        return self.realized_pnl


@dataclass
class Trade:
    """交易记录数据类"""
    id: str
    symbol: str
    side: str
    entry_time: datetime
    entry_price: float
    exit_time: datetime
    exit_price: float
    size: float
    pnl: float
    pnl_percent: float
    commission: float
    swap: float
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    exit_reason: str = ''  # 'TP', 'SL', 'SIGNAL', 'STOP'
    bars_held: int = 0
    max_profit: float = 0.0
    max_loss: float = 0.0


@dataclass
class BacktestConfig:
    """回测配置"""
    initial_capital: float = 10000.0
    commission_rate: float = 0.0001  # 万分之一
    spread: float = 0.0003  # 点差（默认 3 pips）
    slippage: float = 0.0001  # 滑点（默认 1 pip）
    swap_long: float = 0.0  # 多头隔夜利息
    swap_short: float = 0.0  # 空头隔夜利息
    margin_requirement: float = 0.01  # 保证金要求（1%）
    max_leverage: float = 100.0  # 最大杠杆
    max_position_size: float = 1.0  # 最大单笔持仓（手数）
    max_total_exposure: float = 5.0  # 最大总敞口（手数）
    risk_per_trade: float = 0.02  # 每笔交易风险（2%）
    point_value: float = 1.0  # 每点价值


class BacktestEngine:
    """回测引擎"""
    
    def __init__(self, config: Optional[BacktestConfig] = None):
        """
        初始化回测引擎
        
        Args:
            config: 回测配置
        """
        self.config = config or BacktestConfig()
        self.capital = self.config.initial_capital
        self.available_capital = self.config.initial_capital
        self.positions: Dict[str, Position] = {}
        self.orders: List[Order] = []
        self.trades: List[Trade] = []
        self.equity_curve: List[Dict] = []
        self.current_bar = 0
        self.data: Optional[pd.DataFrame] = None
        self.symbol = ''
        
        # 统计
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
    
    def load_data(self, data: pd.DataFrame, symbol: str):
        """
        加载回测数据
        
        Args:
            data: OHLCV 数据 DataFrame
            symbol: 交易对符号
        """
        self.data = data.copy()
        self.data['timestamp'] = pd.to_datetime(self.data['timestamp'])
        self.data = self.data.sort_values('timestamp').reset_index(drop=True)
        self.symbol = symbol
        print(f"加载数据：{symbol}, {len(self.data)} 条 K 线")
    
    def _generate_order_id(self) -> str:
        """生成订单 ID"""
        return f"ORD_{self.current_bar}_{len(self.orders)}"
    
    def _generate_trade_id(self) -> str:
        """生成交易 ID"""
        return f"TRD_{len(self.trades)}"
    
    def _calculate_position_size(self, signal_strength: float = 1.0) -> float:
        """
        计算仓位大小
        
        Args:
            signal_strength: 信号强度（0-1）
        
        Returns:
            仓位大小（手数）
        """
        # 基于风险的仓位计算
        risk_amount = self.capital * self.config.risk_per_trade
        size = risk_amount / (self.config.point_value * 100)  # 简化计算
        
        # 应用限制
        size = min(size, self.config.max_position_size)
        size = size * signal_strength
        size = max(size, 0.01)  # 最小 0.01 手
        
        return round(size, 2)
    
    def _apply_spread_and_slippage(self, price: float, side: OrderSide) -> float:
        """
        应用点差和滑点
        
        Args:
            price: 原始价格
            side: 订单方向
        
        Returns:
            实际执行价格
        """
        if side == OrderSide.BUY:
            # 买入：价格 + 点差 + 滑点
            execution_price = price + self.config.spread + self.config.slippage
        else:
            # 卖出：价格 - 点差 - 滑点
            execution_price = price - self.config.spread - self.config.slippage
        
        return execution_price
    
    def _calculate_commission(self, size: float, price: float) -> float:
        """计算手续费"""
        notional = size * 100000 * price  # 标准手 100000 单位
        return notional * self.config.commission_rate
    
    def _calculate_swap(self, size: float, side: PositionSide, bars: int = 1) -> float:
        """计算隔夜利息"""
        if side == PositionSide.LONG:
            swap_rate = self.config.swap_long
        else:
            swap_rate = self.config.swap_short
        
        return size * 100000 * swap_rate * bars
    
    def open_position(self, timestamp: datetime, price: float, side: OrderSide,
                     size: Optional[float] = None, stop_loss: Optional[float] = None,
                     take_profit: Optional[float] = None, signal_strength: float = 1.0):
        """
        开仓
        
        Args:
            timestamp: 时间戳
            price: 价格
            side: 方向
            size: 仓位大小（可选，自动计算）
            stop_loss: 止损价格
            take_profit: 止盈价格
            signal_strength: 信号强度
        """
        # 检查是否已有持仓
        if self.symbol in self.positions:
            print(f"警告：{self.symbol} 已有持仓，无法开新仓")
            return
        
        # 计算仓位
        if size is None:
            size = self._calculate_position_size(signal_strength)
        
        # 应用点差滑点
        exec_price = self._apply_spread_and_slippage(price, side)
        
        # 计算手续费
        commission = self._calculate_commission(size, exec_price)
        
        # 检查资金
        required_margin = size * 100000 * exec_price * self.config.margin_requirement
        if required_margin > self.available_capital:
            print(f"资金不足，无法开仓")
            return
        
        # 创建持仓
        pos_side = PositionSide.LONG if side == OrderSide.BUY else PositionSide.SHORT
        position = Position(
            symbol=self.symbol,
            side=pos_side,
            size=size,
            entry_price=exec_price,
            entry_time=timestamp,
            current_price=exec_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            commission=commission,
        )
        
        self.positions[self.symbol] = position
        self.available_capital -= required_margin + commission
        
        # 记录订单
        order = Order(
            id=self._generate_order_id(),
            timestamp=timestamp,
            symbol=self.symbol,
            side=side,
            type=OrderType.MARKET,
            size=size,
            price=price,
            fill_price=exec_price,
            fill_timestamp=timestamp,
            filled=True,
            commission=commission,
            stop_loss=stop_loss,
            take_profit=take_profit,
        )
        self.orders.append(order)
    
    def close_position(self, timestamp: datetime, price: float, exit_reason: str = 'SIGNAL'):
        """
        平仓
        
        Args:
            timestamp: 时间戳
            price: 价格
            exit_reason: 平仓原因
        """
        if self.symbol not in self.positions:
            return
        
        position = self.positions[self.symbol]
        
        # 应用点差滑点
        side = OrderSide.SELL if position.side == PositionSide.LONG else OrderSide.BUY
        exec_price = self._apply_spread_and_slippage(price, side)
        
        # 计算盈亏
        pnl = position.close(exec_price, self.config.point_value)
        
        # 计算持有 K 线数
        bars_held = self.current_bar - self.data[self.data['timestamp'] == position.entry_time].index[0] \
            if position.entry_time in self.data['timestamp'].values else 0
        
        # 计算最大盈利/亏损（简化）
        max_profit = max(0, pnl)
        max_loss = min(0, pnl)
        
        # 创建交易记录
        trade = Trade(
            id=self._generate_trade_id(),
            symbol=self.symbol,
            side=position.side.value,
            entry_time=position.entry_time,
            entry_price=position.entry_price,
            exit_time=timestamp,
            exit_price=exec_price,
            size=position.size,
            pnl=pnl,
            pnl_percent=pnl / self.capital * 100,
            commission=position.commission,
            swap=position.swap,
            stop_loss=position.stop_loss,
            take_profit=position.take_profit,
            exit_reason=exit_reason,
            bars_held=bars_held,
            max_profit=max_profit,
            max_loss=max_loss,
        )
        self.trades.append(trade)
        
        # 更新统计
        self.total_trades += 1
        if pnl > 0:
            self.winning_trades += 1
        else:
            self.losing_trades += 1
        
        # 更新资金
        self.capital += pnl
        self.available_capital += pnl + position.size * 100000 * position.entry_price * self.config.margin_requirement
        
        # 移除持仓
        del self.positions[self.symbol]
    
    def check_stop_loss_take_profit(self, current_bar: pd.Series):
        """检查止损止盈"""
        if self.symbol not in self.positions:
            return
        
        position = self.positions[self.symbol]
        high = current_bar['high']
        low = current_bar['low']
        timestamp = current_bar['timestamp']
        
        # 检查止损
        if position.stop_loss:
            if position.side == PositionSide.LONG and low <= position.stop_loss:
                self.close_position(timestamp, position.stop_loss, 'SL')
                return
            elif position.side == PositionSide.SHORT and high >= position.stop_loss:
                self.close_position(timestamp, position.stop_loss, 'SL')
                return
        
        # 检查止盈
        if position.take_profit:
            if position.side == PositionSide.LONG and high >= position.take_profit:
                self.close_position(timestamp, position.take_profit, 'TP')
                return
            elif position.side == PositionSide.SHORT and low <= position.take_profit:
                self.close_position(timestamp, position.take_profit, 'TP')
                return
    
    def update_position_pnl(self, current_bar: pd.Series):
        """更新持仓盈亏"""
        if self.symbol not in self.positions:
            return
        
        position = self.positions[self.symbol]
        close_price = current_bar['close']
        position.update_pnl(close_price, self.config.point_value)
    
    def record_equity(self, timestamp: datetime):
        """记录权益曲线"""
        total_unrealized_pnl = sum(pos.unrealized_pnl for pos in self.positions.values())
        total_equity = self.capital + total_unrealized_pnl
        
        self.equity_curve.append({
            'timestamp': timestamp,
            'equity': total_equity,
            'capital': self.capital,
            'unrealized_pnl': total_unrealized_pnl,
            'positions': len(self.positions),
        })
    
    def run(self, strategy: Callable) -> Dict:
        """
        运行回测
        
        Args:
            strategy: 策略函数，签名：strategy(bar, engine) -> None
        
        Returns:
            回测结果字典
        """
        if self.data is None:
            raise ValueError("请先加载数据")
        
        print(f"\n开始回测...")
        print(f"初始资金：${self.config.initial_capital:,.2f}")
        print(f"数据范围：{self.data['timestamp'].min()} 至 {self.data['timestamp'].max()}")
        print(f"K 线数量：{len(self.data)}\n")
        
        # 重置状态
        self.capital = self.config.initial_capital
        self.available_capital = self.config.initial_capital
        self.positions = {}
        self.trades = []
        self.orders = []
        self.equity_curve = []
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        
        # 遍历 K 线
        for idx, bar in self.data.iterrows():
            self.current_bar = idx
            
            # 检查止损止盈
            self.check_stop_loss_take_profit(bar)
            
            # 执行策略
            try:
                strategy(bar, self)
            except Exception as e:
                print(f"策略执行错误 at {bar['timestamp']}: {e}")
            
            # 更新持仓盈亏
            self.update_position_pnl(bar)
            
            # 记录权益
            self.record_equity(bar['timestamp'])
        
        # 平仓所有剩余持仓
        if self.positions:
            last_bar = self.data.iloc[-1]
            for symbol in list(self.positions.keys()):
                self.close_position(last_bar['timestamp'], last_bar['close'], 'END')
        
        print(f"\n回测完成！")
        return self.get_results()
    
    def get_results(self) -> Dict:
        """获取回测结果"""
        if not self.equity_curve:
            return {}
        
        equity_df = pd.DataFrame(self.equity_curve)
        
        # 计算最终权益
        final_equity = equity_df['equity'].iloc[-1]
        total_return = final_equity - self.config.initial_capital
        total_return_pct = (final_equity / self.config.initial_capital - 1) * 100
        
        # 计算胜率
        win_rate = self.winning_trades / self.total_trades * 100 if self.total_trades > 0 else 0
        
        # 计算平均盈亏
        avg_win = np.mean([t.pnl for t in self.trades if t.pnl > 0]) if self.winning_trades > 0 else 0
        avg_loss = np.mean([t.pnl for t in self.trades if t.pnl < 0]) if self.losing_trades > 0 else 0
        
        # 盈亏比
        profit_factor = abs(avg_win / avg_loss) if avg_loss != 0 else 0
        
        # 最大回撤
        equity_df['peak'] = equity_df['equity'].cummax()
        equity_df['drawdown'] = equity_df['equity'] - equity_df['peak']
        equity_df['drawdown_pct'] = equity_df['drawdown'] / equity_df['peak'] * 100
        max_drawdown = equity_df['drawdown'].min()
        max_drawdown_pct = equity_df['drawdown_pct'].min()
        
        results = {
            'initial_capital': self.config.initial_capital,
            'final_equity': final_equity,
            'total_return': total_return,
            'total_return_pct': total_return_pct,
            'total_trades': self.total_trades,
            'winning_trades': self.winning_trades,
            'losing_trades': self.losing_trades,
            'win_rate': win_rate,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'profit_factor': profit_factor,
            'max_drawdown': max_drawdown,
            'max_drawdown_pct': max_drawdown_pct,
            'trades': self.trades,
            'equity_curve': equity_df,
            'orders': self.orders,
        }
        
        return results
    
    def print_results(self, results: Optional[Dict] = None):
        """打印回测结果"""
        if results is None:
            results = self.get_results()
        
        if not results:
            print("无回测结果")
            return
        
        print("\n" + "="*60)
        print("回测结果")
        print("="*60)
        print(f"初始资金：     ${results['initial_capital']:>12,.2f}")
        print(f"最终权益：     ${results['final_equity']:>12,.2f}")
        print(f"总收益：       ${results['total_return']:>12,.2f} ({results['total_return_pct']:>6.2f}%)")
        print("-"*60)
        print(f"总交易次数：   {results['total_trades']:>12}")
        print(f"盈利次数：     {results['winning_trades']:>12}")
        print(f"亏损次数：     {results['losing_trades']:>12}")
        print(f"胜率：         {results['win_rate']:>11.2f}%")
        print("-"*60)
        print(f"平均盈利：     ${results['avg_win']:>12,.2f}")
        print(f"平均亏损：     ${results['avg_loss']:>12,.2f}")
        print(f"盈亏比：       {results['profit_factor']:>12.2f}")
        print("-"*60)
        print(f"最大回撤：     ${results['max_drawdown']:>12,.2f} ({results['max_drawdown_pct']:>6.2f}%)")
        print("="*60 + "\n")


# 示例策略
def moving_average_strategy(bar: pd.Series, engine: BacktestEngine):
    """简单双均线策略示例"""
    if engine.data is None:
        return
    
    # 获取历史数据
    current_idx = engine.data[engine.data['timestamp'] == bar['timestamp']].index[0]
    
    if current_idx < 50:  # 等待足够数据
        return
    
    hist = engine.data.iloc[:current_idx+1]
    
    # 计算均线
    ma_fast = hist['close'].rolling(10).mean().iloc[-1]
    ma_slow = hist['close'].rolling(50).mean().iloc[-1]
    ma_fast_prev = hist['close'].rolling(10).mean().iloc[-2]
    ma_slow_prev = hist['close'].rolling(50).mean().iloc[-2]
    
    # 金叉买入
    if ma_fast_prev <= ma_slow_prev and ma_fast > ma_slow:
        if engine.symbol not in engine.positions:
            stop_loss = bar['close'] * 0.99
            take_profit = bar['close'] * 1.02
            engine.open_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
                side=OrderSide.BUY,
                stop_loss=stop_loss,
                take_profit=take_profit,
            )
    
    # 死叉卖出
    elif ma_fast_prev >= ma_slow_prev and ma_fast < ma_slow:
        if engine.symbol in engine.positions:
            engine.close_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
                exit_reason='SIGNAL',
            )


if __name__ == '__main__':
    # 测试回测引擎
    from data_manager import DataManager
    
    dm = DataManager()
    data = dm.load_from_csv('XAUUSD', '1h')
    
    if data.empty:
        print("未找到数据，请先下载")
    else:
        engine = BacktestEngine()
        engine.load_data(data, 'XAUUSD')
        results = engine.run(moving_average_strategy)
        engine.print_results(results)
