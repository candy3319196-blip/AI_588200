# -*- coding: utf-8 -*-
"""17_signal_daily.py — 每日收盘后信号卡生成器（读取仓位档案，输出个性化操作卡）。"""
import json
import os
import numpy as np
import pandas as pd
import requests

import strategies as st
from data_loader import load_588200

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, 'state', 'position.json')
CARDS = os.path.join(ROOT, 'output', 'signal_cards')
os.makedirs(CARDS, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'}


def fetch_new_bar():
    """腾讯前复权近240日（拆分后口径与本地一致），返回新增行（date>本地最后一日）。"""
    try:
        r = requests.get('https://web.ifzq.gtimg.cn/appstock/app/fqkline/get',
                         params={'param': 'sh588200,day,2026-06-01,2026-12-31,300,qfq'},
                         headers=UA, timeout=15)
        k = r.json()['data']['sh588200'].get('qfqday') or []
        df = pd.DataFrame(k, columns=['date', 'open', 'close', 'high', 'low', 'volume'])
        for c in ('open', 'close', 'high', 'low', 'volume'):
            df[c] = df[c].astype(float)
        df['date'] = pd.to_datetime(df['date'])
        return df.set_index('date')
    except Exception as e:
        print('[数据源] 腾讯获取失败:', type(e).__name__, str(e)[:100])
        return None


def main():
    import datetime
    etf = load_588200()
    lb = fetch_new_bar()
    if lb is not None:
        lb['volume'] = lb['volume'] * 100  # 腾讯单位=手 -> 份（与聚宽一致）
        new = lb[lb.index > etf.index[-1]]
        if len(new):
            etf = pd.concat([etf, new[['open', 'high', 'low', 'close', 'volume']].assign(money=np.nan)]).sort_index()
            etf.to_csv(os.path.join(ROOT, 'data', 'merged', '588200_daily.csv'), encoding='utf-8-sig')
            print(f'[数据] 已并入新增K线 {len(new)} 根（最新 {new.index[-1].date()}）')
    else:
        print('[数据] 腾讯源不可用，使用本地数据（按用户规则不反复重试）。')

    today = pd.Timestamp(datetime.date.today())
    last = etf.index[-1]
    if last < today and today.weekday() < 5:
        print(f'[提示] 本地数据仅至 {last.date()}，今日K线可能尚未更新（晚间数据源），'
              f'以下信号基于 {last.date()} 收盘。')

    last = etf.index[-1]
    close = etf['close']
    C = close.iloc[-1]
    chg = C / close.iloc[-2] - 1

    # ---- 指标计算 ----
    dif = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    dea = dif.ewm(span=9, adjust=False).mean()
    ma5 = close.rolling(5).mean().iloc[-1]
    ma10 = close.rolling(10).mean().iloc[-1]
    ma20 = close.rolling(20).mean().iloc[-1]
    ma60 = close.rolling(60).mean().iloc[-1]
    ma200 = close.rolling(200).mean().iloc[-1]
    tr = pd.concat([etf['high'] - etf['low'], (etf['high'] - close.shift(1)).abs(),
                    (etf['low'] - close.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean().iloc[-1]
    rv = close.pct_change().rolling(20).std().iloc[-1] * np.sqrt(252)
    vol_scale = float((0.30 / rv).clip(0, 1.0))
    vma5 = etf['volume'].rolling(5).mean()
    vratio = etf['volume'].iloc[-1] / vma5.iloc[-1]
    d = close.diff()
    up = d.clip(lower=0).rolling(2).mean()
    dn = (-d.clip(upper=0)).rolling(2).mean()
    rsi2 = 100 * up / (up + dn)
    dc_entry = etf['high'].iloc[-56:-1].max()
    dc_exit = etf['low'].iloc[-21:-1].min()
    vol20 = close.pct_change().rolling(20).std()
    vmed = vol20.rolling(250).median()
    crash = (C < ma60) and (vol20.iloc[-1] > vmed.iloc[-1])

    # ---- 策略状态 ----
    PARAMS = {
        'MACD': (st.macd_trend, dict(fast=12, slow=26, signal_n=9, zero_filter=False)),
        '双均线': (st.dual_ma, dict(fast=5, slow=60, trend_ma=0, use_trend_filter=False)),
        'Donchian': (st.donchian, dict(entry=55, exit_=20, atr_mult=2.0, atr_n=14)),
    }
    states = {}
    changed = {}
    for name, (fn, p) in PARAMS.items():
        sig = fn(etf, **p)
        cur, prev = int(sig.iloc[-1]), int(sig.iloc[-2])
        states[name] = cur
        if cur != prev:
            changed[name] = cur

    st_json = json.load(open(STATE, encoding='utf-8'))
    pct, cost = st_json['pct'], st_json['cost']
    pnl = C / cost - 1
    macd_on = states['MACD'] == 1

    # 明日（下一交易日）
    nxt = last + pd.Timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += pd.Timedelta(days=1)

    # ---- 一句话 ----
    if 'MACD' in changed:
        one = '★ MACD 今日金叉 → 明日开盘买入' if macd_on else '★ MACD 今日死叉 → 明日开盘卖出'
    elif 'Donchian' in changed:
        one = '★ Donchian 信号变化：' + ('明日开盘买入' if states['Donchian'] == 1 else '明日开盘卖出')
    elif '双均线' in changed:
        one = '★ 双均线信号变化：' + ('明日开盘买入' if states['双均线'] == 1 else '明日开盘卖出')
    elif macd_on and crash:
        one = '继续持有；⚠️ A4 高波下跌段触发 → 加仓冻结'
    elif macd_on:
        one = '继续持有，无操作'
    else:
        one = '空仓等待（MACD 空头），无操作'

    # ---- 短线三条件 ----
    s5_ok = (C < close.iloc[-2]) and (C > ma10) and (vratio < 0.8)
    s1_ok = rsi2.iloc[-1] < 10
    b1_ok = macd_on and s5_ok
    yn = lambda b: '是' if b else '否'
    short_line = ('★ 已触发' if s5_ok else '未触发') + f'（收跌?{yn(C < close.iloc[-2])} | 站上MA10?{yn(C > ma10)} '
    short_line += f'| 量比<0.8?{yn(vratio < 0.8)}，今量比 {vratio:.2f}）'
    if b1_ok:
        short_line += f' → {nxt.date()} 开盘：B1 增持20%做T / S5 买入持3日'
    elif s5_ok:
        short_line += f' → {nxt.date()} 开盘：S5 买入持3日（无底仓时）'

    # ---- 特别注意 ----
    warns = []
    if crash:
        warns.append('A4 高波下跌段：价<MA60 且波动>中位 → 不加仓、不接刀，等解除')
    if abs(ma5 - ma60) / ma60 < 0.02 and not macd_on:
        warns.append(f'双均线逼近金叉（MA5={ma5:.3f} vs MA60={ma60:.3f}），站上即转多')
    if macd_on:
        warns.append('离场信号：MACD 死叉（信号卡每日重算）或收盘破 20日新低')
    ev_note = []
    with open(os.path.join(ROOT, 'docs', '政策事件日历.md'), encoding='utf-8') as f:
        for line in f:
            if not line.startswith('| 20'):
                continue
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if len(cells) < 6:
                continue
            dd = cells[0].split('~')[0].split('（')[0].strip()
            try:
                dt = pd.Timestamp(dd)
            except Exception:
                continue
            if (last - dt).days <= 10:
                ev_note.append(f'{dt.date()}[{cells[3]}] {cells[1].split("（")[0][:18]}')
    if ev_note:
        warns.append('事件窗口：' + '；'.join(ev_note[-2:]))

    # ---- 异动检测 ----
    if abs(chg) >= 0.07:
        warns.append(f'⚠️ 今日异动 {chg:+.1%}（≥7%），建议与我做一次详细评估')

    # ---- 组装卡片（Markdown 友好排版，适配 PushPlus 手机显示）----
    L = []
    L.append(f"**📋 588200 信号卡 · {last.date()} 收盘 {C:.3f}（{chg:+.2%}）**")
    L.append('')
    L.append(f"**一句话**：{one}")
    L.append('')
    L.append(f"**持仓**：{pct:.0%} · 成本 {cost:.3f} · 现价 {C:.3f} · 浮盈 {pnl:+.1%}")
    L.append(f"**目标仓位**：{vol_scale:.0%}（波动率目标30%，当前20日波动 {rv:.0%}）")
    L.append('')
    L.append(f"**{nxt.date()} 盯这 3 条线**（收盘确认，次日开盘执行）")
    L.append(f"- {ma60:.3f}（MA60）— 站上 → 解除加仓冻结")
    L.append(f"- {cost * 0.9:.3f}（成本-10%）— 跌破 → 止损")
    L.append(f"- {dc_exit:.3f}（20日新低）— 跌破 → 清仓")
    L.append('')
    L.append(f"**短线三条件**：{short_line}")
    L.append(f"**S1 超卖**：{'★触发' if s1_ok else '未触发'}（RSI2 {rsi2.iloc[-1]:.0f}，<10 才触发）")
    L.append('')
    L.append('**⚠️ 特别注意**')
    for w in warns:
        L.append(f"- {w}")
    L.append('- 避坑：急涨不追 · 急跌不接刀 · 放量突破不碰 · 利空不恐慌卖')

    # ---- 消息面（来自 state/news_today.json，由每日新闻评估生成）----
    news_path = os.path.join(ROOT, 'state', 'news_today.json')
    if os.path.exists(news_path):
        try:
            nd = json.load(open(news_path, encoding='utf-8'))
            if nd.get('date') == str(last.date()):
                L.append('')
                L.append(f"**消息面**：净情绪 {nd.get('score', 0):+d}（{'偏多' if nd.get('score', 0) > 0 else '偏空' if nd.get('score', 0) < 0 else '中性'}）")
                for it in nd.get('items', [])[:4]:
                    tag = {'1': '利好', '-1': '利空'}.get(str(it.get('sentiment')), '中性')
                    L.append(f"- [{tag}·{it.get('cat', '')}] {it.get('title', '')[:30]}")
                for be in nd.get('big_events', [])[:2]:
                    L.append(f"- ⚠️ 重大关注：{be[:40]}")
                if nd.get('summary'):
                    L.append(f"- 综合：{nd['summary'][:54]}")
        except Exception:
            pass

    L.append('')
    L.append('（收盘确认、次日开盘执行；本卡不构成投资建议）')

    card = '\n'.join(L)
    print(card)
    with open(os.path.join(CARDS, f'信号卡_{last.date()}.md'), 'w', encoding='utf-8') as f:
        f.write(card)

    # ---- PushPlus 推送 ----
    push_cfg = os.path.join(ROOT, 'state', 'push_config.json')
    if os.path.exists(push_cfg):
        try:
            cfg = json.load(open(push_cfg, encoding='utf-8'))
            if cfg.get('service') == 'pushplus' and cfg.get('token'):
                payload = {'token': cfg['token'],
                           'title': f'588200 信号卡 · {last.date()}',
                           'content': card, 'template': 'markdown'}
                r = requests.post('https://www.pushplus.plus/send', json=payload, timeout=20)
                print('[推送] PushPlus:', r.status_code, r.text[:150])
        except Exception as e:
            print('[推送] 失败:', str(e)[:150])


if __name__ == '__main__':
    main()
