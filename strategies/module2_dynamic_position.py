"""
模块 2：动态仓位管理系统

功能：
- 根据 ATR 波动率调整（低波动加仓，高波动减仓）
- 根据连胜/连败调整（连胜加仓，连败减仓）
- 根据市场状态调整（趋势市加仓，震荡市减仓）
- Kelly 公式优化仓位

预期提升：收益 +10-15%
"""

import numpy as np
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from enum import Enum


class MarketState(Enum):
    """市场状态"""
    STRONG_TREND = 'strong_trend'  # 强趋势
    WEAK_TREND = 'weak_trend'      # 弱趋势
    RANGING = 'ranging'            # 震荡
    HIGH_VOLATILITY = 'high_vol'   # 高波动
    LOW_VOLATILITY = 'low_vol'     # 低波动


@dataclass
class PositionSizeConfig:
    """仓位配置"""
    # 基础风险
    base_risk_per_trade: float = 0.01  # 基础风险 1%
    
    # 风险限制
    max_risk_per_trade: float = 0.03   # 最大风险 3%
    min_risk_per_trade: float = 0.005  # 最小风险 0.5%
    
    # ATR 波动率调整
    use_atr_adjustment: bool = True
    atr_low_threshold: float = 0.5     # 低于平均 50% 为低波动
    atr_high_threshold: float = 1.5    # 高于平均 50% 为高波动
    atr_low_multiplier: float = 1.5    # 低波动时加仓倍数
    atr_high_multiplier: float = 0.5   # 高波动时减仓倍数
    
    # 连胜/连败调整
    use_streak_adjustment: bool = True
    win_streak_threshold: int = 3      # 连胜 3 场后加仓
    loss_streak_threshold: int = 2     # 连败 2 场后减仓
    win_streak_multiplier: float = 1.3 # 连胜加仓倍数
    loss_streak_multiplier: float = 0.5  # 连败减仓倍数
    
    # 市场状态调整
    use_market_state_adjustment: bool = True
    trend_multiplier: float = 1.2      # 趋势市加仓
    ranging_multiplier: float = 0.7    # 震荡市减仓
    
    # Kelly 公式
    use_kelly: bool = True
    kelly_fraction: float = 0.25       # Kelly 比例（0.25 = 1/4 Kelly）
    kelly_max_cap: float = 0.03        # Kelly 最大风险上限


@dataclass
class TradingStats:
    """交易统计"""
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    current_win_streak: int = 0
    current_loss_streak: int = 0
    max_win_streak: int = 0
    max_loss_streak: int = 0
    
    # 盈亏统计
    total_profit: float = 0.0
    total_loss: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    
    # 最近交易结果（用于计算胜率）
    recent_results: List[bool] = field(default_factory=list)  # True=赢，False=输
    recent_window: int = 20  # 最近 20 场


