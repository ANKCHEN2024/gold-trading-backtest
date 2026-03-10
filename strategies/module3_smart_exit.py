"""
模块 3：智能止盈策略系统

功能：
- 关键支撑/阻力位止盈
- 根据波动率动态调整（高波动放宽止盈）
- 时间衰减止盈（持仓过久提前退出）
- 分批止盈优化（3 批：30%@1R + 30%@2R + 40%@3R）

预期提升：盈亏比 +0.3-0.5
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum


class ExitType(Enum):
    """出场类型"""
    PARTIAL_1 = 'partial_1'      # 第一批止盈
    PARTIAL_2 = 'partial_2'      # 第二批止盈
    PARTIAL_3 = 'partial_3'      # 第三批止盈
    STOP_LOSS = 'stop_loss'      # 止损
    TRAILING_STOP = 'trailing'   # 移动止损
    TIME_EXIT = 'time_exit'      # 时间衰减出场
    KEY_LEVEL = 'key_level'      # 关键位出场
    SIGNAL_REVERSAL = 'reversal' # 信号反转出场


@dataclass
class ExitLevel:
    """止盈级别"""
    ratio: float  # 平仓比例（0.3 = 30%）
    multiple: float  # R 倍数（1.0 = 1R）
    executed: bool = False
    executed_price: Optional[float] = None
    executed_time: Optional[datetime] = None


@dataclass
class KeyLevel:
    """关键价格位"""
    price: float
    type: str  # 'support', 'resistance'
    strength: float  # 0.0 - 1.0，强度
    touches: int = 0  # 触碰次数


@dataclass
class SmartExitConfig:
    """智能止盈配置"""
    # 分批止盈
    use_partial_exits: bool = True
    exit_levels: List[ExitLevel] = field(default_factory=lambda: [
        ExitLevel(ratio=0.3, multiple=1.0),   # 30% @ 1R
        ExitLevel(ratio=0.3, multiple=2.0),   # 30% @ 2R
        ExitLevel(ratio=0.4, multiple=3.0),   # 40% @ 3R
    ])
    
    # 波动率调整
    use_volatility_adjustment: bool = True
    volatility_lookback: int = 20  # 波动率计算周期
    high_vol_multiplier: float = 1.5  # 高波动时止盈放宽倍数
    low_vol_multiplier: float = 0.8   # 低波动时止盈收紧倍数
    
    # 时间衰减
    use_time_decay: bool = True
    max_hold_bars: int = 20  # 最大持仓 K 线数
    time_decay_start: int = 10  # 从第几根 K 线开始衰减
    time_decay_ratio: float = 0.1  # 每根 K 线减少的止盈比例
    
    # 关键位识别
    use_key_levels: bool = True
    key_level_lookback: int = 50  # 关键位识别周期
    min_key_level_strength: float = 0.5  # 最小关键位强度
    
    # 移动止损
    use_trailing_stop: bool = True
    trailing_activation_multiple: float = 1.0  # 启动移动止损的 R 倍数
    trailing_step_atr: float = 0.5  # 移动步长（ATR 倍数）


class SmartExitManager:
    """智能止盈管理器"""
    
    def __init__(self, config: SmartExitConfig = None):
        """
        初始化止盈管理器
        
        Args:
            config: 止盈配置
        """
        self.config = config or SmartExitConfig()
        self.active_exits: Dict[str, List[ExitLevel]] = {}  # position_id -> exit_levels
        self.position_info: Dict[str, Dict] = {}  # position_id -> info
        self.key_levels: List[KeyLevel] = []
        self.atr_history: List[float] = []
    
    def add_atr_reading(self, atr: float):
        """添加 ATR 读数"""
        self.atr_history.append(atr)
        if len(self.atr_history) > 100:
            self.atr_history.pop(0)
    
    def get_current_atr(self) -> float:
        """获取当前 ATR"""
        if not self.atr_history:
            return 0.0
        return np.mean(self.atr_history[-self.config.volatility_lookback:])
    
    def get_average_atr(self) -> float:
        """获取平均 ATR"""
        if not self.atr_history:
            return 0.0
        return np.mean(self.atr_history)
    
    def identify_key_levels(self, data: pd.DataFrame) -> List[KeyLevel]:
        """
        识别关键支撑/阻力位
        
        Args:
            data: OHLCV 数据
        
        Returns:
            关键位列表
        """
        if not self.config.use_key_levels or len(data) < self.config.key_level_lookback:
            return []
        
        lookback_data = data.tail(self.config.key_level_lookback)
        key_levels = []
        
        # 识别局部高点和低点
        highs = lookback_data['high'].values
        lows = lookback_data['low'].values
        
        # 寻找显著的高点（阻力位）
        for i in range(2, len(highs) - 2):
            if highs[i] > highs[i-1] and highs[i] > highs[i+1] and \
               highs[i] > highs[i-2] and highs[i] > highs[i+2]:
                # 计算强度（基于高度和附近 K 线数量）
                strength = self._calculate_level_strength(
                    lookback_data, highs[i], 'resistance'
                )
                if strength >= self.config.min_key_level_strength:
                    key_levels.append(KeyLevel(
                        price=highs[i],
                        type='resistance',
                        strength=strength
                    ))
        
        # 寻找显著的低点（支撑位）
        for i in range(2, len(lows) - 2):
            if lows[i] < lows[i-1] and lows[i] < lows[i+1] and \
               lows[i] < lows[i-2] and lows[i] < lows[i+2]:
                strength = self._calculate_level_strength(
                    lookback_data, lows[i], 'support'
                )
                if strength >= self.config.min_key_level_strength:
                    key_levels.append(KeyLevel(
                        price=lows[i],
                        type='support',
                        strength=strength
                    ))
        
        # 合并接近的关键位
        key_levels = self._merge_close_levels(key_levels, threshold_pct=0.005)
        
        self.key_levels = key_levels
        return key_levels
    
    def _calculate_level_strength(self, data: pd.DataFrame, price: float, 
                                  level_type: str) -> float:
        """计算关键位强度"""
        strength = 0.0
        
        # 计算触碰次数
        if level_type == 'resistance':
            touches = ((data['high'] >= price * 0.995) & 
                      (data['high'] <= price * 1.005)).sum()
        else:
            touches = ((data['low'] <= price * 1.005) & 
                      (data['low'] >= price * 0.995)).sum()
        
        # 触碰次数越多，强度越高
        strength += min(touches * 0.15, 0.5)
        
        # 最近触碰的强度更高
        recent_touches = ((data.tail(10)['high'] if level_type == 'resistance' 
                         else data.tail(10)['low']).apply(
                             lambda x: abs(x - price) / price < 0.005
                         )).sum()
        strength += min(recent_touches * 0.2, 0.4)
        
        # 价格整数位的心理强度
        if price % 1000 == 0:
            strength += 0.1
        
        return min(strength, 1.0)
    
    def _merge_close_levels(self, levels: List[KeyLevel], 
                           threshold_pct: float = 0.005) -> List[KeyLevel]:
        """合并接近的关键位"""
        if not levels:
            return []
        
        # 按价格排序
        levels.sort(key=lambda x: x.price)
        
        merged = [levels[0]]
        for level in levels[1:]:
            last = merged[-1]
            if level.type == last.type:
                price_diff = abs(level.price - last.price) / last.price
                if price_diff <= threshold_pct:
                    # 合并：取平均价格，强度相加
                    merged[-1] = KeyLevel(
                        price=(last.price + level.price) / 2,
                        type=last.type,
                        strength=min(last.strength + level.strength * 0.5, 1.0),
                        touches=last.touches + level.touches
                    )
                else:
                    merged.append(level)
            else:
                merged.append(level)
        
        return merged
    
    def create_position(self, position_id: str, entry_price: float, 
                       stop_loss: float, direction: str, entry_time: datetime,
                       risk_amount: float):
        """
        创建新持仓
        
        Args:
            position_id: 持仓 ID
            entry_price: 入场价格
            stop_loss: 止损价格
            direction: 'long' 或 'short'
            entry_time: 入场时间
            risk_amount: 风险金额
        """
        # 初始化分批止盈级别
        exit_levels = []
        if self.config.use_partial_exits:
            for level in self.config.exit_levels:
                exit_levels.append(ExitLevel(
                    ratio=level.ratio,
                    multiple=level.multiple,
                    executed=False
                ))
        
        self.active_exits[position_id] = exit_levels
        self.position_info[position_id] = {
            'entry_price': entry_price,
            'stop_loss': stop_loss,
            'direction': direction,
            'entry_time': entry_time,
            'risk_amount': risk_amount,
            'highest_price': entry_price if direction == 'long' else 0,
            'lowest_price': entry_price if direction == 'short' else float('inf'),
            'highest_profit_multiple': 0.0
        }
    
    def get_volatility_adjustment(self) -> float:
        """获取波动率调整系数"""
        if not self.config.use_volatility_adjustment:
            return 1.0
        
        current_atr = self.get_current_atr()
        avg_atr = self.get_average_atr()
        
        if avg_atr == 0:
            return 1.0
        
        atr_ratio = current_atr / avg_atr
        
        if atr_ratio > 1.2:
            return self.config.high_vol_multiplier
        elif atr_ratio < 0.8:
            return self.config.low_vol_multiplier
        else:
            return 1.0
    
    def get_time_decay_adjustment(self, position_id: str, 
                                  current_bar: int) -> float:
        """
        获取时间衰减调整
        
        Args:
            position_id: 持仓 ID
            current_bar: 当前持仓 K 线数
        
        Returns:
            止盈调整系数（0.0 - 1.0）
        """
        if not self.config.use_time_decay:
            return 1.0
        
        if current_bar <= self.config.time_decay_start:
            return 1.0
        
        bars_since_decay = current_bar - self.config.time_decay_start
        decay = bars_since_decay * self.config.time_decay_ratio
        
        # 接近最大持仓时间时，强制平仓
        if current_bar >= self.config.max_hold_bars:
            return 0.0
        
        return max(0.0, 1.0 - decay)
    
    def check_exits(self, position_id: str, current_price: float, 
                   current_time: datetime, current_atr: float,
                   bar_index: int = 0) -> List[Dict]:
        """
        检查出场条件
        
        Args:
            position_id: 持仓 ID
            current_price: 当前价格
            current_time: 当前时间
            current_atr: 当前 ATR
            bar_index: 持仓 K 线索引
        
        Returns:
            出场信号列表
        """
        if position_id not in self.active_exits:
            return []
        
        exits = []
        info = self.position_info[position_id]
        exit_levels = self.active_exits[position_id]
        
        direction = info['direction']
        entry_price = info['entry_price']
        stop_loss = info['stop_loss']
        risk_per_unit = abs(entry_price - stop_loss)
        
        # 更新最高/最低价
        if direction == 'long':
            info['highest_price'] = max(info['highest_price'], current_price)
            profit_multiple = (current_price - entry_price) / risk_per_unit
        else:
            info['lowest_price'] = min(info['lowest_price'], current_price)
            profit_multiple = (entry_price - current_price) / risk_per_unit
        
        info['highest_profit_multiple'] = max(
            info['highest_profit_multiple'], 
            profit_multiple
        )
        
        # 1. 检查止损
        if direction == 'long' and current_price <= stop_loss:
            exits.append({
                'type': ExitType.STOP_LOSS,
                'ratio': 1.0,
                'price': current_price,
                'reason': '触发止损'
            })
            return exits  # 止损优先，直接返回
        
        if direction == 'short' and current_price >= stop_loss:
            exits.append({
                'type': ExitType.STOP_LOSS,
                'ratio': 1.0,
                'price': current_price,
                'reason': '触发止损'
            })
            return exits
        
        # 2. 检查分批止盈
        if self.config.use_partial_exits:
            vol_adj = self.get_volatility_adjustment()
            time_adj = self.get_time_decay_adjustment(position_id, bar_index)
            
            for level in exit_levels:
                if level.executed:
                    continue
                
                # 计算调整后的止盈位
                adjusted_multiple = level.multiple * vol_adj * time_adj
                
                if direction == 'long':
                    target_price = entry_price + (risk_per_unit * adjusted_multiple)
                    if current_price >= target_price:
                        exits.append({
                            'type': ExitType.PARTIAL_1 if level.multiple == 1.0 
                                   else ExitType.PARTIAL_2 if level.multiple == 2.0 
                                   else ExitType.PARTIAL_3,
                            'ratio': level.ratio,
                            'price': current_price,
                            'reason': f'止盈 {level.multiple}R（调整后：{adjusted_multiple:.2f}R）'
                        })
                        level.executed = True
                        level.executed_price = current_price
                        level.executed_time = current_time
                else:
                    target_price = entry_price - (risk_per_unit * adjusted_multiple)
                    if current_price <= target_price:
                        exits.append({
                            'type': ExitType.PARTIAL_1 if level.multiple == 1.0 
                                   else ExitType.PARTIAL_2 if level.multiple == 2.0 
                                   else ExitType.PARTIAL_3,
                            'ratio': level.ratio,
                            'price': current_price,
                            'reason': f'止盈 {level.multiple}R（调整后：{adjusted_multiple:.2f}R）'
                        })
                        level.executed = True
                        level.executed_price = current_price
                        level.executed_time = current_time
        
        # 3. 检查关键位止盈
        if self.config.use_key_levels:
            for key_level in self.key_levels:
                if direction == 'long' and key_level.type == 'resistance':
                    # 多头遇到阻力位
                    price_diff = abs(current_price - key_level.price) / current_price
                    if price_diff < 0.005 and key_level.strength >= 0.6:
                        # 检查是否还有未执行的止盈
                        remaining_ratio = sum(
                            l.ratio for l in exit_levels if not l.executed
                        )
                        if remaining_ratio > 0:
                            exits.append({
                                'type': ExitType.KEY_LEVEL,
                                'ratio': min(0.5, remaining_ratio),
                                'price': current_price,
                                'reason': f'关键阻力位 ${key_level.price:.2f} (强度：{key_level.strength:.1f})'
                            })
                
                elif direction == 'short' and key_level.type == 'support':
                    # 空头遇到支撑位
                    price_diff = abs(current_price - key_level.price) / current_price
                    if price_diff < 0.005 and key_level.strength >= 0.6:
                        remaining_ratio = sum(
                            l.ratio for l in exit_levels if not l.executed
                        )
                        if remaining_ratio > 0:
                            exits.append({
                                'type': ExitType.KEY_LEVEL,
                                'ratio': min(0.5, remaining_ratio),
                                'price': current_price,
                                'reason': f'关键支撑位 ${key_level.price:.2f} (强度：{key_level.strength:.1f})'
                            })
        
        # 4. 检查移动止损
        if self.config.use_trailing_stop and info['highest_profit_multiple'] >= self.config.trailing_activation_multiple:
            if direction == 'long':
                trailing_stop = info['highest_price'] - (current_atr * self.config.trailing_step_atr)
                if current_price <= trailing_stop:
                    exits.append({
                        'type': ExitType.TRAILING_STOP,
                        'ratio': 1.0,
                        'price': current_price,
                        'reason': f'移动止损（最高盈利：{info["highest_profit_multiple"]:.2f}R）'
                    })
            else:
                trailing_stop = info['lowest_price'] + (current_atr * self.config.trailing_step_atr)
                if current_price >= trailing_stop:
                    exits.append({
                        'type': ExitType.TRAILING_STOP,
                        'ratio': 1.0,
                        'price': current_price,
                        'reason': f'移动止损（最高盈利：{info["highest_profit_multiple"]:.2f}R）'
                    })
        
        # 5. 检查时间衰减出场
        if self.config.use_time_decay and bar_index >= self.config.max_hold_bars:
            exits.append({
                'type': ExitType.TIME_EXIT,
                'ratio': 1.0,
                'price': current_price,
                'reason': f'超时出场（持仓{bar_index}根 K 线）'
            })
        
        return exits
    
    def close_position(self, position_id: str):
        """关闭持仓"""
        if position_id in self.active_exits:
            del self.active_exits[position_id]
        if position_id in self.position_info:
            del self.position_info[position_id]
    
    def get_position_status(self, position_id: str, current_price: float) -> Dict:
        """获取持仓状态"""
        if position_id not in self.position_info:
            return {}
        
        info = self.position_info[position_id]
        exit_levels = self.active_exits.get(position_id, [])
        
        direction = info['direction']
        entry_price = info['entry_price']
        stop_loss = info['stop_loss']
        risk_per_unit = abs(entry_price - stop_loss)
        
        if direction == 'long':
            profit_multiple = (current_price - entry_price) / risk_per_unit
        else:
            profit_multiple = (entry_price - current_price) / risk_per_unit
        
        executed_exits = [l for l in exit_levels if l.executed]
        remaining_ratio = sum(l.ratio for l in exit_levels if not l.executed)
        
        return {
            'position_id': position_id,
            'direction': direction,
            'entry_price': entry_price,
            'current_price': current_price,
            'stop_loss': stop_loss,
            'profit_multiple': profit_multiple,
            'highest_profit': info['highest_profit_multiple'],
            'executed_exits': len(executed_exits),
            'remaining_ratio': remaining_ratio,
            'next_targets': [
                f"{l.multiple}R" for l in exit_levels if not l.executed
            ]
        }


# 使用示例
if __name__ == '__main__':
    manager = SmartExitManager()
    
    print("智能止盈管理器已就绪")
    print("预期提升：盈亏比 +0.3-0.5")
    print("\n特性：")
    print("  ✓ 分批止盈：30%@1R + 30%@2R + 40%@3R")
    print("  ✓ 波动率调整：高波动放宽，低波动收紧")
    print("  ✓ 时间衰减：超时强制出场")
    print("  ✓ 关键位识别：支撑/阻力自动止盈")
    print("  ✓ 移动止损：锁定利润")
