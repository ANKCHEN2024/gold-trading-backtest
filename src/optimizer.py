"""
参数优化模块
- 网格搜索
- 参数敏感性分析
- 过拟合检测
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Callable, Tuple, Optional
from itertools import product
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import multiprocessing
from tqdm import tqdm
import warnings
warnings.filterwarnings('ignore')


class ParameterOptimizer:
    """参数优化器"""
    
    def __init__(self, engine_class, data: pd.DataFrame, symbol: str,
                 initial_capital: float = 10000.0, n_jobs: int = -1):
        """
        初始化参数优化器
        
        Args:
            engine_class: 回测引擎类
            data: OHLCV 数据
            symbol: 交易对符号
            initial_capital: 初始资金
            n_jobs: 并行工作数（-1 表示使用所有 CPU）
        """
        self.engine_class = engine_class
        self.data = data
        self.symbol = symbol
        self.initial_capital = initial_capital
        self.n_jobs = n_jobs if n_jobs > 0 else multiprocessing.cpu_count()
        self.results = []
        self.best_params = None
        self.best_score = -np.inf
    
    def _run_backtest(self, params: Dict, strategy_func: Callable) -> Dict:
        """运行单次回测"""
        try:
            engine = self.engine_class()
            engine.load_data(self.data, self.symbol)
            results = engine.run(lambda bar, eng: strategy_func(bar, eng, params))
            
            if not results:
                return {**params, 'score': -np.inf, 'error': 'No results'}
            
            # 计算得分（可自定义）
            total_return = results.get('total_return_pct', 0)
            max_drawdown = abs(results.get('max_drawdown_pct', 0))
            win_rate = results.get('win_rate', 0)
            profit_factor = results.get('profit_factor', 0)
            
            # 综合得分：收益 - 风险惩罚
            score = total_return - max_drawdown * 0.5 + win_rate * 0.1 + profit_factor * 2
            
            return {
                **params,
                'score': score,
                'total_return_pct': total_return,
                'max_drawdown_pct': max_drawdown,
                'win_rate': win_rate,
                'profit_factor': profit_factor,
                'total_trades': results.get('total_trades', 0),
            }
        except Exception as e:
            return {**params, 'score': -np.inf, 'error': str(e)}
    
    def grid_search(self, strategy_func: Callable, param_grid: Dict[str, List],
                   score_func: Optional[Callable] = None, verbose: bool = True) -> pd.DataFrame:
        """
        网格搜索参数优化
        
        Args:
            strategy_func: 策略函数，签名：strategy_func(bar, engine, params)
            param_grid: 参数网格，如 {'ma_fast': [10, 20, 30], 'ma_slow': [50, 100, 200]}
            score_func: 自定义评分函数（可选）
            verbose: 是否显示进度
        
        Returns:
            结果 DataFrame
        """
        # 生成所有参数组合
        param_names = list(param_grid.keys())
        param_values = list(param_grid.values())
        all_combinations = list(product(*param_values))
        
        total = len(all_combinations)
        print(f"\n网格搜索：{total} 个参数组合")
        print(f"参数：{param_grid}")
        print(f"并行工作数：{self.n_jobs}\n")
        
        results = []
        
        # 并行执行
        with ThreadPoolExecutor(max_workers=self.n_jobs) as executor:
            if verbose:
                futures = []
                for params_tuple in all_combinations:
                    params = dict(zip(param_names, params_tuple))
                    futures.append(executor.submit(self._run_backtest, params, strategy_func))
                
                for future in tqdm(futures, total=total, desc="优化进度"):
                    result = future.result()
                    results.append(result)
            else:
                futures = [
                    executor.submit(self._run_backtest, dict(zip(param_names, params_tuple)), strategy_func)
                    for params_tuple in all_combinations
                ]
                results = [f.result() for f in futures]
        
        # 转换为 DataFrame
        results_df = pd.DataFrame(results)
        
        # 移除错误结果
        results_df = results_df[~results_df['score'].isin([-np.inf, np.inf])]
        
        if results_df.empty:
            print("警告：所有回测均失败")
            return pd.DataFrame()
        
        # 排序
        results_df = results_df.sort_values('score', ascending=False).reset_index(drop=True)
        
        # 保存最佳参数
        if len(results_df) > 0:
            best_row = results_df.iloc[0]
            self.best_params = {k: best_row[k] for k in param_names}
            self.best_score = best_row['score']
            self.results = results
        
        print(f"\n网格搜索完成！")
        print(f"最佳得分：{self.best_score:.2f}")
        print(f"最佳参数：{self.best_params}")
        
        return results_df
    
    def analyze_sensitivity(self, results_df: pd.DataFrame, target_param: str,
                          baseline_value: float) -> Dict:
        """
        参数敏感性分析
        
        Args:
            results_df: 网格搜索结果
            target_param: 目标参数名
            baseline_value: 基准值
        
        Returns:
            敏感性分析结果
        """
        if results_df.empty:
            return {}
        
        # 按目标参数分组
        grouped = results_df.groupby(target_param).agg({
            'score': ['mean', 'std', 'min', 'max'],
            'total_return_pct': 'mean',
            'max_drawdown_pct': 'mean',
            'total_trades': 'mean',
        }).round(2)
        
        grouped.columns = ['_'.join(col).strip() for col in grouped.columns.values]
        
        # 计算敏感性指标
        score_mean = grouped['score_mean'].mean()
        score_std = grouped['score_std'].mean()
        sensitivity = score_std / score_mean if score_mean != 0 else 0
        
        # 找到基准值附近的表现
        baseline_results = results_df[results_df[target_param] == baseline_value]
        baseline_score = baseline_results['score'].mean() if not baseline_results.empty else 0
        
        analysis = {
            'parameter': target_param,
            'baseline_value': baseline_value,
            'baseline_score': baseline_score,
            'sensitivity': sensitivity,
            'score_range': (grouped['score_min'].min(), grouped['score_max'].max()),
            'grouped_stats': grouped,
            'robustness': 1 / (1 + sensitivity),  # 稳健性得分（0-1）
        }
        
        print(f"\n参数敏感性分析：{target_param}")
        print(f"  基准值：{baseline_value}")
        print(f"  敏感性：{sensitivity:.4f}")
        print(f"  稳健性：{analysis['robustness']:.4f}")
        print(f"  得分范围：{analysis['score_range']}")
        
        return analysis
    
    def detect_overfitting(self, results_df: pd.DataFrame,
                          train_ratio: float = 0.7) -> Dict:
        """
        过拟合检测
        
        Args:
            results_df: 网格搜索结果
            train_ratio: 训练集比例
        
        Returns:
            过拟合检测结果
        """
        if len(results_df) < 10:
            return {'error': '数据不足'}
        
        # 按得分排序
        sorted_df = results_df.sort_values('score', ascending=False)
        
        # 前 N 个最佳参数
        top_n = max(1, int(len(sorted_df) * 0.1))
        top_params = sorted_df.head(top_n)
        
        # 计算参数分布的熵（衡量集中度）
        param_cols = [c for c in sorted_df.columns if c not in 
                     ['score', 'total_return_pct', 'max_drawdown_pct', 'win_rate', 
                      'profit_factor', 'total_trades', 'error']]
        
        overfitting_indicators = {}
        
        for col in param_cols:
            if col in top_params.columns:
                # 最佳参数的集中度
                value_counts = top_params[col].value_counts()
                concentration = value_counts.iloc[0] / len(top_params) if len(value_counts) > 0 else 0
                
                # 全集中该参数的分布
                full_counts = sorted_df[col].value_counts()
                full_concentration = full_counts.iloc[0] / len(sorted_df) if len(full_counts) > 0 else 0
                
                # 集中度差异
                concentration_diff = concentration - full_concentration
                
                overfitting_indicators[col] = {
                    'top_concentration': concentration,
                    'full_concentration': full_concentration,
                    'concentration_diff': concentration_diff,
                    'unique_values': sorted_df[col].nunique(),
                }
        
        # 综合过拟合评分
        avg_concentration_diff = np.mean([v['concentration_diff'] for v in overfitting_indicators.values()])
        overfitting_score = min(1, max(0, avg_concentration_diff))  # 0-1，越高越可能过拟合
        
        result = {
            'overfitting_score': overfitting_score,
            'overfitting_risk': '高' if overfitting_score > 0.5 else '中' if overfitting_score > 0.3 else '低',
            'top_params_count': top_n,
            'indicators': overfitting_indicators,
            'recommendations': [],
        }
        
        # 生成建议
        if overfitting_score > 0.5:
            result['recommendations'].append("⚠️  高风险：参数可能过拟合")
            result['recommendations'].append("   - 减少参数数量")
            result['recommendations'].append("   - 扩大参数搜索范围")
            result['recommendations'].append("   - 增加样本外测试")
        elif overfitting_score > 0.3:
            result['recommendations'].append("⚡ 中等风险：建议进行样本外验证")
        else:
            result['recommendations'].append("✅ 低风险：参数稳健性较好")
        
        print(f"\n过拟合检测")
        print(f"  过拟合评分：{overfitting_score:.2f}")
        print(f"  风险等级：{result['overfitting_risk']}")
        print(f"  建议：")
        for rec in result['recommendations']:
            print(f"    {rec}")
        
        return result
    
    def walk_forward_analysis(self, strategy_func: Callable, params: Dict,
                             train_window: int = 252, test_window: int = 63,
                             step: int = 21) -> pd.DataFrame:
        """
        前进分析（Walk-Forward Analysis）
        
        Args:
            strategy_func: 策略函数
            params: 参数
            train_window: 训练窗口（交易日）
            test_window: 测试窗口（交易日）
            step: 滚动步长
        
        Returns:
            前进分析结果
        """
        data_len = len(self.data)
        results = []
        
        print(f"\n前进分析")
        print(f"  数据总量：{data_len}")
        print(f"  训练窗口：{train_window}")
        print(f"  测试窗口：{test_window}")
        print(f"  滚动步长：{step}\n")
        
        start_idx = 0
        fold = 0
        
        while start_idx + train_window + test_window <= data_len:
            fold += 1
            
            # 分割数据
            train_end = start_idx + train_window
            test_end = train_end + test_window
            
            train_data = self.data.iloc[start_idx:train_end].copy()
            test_data = self.data.iloc[train_end:test_end].copy()
            
            # 在训练集上优化（简化：直接使用给定参数）
            # 实际应用中这里应该重新优化参数
            
            # 在测试集上回测
            test_engine = self.engine_class()
            test_engine.load_data(test_data, self.symbol)
            test_results = test_engine.run(lambda bar, eng: strategy_func(bar, eng, params))
            
            if test_results:
                results.append({
                    'fold': fold,
                    'train_start': start_idx,
                    'train_end': train_end,
                    'test_start': train_end,
                    'test_end': test_end,
                    'total_return_pct': test_results.get('total_return_pct', 0),
                    'max_drawdown_pct': abs(test_results.get('max_drawdown_pct', 0)),
                    'sharpe_ratio': test_results.get('sharpe_ratio', 0),
                    'total_trades': test_results.get('total_trades', 0),
                })
            
            start_idx += step
        
        results_df = pd.DataFrame(results)
        
        if not results_df.empty:
            print(f"\n前进分析完成：{fold} 个测试窗口")
            print(f"  平均收益：{results_df['total_return_pct'].mean():.2f}%")
            print(f"  平均回撤：{results_df['max_drawdown_pct'].mean():.2f}%")
            print(f"  收益标准差：{results_df['total_return_pct'].std():.2f}%")
        
        return results_df


# 示例策略（带参数）
def ma_strategy_with_params(bar: pd.Series, engine, params: Dict):
    """带参数的均线策略"""
    ma_fast = params.get('ma_fast', 10)
    ma_slow = params.get('ma_slow', 50)
    stop_loss_pct = params.get('stop_loss_pct', 0.01)
    take_profit_pct = params.get('take_profit_pct', 0.02)
    
    if engine.data is None:
        return
    
    current_idx = engine.data[engine.data['timestamp'] == bar['timestamp']].index[0]
    
    if current_idx < ma_slow:
        return
    
    hist = engine.data.iloc[:current_idx+1]
    
    ma_fast_curr = hist['close'].rolling(ma_fast).mean().iloc[-1]
    ma_slow_curr = hist['close'].rolling(ma_slow).mean().iloc[-1]
    ma_fast_prev = hist['close'].rolling(ma_fast).mean().iloc[-2]
    ma_slow_prev = hist['close'].rolling(ma_slow).mean().iloc[-2]
    
    # 金叉买入
    if ma_fast_prev <= ma_slow_prev and ma_fast_curr > ma_slow_curr:
        if engine.symbol not in engine.positions:
            stop_loss = bar['close'] * (1 - stop_loss_pct)
            take_profit = bar['close'] * (1 + take_profit_pct)
            engine.open_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
                side='buy',
                stop_loss=stop_loss,
                take_profit=take_profit,
            )
    
    # 死叉卖出
    elif ma_fast_prev >= ma_slow_prev and ma_fast_curr < ma_slow_curr:
        if engine.symbol in engine.positions:
            engine.close_position(
                timestamp=bar['timestamp'],
                price=bar['close'],
                exit_reason='SIGNAL',
            )


if __name__ == '__main__':
    from backtest_engine import BacktestEngine
    from data_manager import DataManager
    
    dm = DataManager()
    data = dm.load_from_csv('XAUUSD', '1h')
    
    if not data.empty:
        optimizer = ParameterOptimizer(BacktestEngine, data, 'XAUUSD')
        
        # 参数网格
        param_grid = {
            'ma_fast': [5, 10, 20],
            'ma_slow': [50, 100, 200],
            'stop_loss_pct': [0.01, 0.02],
            'take_profit_pct': [0.02, 0.03],
        }
        
        # 网格搜索
        results = optimizer.grid_search(ma_strategy_with_params, param_grid)
        
        if not results.empty:
            # 敏感性分析
            optimizer.analyze_sensitivity(results, 'ma_fast', 10)
            
            # 过拟合检测
            optimizer.detect_overfitting(results)
