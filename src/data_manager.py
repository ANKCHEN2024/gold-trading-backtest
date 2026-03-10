"""
数据管理模块
- 历史数据下载（yfinance/MT5 API）
- 数据清洗与验证
- K 线生成（1m/5m/15m/1h）
- 数据存储（CSV/SQLite）
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Dict
import yfinance as yf
import sqlite3
from tqdm import tqdm


class DataManager:
    """外汇黄金数据管理器"""
    
    # 外汇货币对映射（yfinance 格式）
    FOREX_PAIRS = {
        'EURUSD': 'EURUSD=X',
        'GBPUSD': 'GBPUSD=X',
        'USDJPY': 'USDJPY=X',
        'USDCHF': 'USDCHF=X',
        'AUDUSD': 'AUDUSD=X',
        'USDCAD': 'USDCAD=X',
        'NZDUSD': 'NZDUSD=X',
        'XAUUSD': 'GC=F',  # 黄金期货
        'XAGUSD': 'SI=F',  # 白银期货
    }
    
    def __init__(self, data_dir: str = './data', db_path: Optional[str] = None):
        """
        初始化数据管理器
        
        Args:
            data_dir: 数据保存目录
            db_path: SQLite 数据库路径（可选）
        """
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path or str(self.data_dir / 'trading_data.db')
        self._init_database()
    
    def _init_database(self):
        """初始化 SQLite 数据库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 创建 OHLCV 数据表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS ohlcv (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                volume REAL,
                UNIQUE(symbol, timeframe, timestamp)
            )
        ''')
        
        # 创建索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_symbol_timeframe ON ohlcv(symbol, timeframe)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_timestamp ON ohlcv(timestamp)')
        
        conn.commit()
        conn.close()
    
    def download_yfinance(self, symbol: str, start_date: str, end_date: str, 
                         timeframe: str = '1h') -> pd.DataFrame:
        """
        从 yfinance 下载历史数据
        
        Args:
            symbol: 交易对符号（如 EURUSD, XAUUSD）
            start_date: 开始日期（YYYY-MM-DD）
            end_date: 结束日期（YYYY-MM-DD）
            timeframe: 时间周期（1m, 5m, 15m, 1h, 1d）
        
        Returns:
            DataFrame with OHLCV data
        """
        yf_symbol = self.FOREX_PAIRS.get(symbol, symbol)
        
        # 映射时间周期到 yfinance 间隔
        interval_map = {
            '1m': '1m',
            '5m': '5m',
            '15m': '15m',
            '30m': '30m',
            '1h': '1h',
            '1d': '1d',
            '1w': '1wk',
            '1M': '1mo',
        }
        
        interval = interval_map.get(timeframe, '1h')
        
        print(f"下载 {symbol} 数据 ({timeframe}): {start_date} 至 {end_date}")
        
        try:
            data = yf.download(
                yf_symbol,
                start=start_date,
                end=end_date,
                interval=interval,
                progress=False
            )
            
            if data.empty:
                print(f"警告：未获取到 {symbol} 的数据")
                return pd.DataFrame()
            
            # 标准化列名
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.droplevel(1)
            
            data = data.rename(columns={
                'Open': 'open',
                'High': 'high',
                'Low': 'low',
                'Close': 'close',
                'Volume': 'volume'
            })
            
            # 确保必要的列存在
            for col in ['open', 'high', 'low', 'close']:
                if col not in data.columns:
                    data[col] = np.nan
            
            if 'volume' not in data.columns:
                data['volume'] = 0
            
            # 重置索引
            data = data.reset_index()
            if 'Date' in data.columns:
                data['timestamp'] = data['Date']
                data = data.drop('Date', axis=1)
            elif 'Datetime' in data.columns:
                data['timestamp'] = data['Datetime']
                data = data.drop('Datetime', axis=1)
            
            data['symbol'] = symbol
            data['timeframe'] = timeframe
            
            return data[['timestamp', 'symbol', 'timeframe', 'open', 'high', 'low', 'close', 'volume']]
            
        except Exception as e:
            print(f"下载失败：{e}")
            return pd.DataFrame()
    
    def clean_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        数据清洗与验证
        
        Args:
            df: 原始数据 DataFrame
        
        Returns:
            清洗后的 DataFrame
        """
        if df.empty:
            return df
        
        df = df.copy()
        
        # 删除完全空的行
        df = df.dropna(subset=['open', 'high', 'low', 'close'])
        
        # 验证 OHLC 逻辑
        invalid_mask = (
            (df['high'] < df['low']) |
            (df['high'] < df['open']) |
            (df['high'] < df['close']) |
            (df['low'] > df['open']) |
            (df['low'] > df['close'])
        )
        
        if invalid_mask.any():
            print(f"发现 {invalid_mask.sum()} 条 OHLC 逻辑错误的数据，已删除")
            df = df[~invalid_mask]
        
        # 删除负价格
        price_cols = ['open', 'high', 'low', 'close']
        for col in price_cols:
            if col in df.columns:
                df = df[df[col] > 0]
        
        # 删除重复时间戳
        df = df.drop_duplicates(subset=['timestamp'])
        
        # 按时间排序
        df = df.sort_values('timestamp').reset_index(drop=True)
        
        # 填充缺失的成交量
        if 'volume' in df.columns:
            df['volume'] = df['volume'].fillna(0)
        
        return df
    
    def resample_kline(self, df: pd.DataFrame, target_timeframe: str) -> pd.DataFrame:
        """
        重采样 K 线数据
        
        Args:
            df: 原始数据 DataFrame
            target_timeframe: 目标时间周期（1m, 5m, 15m, 1h, 1d）
        
        Returns:
            重采样后的 DataFrame
        """
        if df.empty:
            return df
        
        df = df.copy()
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df = df.set_index('timestamp')
        
        # 时间周期映射
        freq_map = {
            '1m': '1T',
            '5m': '5T',
            '15m': '15T',
            '30m': '30T',
            '1h': 'H',
            '1d': 'D',
            '1w': 'W',
            '1M': 'M',
        }
        
        freq = freq_map.get(target_timeframe, 'H')
        
        # 重采样
        resampled = df.resample(freq).agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum'
        }).dropna()
        
        resampled = resampled.reset_index()
        resampled['timeframe'] = target_timeframe
        
        return resampled
    
    def save_to_csv(self, df: pd.DataFrame, symbol: str, timeframe: str):
        """保存数据到 CSV"""
        filename = self.data_dir / f"{symbol}_{timeframe}.csv"
        df.to_csv(filename, index=False)
        print(f"数据已保存到：{filename}")
    
    def save_to_db(self, df: pd.DataFrame):
        """保存数据到 SQLite 数据库"""
        conn = sqlite3.connect(self.db_path)
        df.to_sql('ohlcv', conn, if_exists='append', index=False)
        conn.close()
        print(f"数据已保存到数据库：{self.db_path}")
    
    def load_from_csv(self, symbol: str, timeframe: str) -> pd.DataFrame:
        """从 CSV 加载数据"""
        filename = self.data_dir / f"{symbol}_{timeframe}.csv"
        if not filename.exists():
            print(f"文件不存在：{filename}")
            return pd.DataFrame()
        
        df = pd.read_csv(filename)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        return df
    
    def load_from_db(self, symbol: str, timeframe: str) -> pd.DataFrame:
        """从数据库加载数据"""
        conn = sqlite3.connect(self.db_path)
        query = """
            SELECT * FROM ohlcv 
            WHERE symbol = ? AND timeframe = ?
            ORDER BY timestamp
        """
        df = pd.read_sql_query(query, conn, params=(symbol, timeframe))
        conn.close()
        
        if not df.empty:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
        
        return df
    
    def download_and_save(self, symbol: str, start_date: str, end_date: str,
                         timeframes: List[str] = ['1h'], save_csv: bool = True,
                         save_db: bool = True) -> Dict[str, pd.DataFrame]:
        """
        下载并保存多个时间周期的数据
        
        Args:
            symbol: 交易对符号
            start_date: 开始日期
            end_date: 结束日期
            timeframes: 时间周期列表
            save_csv: 是否保存 CSV
            save_db: 是否保存数据库
        
        Returns:
            各时间周期的数据字典
        """
        results = {}
        
        # 先下载最细粒度数据
        base_timeframe = '1m' if '1m' in timeframes else '5m'
        print(f"\n开始下载 {symbol} 数据...")
        base_df = self.download_yfinance(symbol, start_date, end_date, base_timeframe)
        
        if base_df.empty:
            print("数据下载失败")
            return results
        
        # 清洗数据
        print("清洗数据...")
        base_df = self.clean_data(base_df)
        print(f"清洗后数据量：{len(base_df)} 条")
        
        # 生成各时间周期 K 线
        for tf in timeframes:
            print(f"\n生成 {tf} K 线...")
            if tf == base_timeframe:
                df = base_df
            else:
                df = self.resample_kline(base_df, tf)
            
            if save_csv:
                self.save_to_csv(df, symbol, tf)
            
            if save_db:
                self.save_to_db(df)
            
            results[tf] = df
            print(f"{tf} K 线数量：{len(df)} 条")
        
        return results


# 示例使用
if __name__ == '__main__':
    dm = DataManager()
    
    # 下载黄金数据（最近 1 年）
    end_date = datetime.now().strftime('%Y-%m-%d')
    start_date = (datetime.now() - timedelta(days=365)).strftime('%Y-%m-%d')
    
    data = dm.download_and_save(
        symbol='XAUUSD',
        start_date=start_date,
        end_date=end_date,
        timeframes=['1m', '5m', '15m', '1h'],
        save_csv=True,
        save_db=True
    )
    
    print("\n数据下载完成！")
    for tf, df in data.items():
        print(f"  {tf}: {len(df)} 条 K 线")
