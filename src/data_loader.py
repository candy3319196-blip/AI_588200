# -*- coding: utf-8 -*-
"""data_loader.py — 统一加载聚宽/新浪数据。"""
import os
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_jq(name):
    """聚宽 CSV：第一列为日期索引。"""
    p = os.path.join(ROOT, 'data', 'jq', name)
    df = pd.read_csv(p, index_col=0, parse_dates=True)
    df.index.name = 'date'
    return df


def load_sina(name):
    """新浪 CSV：有 date 列。"""
    p = os.path.join(ROOT, 'data', 'sina', name)
    df = pd.read_csv(p, parse_dates=['date']).set_index('date')
    return df


def load_merged(name):
    """合并标准数据集（聚宽前复权+新浪尾部）。"""
    p = os.path.join(ROOT, 'data', 'merged', name)
    df = pd.read_csv(p, index_col=0, parse_dates=True)
    df.index.name = 'date'
    return df


def load_588200(prefer='merged'):
    """588200 前复权日线：优先合并数据集。"""
    if prefer == 'merged':
        try:
            return load_merged('588200_daily.csv').sort_index()
        except Exception:
            pass
    try:
        df = load_jq('588200_pre.csv')
        df = df.dropna(subset=['close'])
        return df.sort_index()
    except Exception:
        df = load_sina('588200_etf_sina.csv')
        df = df.rename(columns={'amount': 'money'})
        return df[['open', 'high', 'low', 'close', 'volume', 'money']]


def load_series(name_jq, name_sina):
    """优先合并数据集，其次 jq，最后新浪。"""
    merged_map = {'000685.csv': '000685_daily.csv',
                  '000300.csv': '000300_daily.csv',
                  '000688.csv': '000688_daily.csv'}
    if name_jq in merged_map:
        try:
            return load_merged(merged_map[name_jq]).sort_index()
        except Exception:
            pass
    try:
        return load_jq(name_jq).sort_index()
    except Exception:
        return load_sina(name_sina).sort_index()
