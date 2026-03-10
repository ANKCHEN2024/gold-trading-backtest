"""
高级优化策略 - 整合 6 大优化模块

整合：
1. 多时间框架确认
2. 动态仓位管理
3. 智能止盈策略
4. 多策略组合
5. 机器学习增强
6. 市场状态识别

目标性能：
- 胜率：≥70%
- 盈亏比：≥3:1
- 夏普比率：>2.0
- 最大回撤：<5%
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass

# 导入优化模块
from module1_multi_timeframe import MultiTimeframeAnalyzer, TimeFrame
from module2_dynamic_position import DynamicPositionSizer, PositionSizeConfig, MarketState as PosMarketState
from module3_smart_exit import SmartExitManager, SmartExitConfig
from module4_multi_strategy import MultiStrategyPortfolio, StrategyConfig
from module5_ml_enhancement import MLEnhancedSignalFilter, MLConfig, FeatureSet
from module6_market_state import MarketStateAnalyzer, MarketStateConfig


@dataclass
class AdvancedStrategyConfig:
    """高级策略配置"""
    # 基础配置
    initial_capital: float = 100000.0
    risk_per_trade: float = 0.01
    
    # 模块开关
    use_multi_timeframe: bool = True
    use_dynamic_position: bool = True
    use_smart_exit: bool = True
    use_multi_strategy: bool = True
    use_ml_filter: bool = True
    use_market_state: bool = True


class AdvancedOptimizedStrategy:
    """高级优化策略主类"""
    
    def __init__(self, config: AdvancedStrategyConfig = None):
        """
        初始化策略
        
        Args:
            config: 策略配置
        """
        self.config = config or AdvancedStrategyConfig()
        
        # 初始化各模块
        self.mt_analyzer = MultiTimeframeAnalyzer() if self.config.use_multi_timeframe else None
        self.position_sizer = DynamicPositionSizer() if self.config.use_dynamic_position else None
        self.exit_manager = SmartExitManager() if self.config.use_smart_exit else None
        self.strategy_portfolio = MultiStrategyPortfolio() if self.config.use_multi_strategy else None
        self.ml_filter = MLEnhancedSignalFilter() if self.config.use_ml_filter else None
        self.market_state_analyzer = MarketStateAnalyzer() if self.config.use_market_state else None
        
        # 状态跟踪
        self.current_position: Optional[Dict] = None
        self.position_id_counter = 0
        self.trade_history: List[Dict] = []
        
        # 绩效统计
        self.capital = self.config.initial_capital
        self.equity_curve: List[float] = [self.capital]
    
    def analyze_market(self, data: pd.DataFrame, 
                      multi_timeframe_data: Dict[str, pd.DataFrame] = None) -> Dict:
        """
        分析市场状态
        
        Args:
            data: 主周期数据
            multi_timeframe_data: 多周期数据
        
        Returns:
            市场分析结果
        """
        analysis = {
            'market_state': None,
            'mtf_analysis': None,
            'strategy_signals': None,
            'ml_quality': None
        }
        
        # 1. 市场状态分析
        if self.market_state_analyzer:
            analysis['market_state'] = self.market_state_analyzer.analyze(data)
        
        # 2. 多时间框架分析
        if self.mt_analyzer and multi_timeframe_data:
            analysis['mtf_analysis'] = self.mt_analyzer.analyze(multi_timeframe_data)
        
        # 3. 多策略信号
        if self.strategy_portfolio:
            # 简化指标数据
            indicator_data = self._calculate_indicators(data)
            analysis['strategy_signals'] = self.strategy_portfolio.generate_signals(
                data, indicator_data
            )
        
        # 4. ML 质量评估
        if self.ml_filter and analysis['market_state']:
            features = self.ml_filter.classifier.feature_engineer.extract_features(
                data, self._calculate_indicators(data), multi_timeframe_data
            )
            quality, confidence = self.ml_filter.classifier.predict(features)
            analysis['ml_quality'] = {'quality': quality, 'confidence': confidence}
        
        return analysis
    
    def _calculate_indicators(self, data: pd.DataFrame) -> Dict:
        """计算技术指标"""
        indicators = {}
        
        if len(data) < 50:
            return indicators
        
        close = data['close']
        
        # EMA
        indicators['ema_20'] = close.ewm(span=20, adjust=False).mean().iloc[-1]
        indicators['ema_50'] = close.ewm(span=50, adjust=False).mean().iloc[-1]
        indicators['ema_200'] = close.ewm(span=200, adjust=False).mean().iloc[-1]
        
        # RSI
        delta = close.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        indicators['rsi'] = (100 - (100 / (1 + rs))).iloc[-1]
        
        # MACD
        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        macd = ema12 - ema26
        signal = macd.ewm(span=9, adjust=False).mean()
        indicators['macd'] = macd.iloc[-1]
        indicators['macd_signal'] = signal.iloc[-1]
        indicators['macd_hist'] = (macd - signal).iloc[-1]
        
        # ATR
        high = data['high']
        low = data['low']
        tr = pd.concat([
            high - low,
            abs(high - close.shift(1)),
            abs(low - close.shift(1))
        ], axis=1).max(axis=1)
        indicators['atr'] = tr.rolling(14).mean().iloc[-1]
        
        # ADX（简化）
        indicators['adx'] = 25  # 默认值，实际应计算
        
        # 布林带
        sma = close.rolling(20).mean()
        std = close.rolling(20).std()
        indicators['bb_upper'] = (sma + 2 * std).iloc[-1]
        indicators['bb_lower'] = (sma - 2 * std).iloc[-1]
        
        return indicators
    
    def generate_signal(self, data: pd.DataFrame,
                       multi_timeframe_data: Dict[str, pd.DataFrame] = None) -> Dict:
        """
        生成交易信号
        
        Args:
            data: 主周期数据
            multi_timeframe_data: 多周期数据
        
        Returns:
            交易信号
        """
        # 市场分析
        analysis = self.analyze_market(data, multi_timeframe_data)
        
        signal = {
            'action': 'wait',
            'direction': 'neutral',
            'entry_price': None,
            'stop_loss': None,
            'take_profit': None,
            'position_size': 0,
            'confidence': 0.0,
            'reasons': []
        }
        
        # 检查市场状态
        market_state = analysis.get('market_state')
        if market_state and not market_state.is_tradable:
            signal['reasons'].append(f"市场质量低 ({market_state.quality_score:.2f})")
            return signal
        
        # 检查多时间框架
        mtf_analysis = analysis.get('mtf_analysis')
        if mtf_analysis:
            if mtf_analysis.entry_quality == 'poor':
                signal['reasons'].append("多时间框架质量差")
                return signal
            
            if mtf_analysis.allow_long:
                signal['direction'] = 'long'
                signal['reasons'].append(f"MTF 多头 (置信度：{mtf_analysis.confidence:.1%})")
            elif mtf_analysis.allow_short:
                signal['direction'] = 'short'
                signal['reasons'].append(f"MTF 空头 (置信度：{mtf_analysis.confidence:.1%})")
        
        # 多策略信号
        strategy_signals = analysis.get('strategy_signals')
        if strategy_signals and self.strategy_portfolio:
            combined = self.strategy_portfolio.get_combined_signal(
                strategy_signals, self.capital
            )
            if combined['direction'] != 'neutral':
                signal['direction'] = combined['direction']
                signal['entry_price'] = combined['entry_price']
                signal['stop_loss'] = combined['stop_loss']
                signal['take_profit'] = combined['take_profit']
                signal['confidence'] = combined['confidence']
                signal['reasons'].append(combined['reason'])
        
        # ML 过滤
        ml_quality = analysis.get('ml_quality')
        if ml_quality and self.ml_filter:
            if ml_quality['quality'].value == 'low':
                signal['action'] = 'skip'
                signal['reasons'].append(f"ML 质量低 ({ml_quality['confidence']:.1%})")
                return signal
            signal['reasons'].append(f"ML 质量：{ml_quality['quality'].value}")
        
        # 计算仓位
        if signal['direction'] != 'neutral' and self.position_sizer and market_state:
            current_price = data['close'].iloc[-1]
            atr = self._calculate_indicators(data).get('atr', current_price * 0.01)
            
            # 映射市场状态
            pos_market_state = self._map_market_state(market_state)
            
            position_info = self.position_sizer.calculate_position_size(
                self.capital,
                signal['entry_price'] or current_price,
                signal['stop_loss'] or (current_price * 0.99 if signal['direction'] == 'long' else current_price * 1.01),
                atr,
                pos_market_state
            )
            
            signal['position_size'] = position_info['position_size']
            signal['risk_percentage'] = position_info['risk_percentage']
        
        # 最终决策
        if signal['direction'] != 'neutral' and signal['confidence'] > 0.5:
            signal['action'] = signal['direction']
        
        return signal
    
    def _map_market_state(self, market_state) -> PosMarketState:
        """映射市场状态"""
        from module6_market_state import MarketRegime
        
        regime_map = {
            MarketRegime.STRONG_UPTREND: PosMarketState.STRONG_TREND,
            MarketRegime.WEAK_UPTREND: PosMarketState.WEAK_TREND,
            MarketRegime.STRONG_DOWNTREND: PosMarketState.STRONG_TREND,
            MarketRegime.WEAK_DOWNTREND: PosMarketState.WEAK_TREND,
            MarketRegime.RANGING: PosMarketState.RANGING,
            MarketRegime.TRANSITION: PosMarketState.WEAK_TREND
        }
        
        return regime_map.get(market_state.regime, PosMarketState.WEAK_TREND)
    
    def execute_signal(self, signal: Dict, data: pd.DataFrame) -> Optional[Dict]:
        """
        执行信号
        
        Args:
            signal: 交易信号
            data: 当前数据
        
        Returns:
            执行的订单
        """
        if signal['action'] not in ['long', 'short']:
            return None
        
        current_price = data['close'].iloc[-1]
        current_time = data.index[-1] if hasattr(data.index[-1], 'to_pydatetime') else datetime.now()
        
        # 入场价格
        entry_price = signal['entry_price'] or current_price
        
        # 止损
        atr = self._calculate_indicators(data).get('atr', current_price * 0.01)
        if signal['direction'] == 'long':
            stop_loss = signal['stop_loss'] or (entry_price - atr * 2)
        else:
            stop_loss = signal['stop_loss'] or (entry_price + atr * 2)
        
        # 创建持仓
        self.position_id_counter += 1
        position_id = f"pos_{self.position_id_counter}"
        
        risk_amount = self.capital * signal.get('risk_percentage', 0.01)
        
        if self.exit_manager:
            self.exit_manager.create_position(
                position_id=position_id,
                entry_price=entry_price,
                stop_loss=stop_loss,
                direction=signal['direction'],
                entry_time=current_time,
                risk_amount=risk_amount
            )
        
        self.current_position = {
            'position_id': position_id,
            'direction': signal['direction'],
            'entry_price': entry_price,
            'stop_loss': stop_loss,
            'take_profit': signal.get('take_profit'),
            'position_size': signal['position_size'],
            'entry_time': current_time,
            'entry_reasons': signal.get('reasons', [])
        }
        
        return self.current_position
    
    def manage_position(self, data: pd.DataFrame) -> List[Dict]:
        """
        管理现有持仓
        
        Args:
            data: 当前数据
        
        Returns:
            出场事件列表
        """
        if not self.current_position:
            return []
        
        exits = []
        current_price = data['close'].iloc[-1]
        current_time = data.index[-1] if hasattr(data.index[-1], 'to_pydatetime') else datetime.now()
        atr = self._calculate_indicators(data).get('atr', current_price * 0.01)
        
        # 更新 ATR
        if self.exit_manager:
            self.exit_manager.add_atr_reading(atr)
        
        # 检查出场
        if self.exit_manager:
            position_exits = self.exit_manager.check_exits(
                position_id=self.current_position['position_id'],
                current_price=current_price,
                current_time=current_time,
                current_atr=atr,
                bar_index=0  # 简化
            )
            
            for exit_event in position_exits:
                exit_event['position_id'] = self.current_position['position_id']
                exits.append(exit_event)
        
        # 处理出场
        for exit_event in exits:
            self._process_exit(exit_event, current_price)
        
        return exits
    
    def _process_exit(self, exit_event: Dict, current_price: float):
        """处理出场事件"""
        if not self.current_position:
            return
        
        pos = self.current_position
        
        # 计算盈亏
        if pos['direction'] == 'long':
            pnl_pct = (current_price - pos['entry_price']) / pos['entry_price']
        else:
            pnl_pct = (pos['entry_price'] - current_price) / pos['entry_price']
        
        pnl_amount = pnl_pct * pos['position_size'] * pos['entry_price']
        
        # 更新资金
        self.capital += pnl_amount
        self.equity_curve.append(self.capital)
        
        # 记录交易
        trade_record = {
            'position_id': pos['position_id'],
            'entry_price': pos['entry_price'],
            'exit_price': current_price,
            'exit_type': exit_event['type'].value if hasattr(exit_event['type'], 'value') else str(exit_event['type']),
            'pnl_pct': pnl_pct,
            'pnl_amount': pnl_amount,
            'exit_reason': exit_event.get('reason', ''),
            'exit_time': exit_event.get('executed_time', datetime.now())
        }
        self.trade_history.append(trade_record)
        
        # 更新仓位管理器统计
        if self.position_sizer:
            is_win = pnl_amount > 0
            self.position_sizer.update_stats(is_win, pnl_amount)
        
        # 如果是全部出场，清除持仓
        if exit_event.get('ratio', 0) >= 1.0:
            if self.exit_manager:
                self.exit_manager.close_position(pos['position_id'])
            self.current_position = None
    
    def run_backtest(self, data: pd.DataFrame,
                    multi_timeframe_data: Dict[str, pd.DataFrame] = None) -> Dict:
        """
        运行回测
        
        Args:
            data: 主周期数据
            multi_timeframe_data: 多周期数据
        
        Returns:
            回测结果
        """
        print(f"开始回测...")
        print(f"数据范围：{data.index[0]} 至 {data.index[-1]}")
        print(f"初始资金：${self.capital:,.2f}")
        
        # 遍历数据
        for i in range(50, len(data)):  # 跳过前 50 根用于指标计算
            current_data = data.iloc[:i+1]
            
            # 生成信号
            signal = self.generate_signal(current_data, multi_timeframe_data)
            
            # 执行信号
            if not self.current_position:
                self.execute_signal(signal, current_data)
            
            # 管理持仓
            self.manage_position(current_data)
        
        # 计算绩效
        results = self.calculate_performance()
        
        print(f"\n回测完成!")
        print(f"最终资金：${self.capital:,.2f}")
        print(f"总收益率：{results['total_return']:.2%}")
        print(f"胜率：{results['win_rate']:.1%}")
        print(f"盈亏比：{results['profit_factor']:.2f}")
        print(f"夏普比率：{results['sharpe_ratio']:.2f}")
        print(f"最大回撤：{results['max_drawdown']:.2%}")
        
        return results
    
    def calculate_performance(self) -> Dict:
        """计算绩效指标"""
        if not self.trade_history:
            return {}
        
        # 基本统计
        total_trades = len(self.trade_history)
        wins = sum(1 for t in self.trade_history if t['pnl_amount'] > 0)
        losses = total_trades - wins
        win_rate = wins / total_trades if total_trades > 0 else 0
        
        # 盈亏
        total_pnl = sum(t['pnl_amount'] for t in self.trade_history)
        gross_profit = sum(t['pnl_amount'] for t in self.trade_history if t['pnl_amount'] > 0)
        gross_loss = abs(sum(t['pnl_amount'] for t in self.trade_history if t['pnl_amount'] < 0))
        
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
        
        # 平均盈亏
        avg_win = gross_profit / wins if wins > 0 else 0
        avg_loss = gross_loss / losses if losses > 0 else 0
        profit_loss_ratio = avg_win / avg_loss if avg_loss > 0 else float('inf')
        
        # 收益率
        total_return = (self.capital - self.config.initial_capital) / self.config.initial_capital
        
        # 夏普比率（简化）
        if len(self.equity_curve) > 1:
            returns = pd.Series(self.equity_curve).pct_change().dropna()
            sharpe_ratio = (returns.mean() / returns.std()) * np.sqrt(252) if returns.std() > 0 else 0
        else:
            sharpe_ratio = 0
        
        # 最大回撤
        equity_series = pd.Series(self.equity_curve)
        running_max = equity_series.expanding().max()
        drawdown = (equity_series - running_max) / running_max
        max_drawdown = drawdown.min()
        
        return {
            'total_trades': total_trades,
            'wins': wins,
            'losses': losses,
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'gross_profit': gross_profit,
            'gross_loss': gross_loss,
            'profit_factor': profit_factor,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'profit_loss_ratio': profit_loss_ratio,
            'total_return': total_return,
            'sharpe_ratio': sharpe_ratio,
            'max_drawdown': max_drawdown,
            'final_capital': self.capital,
            'equity_curve': self.equity_curve
        }


# 使用示例
if __name__ == '__main__':
    print("=" * 60)
    print("高级优化策略 v2.0")
    print("=" * 60)
    print("\n集成模块：")
    print("  ✓ 多时间框架确认 (H4/H1/M15/M5)")
    print("  ✓ 动态仓位管理 (ATR/连胜连败/Kelly)")
    print("  ✓ 智能止盈策略 (分批/关键位/时间衰减)")
    print("  ✓ 多策略组合 (趋势/突破/反转)")
    print("  ✓ 机器学习增强 (特征工程/信号分类)")
    print("  ✓ 市场状态识别 (ADX/ATR 判断)")
    print("\n目标性能：")
    print("  - 胜率：≥70%")
    print("  - 盈亏比：≥3:1")
    print("  - 夏普比率：>2.0")
    print("  - 最大回撤：<5%")
    print("\n" + "=" * 60)
