# -*- coding: utf-8 -*-
"""08_build_dataset.py — 构建回测标准数据集（聚宽前复权 + 新浪尾部补齐），并检测拆分。"""
import os
import numpy as np
import pandas as pd

from data_loader import load_jq, load_sina

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'merged')
os.makedirs(OUT, exist_ok=True)


def build_etf():
    jq = load_jq('588200_pre.csv')
    jq = jq.dropna(subset=['close']).sort_index()
    sina = load_sina('588200_etf_sina.csv').sort_index()
    sina = sina[['open', 'high', 'low', 'close', 'volume', 'amount']].rename(columns={'amount': 'money'})
    # 注：新浪成交量单位与聚宽一致（份），无需换算
    # 拆分检测：新浪(未复权) / 聚宽(前复权) 比值变化
    ov = jq.index.intersection(sina.index)
    ratio = sina.loc[ov, 'close'] / jq.loc[ov, 'close']
    print('sina/jq close 比值: 最近=', round(ratio.iloc[-1], 4),
          ' 最大=', round(ratio.max(), 4), ' 最小=', round(ratio.min(), 4))
    # 找拆分日：比值从>1.5跳变到~1
    jump = (ratio.diff().abs())
    if jump.max() > 0.3:
        split_date = jump.idxmax()
        print('检测到拆分/折算跳变日:', split_date.date(), ' 跳变前比值=', round(ratio.loc[:split_date].iloc[-2], 3),
              ' 跳变后比值=', round(ratio.loc[split_date], 3))
    # 尾部补齐（12-05之后的新浪行；jq 基准=前复权，拆分后新浪原始价与之一致）
    tail = sina[sina.index > jq.index[-1]]
    merged = pd.concat([jq, tail[['open', 'high', 'low', 'close', 'volume', 'money']]])
    merged = merged.sort_index()
    merged.to_csv(os.path.join(OUT, '588200_daily.csv'), encoding='utf-8-sig')
    print('[OK] 588200_daily.csv:', merged.shape, merged.index[0].date(), '->', merged.index[-1].date())


def build_index(jq_name, sina_name, out_name):
    jq = load_jq(jq_name).sort_index()
    sina = load_sina(sina_name).sort_index()[['open', 'high', 'low', 'close', 'volume']]
    sina['money'] = np.nan
    tail = sina[sina.index > jq.index[-1]]
    merged = pd.concat([jq, tail[['open', 'high', 'low', 'close', 'volume', 'money']]])
    merged = merged.sort_index()
    merged.to_csv(os.path.join(OUT, out_name), encoding='utf-8-sig')
    print(f'[OK] {out_name}:', merged.shape, merged.index[0].date(), '->', merged.index[-1].date())


build_etf()
build_index('000685.csv', 'sh000685_sina.csv', '000685_daily.csv')
build_index('000300.csv', 'sh000300_sina.csv', '000300_daily.csv')
build_index('000688.csv', 'sh000688_sina.csv', '000688_daily.csv')
print('done')
