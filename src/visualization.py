"""
可视化模块
- 资金曲线
- 回撤曲线
- 交易分布
- 月度收益热力图
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px
from datetime import datetime
import calendar


class BacktestVisualizer:
    """回测可视化器"""
    
    def __init__(self, results: Dict, output_dir: str = './docs/figures'):
        """
        初始化可视化器
        
        Args:
            results: 回测结果字典
            output_dir: 输出目录
        """
        self.results = results
        self.output_dir = output_dir
        self.trades = results.get('trades', [])
        self.equity_curve = results.get('equity_curve', pd.DataFrame())
        
        # 颜色配置
        self.colors = {
            'profit': '#26a69a',
            'loss': '#ef5350',
            'equity': '#1976d2',
            'drawdown': '#ff9800',
            'grid': '#e0e0e0',
        }
    
    def plot_equity_curve(self, save: bool = True, show: bool = False) -> go.Figure:
        """
        绘制资金曲线
        
        Args:
            save: 是否保存图片
            show: 是否显示
        
        Returns:
            Plotly Figure
        """
        if self.equity_curve.empty:
            print("无权益曲线数据")
            return go.Figure()
        
        fig = make_subplots(
            rows=2, cols=1,
            shared_xaxes=True,
            vertical_spacing=0.05,
            row_heights=[0.7, 0.3],
            subplot_titles=('资金曲线', '回撤')
        )
        
        # 资金曲线
        fig.add_trace(
            go.Scatter(
                x=self.equity_curve['timestamp'],
                y=self.equity_curve['equity'],
                name='权益',
                line=dict(color=self.colors['equity'], width=2),
                fill='tozeroy',
                fillcolor='rgba(25, 118, 210, 0.1)',
            ),
            row=1, col=1
        )
        
        # 初始资金线
        initial_capital = self.results.get('initial_capital', self.equity_curve['equity'].iloc[0])
        fig.add_trace(
            go.Scatter(
                x=self.equity_curve['timestamp'],
                y=[initial_capital] * len(self.equity_curve),
                name='初始资金',
                line=dict(color='gray', width=1, dash='dash'),
            ),
            row=1, col=1
        )
        
        # 回撤计算
        equity = self.equity_curve['equity']
        peak = equity.cummax()
        drawdown = (equity - peak) / peak * 100
        
        # 回撤曲线
        fig.add_trace(
            go.Scatter(
                x=self.equity_curve['timestamp'],
                y=drawdown,
                name='回撤 %',
                line=dict(color=self.colors['drawdown'], width=1.5),
                fill='tozeroy',
                fillcolor='rgba(255, 152, 0, 0.2)',
            ),
            row=2, col=1
        )
        
        # 布局
        fig.update_layout(
            title='资金曲线与回撤',
            height=600,
            showlegend=True,
            legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
            hovermode='x unified',
            template='plotly_white',
        )
        
        fig.update_yaxes(title_text='资金 ($)', row=1, col=1)
        fig.update_yaxes(title_text='回撤 (%)', row=2, col=1)
        fig.update_xaxes(title_text='时间', row=2, col=1)
        
        # 网格
        fig.update_xaxes(showgrid=True, gridcolor=self.colors['grid'])
        fig.update_yaxes(showgrid=True, gridcolor=self.colors['grid'])
        
        if save:
            filename = f"{self.output_dir}/equity_curve.html"
            fig.write_html(filename)
            print(f"资金曲线已保存：{filename}")
        
        if show:
            fig.show()
        
        return fig
    
    def plot_drawdown_distribution(self, save: bool = True, show: bool = False) -> go.Figure:
        """
        绘制回撤分布
        """
        if self.equity_curve.empty:
            return go.Figure()
        
        equity = self.equity_curve['equity']
        peak = equity.cummax()
        drawdown = (equity - peak) / peak * 100
        
        # 只取负值（回撤期间）
        drawdown_negative = drawdown[drawdown < 0]
        
        if len(drawdown_negative) == 0:
            print("无回撤数据")
            return go.Figure()
        
        fig = go.Figure()
        
        fig.add_trace(
            go.Histogram(
                x=drawdown_negative,
                name='回撤分布',
                nbinsx=50,
                marker_color=self.colors['drawdown'],
                opacity=0.7,
            )
        )
        
        fig.update_layout(
            title='回撤分布',
            xaxis_title='回撤 (%)',
            yaxis_title='频数',
            template='plotly_white',
            height=400,
        )
        
        fig.update_xaxes(showgrid=True, gridcolor=self.colors['grid'])
        fig.update_yaxes(showgrid=True, gridcolor=self.colors['grid'])
        
        if save:
            filename = f"{self.output_dir}/drawdown_distribution.html"
            fig.write_html(filename)
            print(f"回撤分布已保存：{filename}")
        
        if show:
            fig.show()
        
        return fig
    
    def plot_trade_distribution(self, save: bool = True, show: bool = False) -> go.Figure:
        """
        绘制交易盈亏分布
        """
        if not self.trades:
            print("无交易数据")
            return go.Figure()
        
        pnls = [t.pnl for t in self.trades]
        
        fig = make_subplots(
            rows=1, cols=2,
            subplot_titles=('盈亏分布', '盈亏累积'),
        )
        
        # 盈亏直方图
        colors = [self.colors['profit'] if pnl > 0 else self.colors['loss'] for pnl in pnls]
        
        fig.add_trace(
            go.Histogram(
                x=pnls,
                marker_color=colors,
                opacity=0.7,
                nbinsx=50,
                name='盈亏',
            ),
            row=1, col=1
        )
        
        # 累积盈亏
        cumulative_pnl = np.cumsum(pnls)
        fig.add_trace(
            go.Scatter(
                y=cumulative_pnl,
                mode='lines',
                line=dict(color=self.colors['equity'], width=2),
                name='累积盈亏',
            ),
            row=1, col=2
        )
        
        fig.update_layout(
            title='交易盈亏分布',
            height=400,
            showlegend=False,
            template='plotly_white',
        )
        
        fig.update_xaxes(title_text='盈亏 ($)', row=1, col=1)
        fig.update_xaxes(title_text='交易序号', row=1, col=2)
        fig.update_yaxes(title_text='频数', row=1, col=1)
        fig.update_yaxes(title_text='累积盈亏 ($)', row=1, col=2)
        
        if save:
            filename = f"{self.output_dir}/trade_distribution.html"
            fig.write_html(filename)
            print(f"交易分布已保存：{filename}")
        
        if show:
            fig.show()
        
        return fig
    
    def plot_monthly_heatmap(self, save: bool = True, show: bool = False) -> go.Figure:
        """
        绘制月度收益热力图
        """
        if not self.trades:
            print("无交易数据")
            return go.Figure()
        
        # 转换为 DataFrame
        trades_df = pd.DataFrame([
            {
                'pnl': t.pnl,
                'exit_time': t.exit_time,
            }
            for t in self.trades
        ])
        
        trades_df['month'] = trades_df['exit_time'].dt.month
        trades_df['year'] = trades_df['exit_time'].dt.year
        
        # 透视表
        pivot = trades_df.pivot_table(
            values='pnl',
            index='year',
            columns='month',
            aggfunc='sum',
            fill_value=0
        )
        
        # 月份名称
        month_names = [calendar.month_abbr[i] for i in range(1, 13)]
        pivot.columns = [month_names[int(c)-1] for c in pivot.columns]
        
        # 热力图
        fig = go.Figure(data=go.Heatmap(
            z=pivot.values,
            x=pivot.columns,
            y=pivot.index.astype(str),
            colorscale='RdYlGn',
            showscale=True,
            text=pivot.values.round(0).astype(str),
            texttemplate='%{text}',
            textfont={"size": 10},
            hovertemplate='Year: %{y}<br>Month: %{x}<br>PnL: $%{z:,.0f}<extra></extra>',
        ))
        
        fig.update_layout(
            title='月度收益热力图',
            xaxis_title='月份',
            yaxis_title='年份',
            height=400,
            template='plotly_white',
        )
        
        fig.update_xaxes(side='top')
        
        if save:
            filename = f"{self.output_dir}/monthly_heatmap.html"
            fig.write_html(filename)
            print(f"月度热力图已保存：{filename}")
        
        if show:
            fig.show()
        
        return fig
    
    def plot_win_rate_analysis(self, save: bool = True, show: bool = False) -> go.Figure:
        """
        绘制胜率分析
        """
        if not self.trades:
            return go.Figure()
        
        wins = [t for t in self.trades if t.pnl > 0]
        losses = [t for t in self.trades if t.pnl < 0]
        
        win_rate = len(wins) / len(self.trades) * 100
        loss_rate = len(losses) / len(self.trades) * 100
        
        fig = make_subplots(
            rows=1, cols=2,
            specs=[[{'type': 'bar'}, {'type': 'pie'}]],
            subplot_titles=('盈亏对比', '胜率分布'),
        )
        
        # 柱状图
        avg_win = np.mean([t.pnl for t in wins]) if wins else 0
        avg_loss = np.mean([t.pnl for t in losses]) if losses else 0
        
        fig.add_trace(
            go.Bar(
                x=['盈利', '亏损'],
                y=[avg_win, avg_loss],
                marker_color=[self.colors['profit'], self.colors['loss']],
                text=[f'${avg_win:,.0f}', f'${avg_loss:,.0f}'],
                textposition='auto',
                name='平均盈亏',
            ),
            row=1, col=1
        )
        
        # 饼图
        fig.add_trace(
            go.Pie(
                labels=['盈利', '亏损'],
                values=[len(wins), len(losses)],
                marker_colors=[self.colors['profit'], self.colors['loss']],
                textinfo='label+percent',
                name='胜率',
            ),
            row=1, col=2
        )
        
        fig.update_layout(
            title='胜率分析',
            height=400,
            showlegend=False,
            template='plotly_white',
        )
        
        if save:
            filename = f"{self.output_dir}/win_rate_analysis.html"
            fig.write_html(filename)
            print(f"胜率分析已保存：{filename}")
        
        if show:
            fig.show()
        
        return fig
    
    def plot_consecutive_analysis(self, save: bool = True, show: bool = False) -> go.Figure:
        """
        绘制连续盈亏分析
        """
        if not self.trades:
            return go.Figure()
        
        pnls = [t.pnl for t in self.trades]
        signs = np.sign(pnls)
        
        # 计算连续序列
        consecutive = []
        current_count = 1
        current_sign = signs[0]
        
        for i in range(1, len(signs)):
            if signs[i] == current_sign and signs[i] != 0:
                current_count += 1
            else:
                if current_sign != 0:
                    consecutive.append((current_sign, current_count))
                current_count = 1
                current_sign = signs[i]
        
        if current_sign != 0:
            consecutive.append((current_sign, current_count))
        
        if not consecutive:
            return go.Figure()
        
        # 可视化
        fig = go.Figure()
        
        x_vals = []
        y_vals = []
        colors = []
        
        cumulative = 0
        for sign, count in consecutive:
            x_vals.append(cumulative)
            y_vals.append(count)
            colors.append(self.colors['profit'] if sign > 0 else self.colors['loss'])
            cumulative += count
        
        fig.add_trace(
            go.Bar(
                x=x_vals,
                y=y_vals,
                marker_color=colors,
                name='连续次数',
            )
        )
        
        fig.update_layout(
            title='连续盈亏分析',
            xaxis_title='交易序号',
            yaxis_title='连续次数',
            height=400,
            template='plotly_white',
            showlegend=False,
        )
        
        if save:
            filename = f"{self.output_dir}/consecutive_analysis.html"
            fig.write_html(filename)
            print(f"连续分析已保存：{filename}")
        
        if show:
            fig.show()
        
        return fig
    
    def generate_all_plots(self, save: bool = True, show: bool = False):
        """生成所有图表"""
        import os
        os.makedirs(self.output_dir, exist_ok=True)
        
        print("\n生成可视化图表...")
        
        self.plot_equity_curve(save=save, show=show)
        self.plot_drawdown_distribution(save=save, show=show)
        self.plot_trade_distribution(save=save, show=show)
        self.plot_monthly_heatmap(save=save, show=show)
        self.plot_win_rate_analysis(save=save, show=show)
        self.plot_consecutive_analysis(save=save, show=show)
        
        print(f"\n所有图表已保存到：{self.output_dir}/")


if __name__ == '__main__':
    from backtest_engine import BacktestEngine, moving_average_strategy
    from data_manager import DataManager
    
    dm = DataManager()
    data = dm.load_from_csv('XAUUSD', '1h')
    
    if not data.empty:
        engine = BacktestEngine()
        engine.load_data(data, 'XAUUSD')
        results = engine.run(moving_average_strategy)
        
        visualizer = BacktestVisualizer(results)
        visualizer.generate_all_plots(show=False)
