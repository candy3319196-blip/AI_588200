# -*- coding: utf-8 -*-
"""14_platform_xval.py — 在聚宽平台跑三个策略（OOS窗口），取指标与本地对比。"""
import base64
import json
import os
import re
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}
S = requests.Session()
S.headers.update(UA)
with open(os.path.join(ROOT, 'logs', 'jq_session.json')) as f:
    for k, v in json.load(f).items():
        S.cookies.set(k, v)

# 生成真实利好事件列表（2024-07 之后）
good = []
with open(os.path.join(ROOT, 'docs', '政策事件日历.md'), encoding='utf-8') as f:
    for line in f:
        if not line.startswith('| 20'):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 6 or '利好' not in cells[3]:
            continue
        d = cells[0].split('~')[0].split('（')[0].strip()
        try:
            dt = pd_ts = None
            import pandas as pd
            dt = pd.Timestamp(d)
        except Exception:
            continue
        if pd.Timestamp('2024-07-01') <= dt <= pd.Timestamp('2026-12-07'):
            good.append(dt.strftime('%Y-%m-%d'))
good_list = ',\n    '.join(f"'{d}'" for d in sorted(set(good)))

template = open(os.path.join(ROOT, 'joinquant', '588200_strategy_final.py'), encoding='utf-8').read()
template = re.sub(r"GOOD_EVENTS = \[.*?\]", f"GOOD_EVENTS = [\n    {good_list},\n]", template,
                  flags=re.S)

ALGO_ID = '7cce646092d3d6624cff32c0a4253ae6'  # 复用导出用策略ID

results = {}
for strat in ('dual_ma', 'macd', 'donchian'):
    code = template.replace("STRATEGY = 'dual_ma'", f"STRATEGY = '{strat}'")
    code_b64 = base64.b64encode(code.encode('utf-8')).decode()
    data = {
        'algorithm[algorithmId]': ALGO_ID,
        'algorithm[name]': 'dsh_588200_xval',
        'algorithm[accessControl]': '0',
        'algorithm[code]': code_b64,
        'encrType': 'base64',
        'backtest[startTime]': '2024-07-01 00:00:00',
        'backtest[endTime]': '2026-12-07 23:59:59',
        'backtest[baseCapital]': '100000',
        'backtest[frequency]': 'day',
        'backtest[type]': '0',
        'backtest[pyVersion]': '3',
    }
    r = S.post('https://www.joinquant.com/algorithm/index/build', data=data,
               headers={'Referer': f'https://www.joinquant.com/algorithm/index/edit?algorithmId={ALGO_ID}'},
               timeout=60).json()
    print(f'[{strat}] build code={r.get("code")} msg={r.get("msg")}')
    if r.get('code') != '00000':
        continue
    bt_id = r['data'].get('backtestId_') or r['data']['backtestId']
    print(f'[{strat}] backtestId={bt_id} 等待完成...')
    stats = None
    for _ in range(60):
        try:
            sj = S.get('https://www.joinquant.com/algorithm/backtest/stats',
                       params={'backtestId': bt_id}, timeout=30).json()
            d = sj.get('data') or {}
            if d.get('annual_algo_return') is not None:
                stats = d
                break
        except Exception as e:
            print('  stats poll warn:', str(e)[:80])
        time.sleep(5)
    if stats:
        keys = ['algorithm_return', 'annual_algo_return', 'benchmark_return', 'annual_benchmark_return',
                'max_drawdown', 'sharpe', 'sortino', 'alpha', 'beta', 'win_ratio', 'turnover_rate']
        results[strat] = {k: stats.get(k) for k in keys}
        print(f'[{strat}]', {k: stats.get(k) for k in keys})

with open(os.path.join(ROOT, 'output', 'platform_xval.json'), 'w', encoding='utf-8') as f:
    json.dump(results, f, ensure_ascii=False, indent=1)
print('\n[saved] output/platform_xval.json')