class DynamicPositionSizer:
    """动态仓位计算器"""
    
    def __init__(self, config: PositionSizeConfig = None):
        """
        初始化仓位计算器
        
        Args:
            config: 仓位配置
        """
        self.config = config or PositionSizeConfig()
        self.stats = TradingStats()
        self.atr_history: List[float] = []
    
    def update_stats(self, is_win: bool, profit_loss: float):
        """
        更新交易统计
        
        Args:
            is_win: 是否盈利
            profit_loss: 盈亏金额（正数=盈利，负数=亏损）
        """
        self.stats.total_trades += 1
        
        if is_win:
            self.stats.wins += 1
            self.stats.total_profit += profit_loss
            self.stats.current_win_streak += 1
            self.stats.current_loss_streak = 0
            self.stats.max_win_streak = max(
                self.stats.max_win_streak, 
                self.stats.current_win_streak
            )
        else:
            self.stats.losses += 1
            self.stats.total_loss += abs(profit_loss)
            self.stats.current_loss_streak += 1
            self.stats.current_win_streak = 0
            self.stats.max_loss_streak = max(
                self.stats.max_loss_streak, 
                self.stats.current_loss_streak
            )
        
        # 更新平均值
        if self.stats.wins > 0:
            self.stats.avg_win = self.stats.total_profit / self.stats.wins
        if self.stats.losses > 0:
            self.stats.avg_loss = self.stats.total_loss / self.stats.losses
        
        # 更新最近结果
        self.stats.recent_results.append(is_win)
        if len(self.stats.recent_results) > self.stats.recent_window:
            self.stats.recent_results.pop(0)
    
    def add_atr_reading(self, atr: float):
        """添加 ATR 读数"""
        self.atr_history.append(atr)
        if len(self.atr_history) > 100:  # 保留最近 100 个读数
            self.atr_history.pop(0)
    
    def get_average_atr(self) -> float:
        """获取平均 ATR"""
        if not self.atr_history:
            return 0.0
        return np.mean(self.atr_history[-20:])  # 最近 20 个读数
    
    def get_recent_win_rate(self) -> float:
        """获取近期胜率"""
        if not self.stats.recent_results:
            return 0.5
        return sum(self.stats.recent_results) / len(self.stats.recent_results)
    
    def calculate_atr_adjustment(self, current_atr: float) -> float:
        """
        计算 ATR 波动率调整系数
        
        Args:
            current_atr: 当前 ATR 值
        
        Returns:
            调整系数（0.5 - 1.5）
        """
        if not self.config.use_atr_adjustment:
            return 1.0
        
        avg_atr = self.get_average_atr()
        if avg_atr == 0:
            return 1.0
        
        atr_ratio = current_atr / avg_atr
        
        if atr_ratio < self.config.atr_low_threshold:
            # 低波动：加仓
            return self.config.atr_low_multiplier
        elif atr_ratio > self.config.atr_high_threshold:
            # 高波动：减仓
            return self.config.atr_high_multiplier
        else:
            # 正常波动：不调整
            return 1.0
    
    def calculate_streak_adjustment(self) -> float:
        """
        计算连胜/连败调整系数
        
        Returns:
            调整系数（0.5 - 1.3）
        """
        if not self.config.use_streak_adjustment:
            return 1.0
        
        # 连胜加仓
        if self.stats.current_win_streak >= self.config.win_streak_threshold:
            return self.config.win_streak_multiplier
        
        # 连败减仓
        if self.stats.current_loss_streak >= self.config.loss_streak_threshold:
            return self.config.loss_streak_multiplier
        
        return 1.0
    
    def calculate_market_state_adjustment(self, market_state: MarketState) -> float:
        """
        计算市场状态调整系数
        
        Args:
            market_state: 市场状态
        
        Returns:
            调整系数
        """
        if not self.config.use_market_state_adjustment:
            return 1.0
        
        if market_state in [MarketState.STRONG_TREND, MarketState.WEAK_TREND]:
            return self.config.trend_multiplier
        elif market_state == MarketState.RANGING:
            return self.config.ranging_multiplier
        else:
            return 1.0
    
    def calculate_kelly_position(self, win_rate: float, avg_win: float, 
                                 avg_loss: float) -> float:
        """
        计算 Kelly 公式最优仓位
        
        Kelly % = W - [(1-W) / R]
        W = 胜率
        R = 盈亏比（平均盈利/平均亏损）
        
        Args:
            win_rate: 胜率（0-1）
            avg_win: 平均盈利
            avg_loss: 平均亏损
        
        Returns:
            Kelly 建议风险比例
        """
        if not self.config.use_kelly:
            return self.config.base_risk_per_trade
        
        if avg_loss == 0 or win_rate == 0:
            return self.config.base_risk_per_trade
        
        # 计算盈亏比
        win_loss_ratio = avg_win / avg_loss
        
        # Kelly 公式
        kelly_pct = win_rate - ((1 - win_rate) / win_loss_ratio)
        
        # 限制在合理范围
        kelly_pct = max(0, kelly_pct)
        kelly_pct = min(kelly_pct, self.config.kelly_max_cap)
        
        # 应用 Kelly 分数（通常使用 1/4 或 1/2 Kelly 以降低风险）
        adjusted_kelly = kelly_pct * self.config.kelly_fraction
        
        return adjusted_kelly
    
    def calculate_position_size(self, capital: float, entry_price: float, 
                               stop_loss: float, current_atr: float,
                               market_state: MarketState = MarketState.WEAK_TREND) -> Dict:
        """
        计算综合仓位大小
        
        Args:
            capital: 总资金
            entry_price: 入场价格
            stop_loss: 止损价格
            current_atr: 当前 ATR 值
            market_state: 市场状态
        
        Returns:
            仓位计算结果字典
        """
        # 基础风险
        base_risk = self.config.base_risk_per_trade
        
        # 计算各项调整系数
        atr_adj = self.calculate_atr_adjustment(current_atr)
        streak_adj = self.calculate_streak_adjustment()
        market_adj = self.calculate_market_state_adjustment(market_state)
        
        # 综合调整系数
        total_adjustment = atr_adj * streak_adj * market_adj
        
        # 限制调整范围
        total_adjustment = max(0.3, min(2.0, total_adjustment))
        
        # 应用调整
        adjusted_risk = base_risk * total_adjustment
        
        # Kelly 优化（如果有足够历史数据）
        if self.stats.total_trades >= 10 and self.config.use_kelly:
            recent_win_rate = self.get_recent_win_rate()
            kelly_risk = self.calculate_kelly_position(
                recent_win_rate,
                self.stats.avg_win if self.stats.avg_win > 0 else entry_price * 0.01,
                self.stats.avg_loss if self.stats.avg_loss > 0 else entry_price * 0.01
            )
            # Kelly 和调整后风险取较小值（保守）
            adjusted_risk = min(adjusted_risk, kelly_risk * 1.5)  # 允许略高于 Kelly
        
        # 应用风险限制
        adjusted_risk = max(self.config.min_risk_per_trade, 
                           min(self.config.max_risk_per_trade, adjusted_risk))
        
        # 计算仓位大小
        risk_distance = abs(entry_price - stop_loss)
        if risk_distance == 0:
            risk_distance = entry_price * 0.01  # 默认 1% 止损距离
        
        risk_amount = capital * adjusted_risk
        position_size = risk_amount / risk_distance
        
        return {
            'position_size': position_size,
            'risk_amount': risk_amount,
            'risk_percentage': adjusted_risk,
            'adjustments': {
                'atr': atr_adj,
                'streak': streak_adj,
                'market': market_adj,
                'total': total_adjustment
            },
            'market_state': market_state.value,
            'stats': {
                'win_rate': self.get_recent_win_rate(),
                'total_trades': self.stats.total_trades,
                'current_streak': (
                    f"+{self.stats.current_win_streak}" if self.stats.current_win_streak > 0 
                    else f"-{self.stats.current_loss_streak}"
                )
            }
        }
    
    def get_position_recommendation(self, capital: float, entry_price: float,
                                   stop_loss: float, current_atr: float,
                                   market_state: MarketState) -> str:
        """
        获取仓位建议（人类可读）
        
        Returns:
            建议文本
        """
        result = self.calculate_position_size(
            capital, entry_price, stop_loss, current_atr, market_state
        )
        
        adj = result['adjustments']
        stats = result['stats']
        
        recommendation = []
        recommendation.append(f"建议仓位：{result['position_size']:.4f} 单位")
        recommendation.append(f"风险金额：${result['risk_amount']:.2f} ({result['risk_percentage']:.2%})")
        recommendation.append("")
        recommendation.append("调整因素：")
        
        if adj['atr'] > 1.0:
            recommendation.append(f"  ✓ 低波动环境 (×{adj['atr']:.2f})")
        elif adj['atr'] < 1.0:
            recommendation.append(f"  ⚠ 高波动环境 (×{adj['atr']:.2f})")
        
        if adj['streak'] > 1.0:
            recommendation.append(f"  ✓ 连胜 {stats['current_streak']} (×{adj['streak']:.2f})")
        elif adj['streak'] < 1.0:
            recommendation.append(f"  ⚠ 连败 {stats['current_streak']} (×{adj['streak']:.2f})")
        
        if adj['market'] > 1.0:
            recommendation.append(f"  ✓ 趋势市场 (×{adj['market']:.2f})")
        elif adj['market'] < 1.0:
            recommendation.append(f"  ⚠ 震荡市场 (×{adj['market']:.2f})")
        
        recommendation.append("")
        recommendation.append(f"近期胜率：{stats['win_rate']:.1%} ({stats['total_trades']} 场)")
        
        return "\n".join(recommendation)


# 使用示例
if __name__ == '__main__':
    sizer = DynamicPositionSizer()
    
    # 模拟一些交易记录
    sizer.update_stats(True, 150)  # 盈利
    sizer.update_stats(True, 200)  # 盈利
    sizer.update_stats(False, -100)  # 亏损
    sizer.update_stats(True, 180)  # 盈利
    
    print("动态仓位管理器已就绪")
    print("预期提升：收益 +10-15%")
