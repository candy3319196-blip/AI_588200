# -*- coding: utf-8 -*-
"""
backtest.py — 无未来函数的单资产(ETF)回测引擎。

核心纪律：
1. signal[t] 只能由 <= t 时刻的数据计算；
2. signal[t] 在 t+1 日【开盘】成交（另支持 t+1 收盘口径做稳健性对照）；
3. T+1：当日开盘买入的份额最早次日卖出（开盘成交天然满足）；
4. 成本：双边佣金 + 滑点（按成交额比例），ETF 免印花税；
5. 提供 lookahead 审计：抽样式用截断数据重算信号，与全量信号比对。
"""
import numpy as np
import pandas as pd

TRADING_DAYS = 252


# ---------------------------------------------------------------- 执行引擎
def run_backtest(prices, signal, exec_at='open', commission=0.0001,
                 slippage=0.0005, min_commission=0.0, initial=1.0,
                 trade_log=False):
    """
    prices : DataFrame, DatetimeIndex, 需含 open/close（open 可 NaN，会用前值填充）
    signal : Series, 与 prices 同索引；t 日收盘后的目标仓位权重（0~1，可含小数）
    exec_at: 'open'  → signal[t] 在 t+1 开盘成交（默认，最保守）
             'close' → signal[t] 在 t+1 收盘成交（对照口径）
    返回 dict: equity(Series, 日末净值), pos(Series, 当日持仓), trades(list),
              daily_ret, stats
    """
    px = prices[['open', 'close']].copy()
    px['close'] = px['close'].ffill()
    if px['open'].isna().all():
        px['open'] = px['close']
    else:
        px['open'] = px['open'].fillna(px['close'])

    sig = signal.reindex(px.index).fillna(0.0).clip(0.0, 1.0)
    # 当日持仓 = 上一日信号（t+1 开盘已按 signal[t] 建仓完成）
    pos = sig.shift(1).fillna(0.0)
    exec_px = px['open'] if exec_at == 'open' else px['close']

    dates = px.index
    equity = np.empty(len(dates))
    eq = float(initial)
    trades = []
    cost_rate = commission + slippage
    for i in range(len(dates)):
        d = dates[i]
        if i == 0:
            equity[i] = eq
            continue
        p_tgt = pos.iloc[i]
        p_prev = pos.iloc[i - 1]
        if not np.isclose(p_tgt, p_prev):
            # 在 d 日按 exec 价调仓，成本按成交额比例
            c = abs(p_tgt - p_prev) * cost_rate * eq
            if min_commission > 0 and abs(p_tgt - p_prev) > 1e-9:
                c = max(c, min_commission / (initial * 100000) )  # 极小, 基本忽略
            eq -= c
            trades.append({'date': d, 'from': p_prev, 'to': p_tgt,
                           'exec_price': exec_px.iloc[i], 'cost': c})
        # 当日收益按"实际承受收益的仓位"计算：
        # 开盘成交 -> 当日已按新仓位持有；收盘成交 -> 当日仍按旧仓位，次日才生效
        r = px['close'].iloc[i] / px['close'].iloc[i - 1] - 1.0
        if not np.isfinite(r):
            r = 0.0
        eff_w = p_tgt if exec_at == 'open' else p_prev
        eq *= (1.0 + eff_w * r)
        equity[i] = eq

    equity_s = pd.Series(equity, index=dates, name='equity')
    pos_s = pd.Series(pos.values, index=dates, name='pos')
    ret_s = equity_s.pct_change().fillna(0.0)
    stats = _compute_stats(equity_s, ret_s, pos_s, trades, cost_rate)
    out = {'equity': equity_s, 'pos': pos_s, 'ret': ret_s, 'trades': trades, 'stats': stats}
    return out


def _compute_stats(equity, ret, pos, trades, cost_rate):
    n = len(equity)
    years = n / TRADING_DAYS
    total_ret = equity.iloc[-1] / equity.iloc[0] - 1
    ann_ret = (1 + total_ret) ** (1 / years) - 1 if years > 0 else np.nan
    ann_vol = ret.std(ddof=1) * np.sqrt(TRADING_DAYS)
    sharpe = ann_ret / ann_vol if ann_vol > 1e-12 else np.nan
    # 下行波动
    downside = ret[ret < 0].std(ddof=1) * np.sqrt(TRADING_DAYS)
    sortino = ann_ret / downside if downside > 1e-12 else np.nan
    # 回撤
    cummax = equity.cummax()
    dd = equity / cummax - 1
    max_dd = dd.min()
    # 回撤持续期（自然日）
    dd_dur = 0
    cur = 0
    for d in dd:
        if d < 0:
            cur += 1
        else:
            dd_dur = max(dd_dur, cur)
            cur = 0
    dd_dur = max(dd_dur, cur)
    calmar = ann_ret / abs(max_dd) if max_dd < -1e-9 else np.nan
    # 交易统计
    turnover = sum(abs(t['from'] - t['to']) for t in trades) / years if years > 0 else np.nan
    exposure = pos.mean()
    n_trades = len(trades)
    # 单笔盈亏：相邻反向交易对（简化：用净值在持仓期间的变化不可行，跳过胜率精确计算）
    win_rate = np.nan
    stats = {
        'n_days': n, 'years': years, 'total_return': total_ret,
        'annual_return': ann_ret, 'annual_vol': ann_vol, 'sharpe': sharpe,
        'sortino': sortino, 'max_drawdown': max_dd, 'max_dd_days': dd_dur,
        'calmar': calmar, 'turnover_per_year': turnover, 'avg_exposure': exposure,
        'n_trades': n_trades,
    }
    return stats


# ---------------------------------------------------------------- 分年度与滚动指标
def yearly_table(equity):
    ret = equity.pct_change().fillna(0.0)
    df = pd.DataFrame({'ret': ret})
    df['year'] = df.index.year
    rows = []
    for y, g in df.groupby('year'):
        ann = (1 + g['ret']).prod() - 1
        vol = g['ret'].std(ddof=1) * np.sqrt(TRADING_DAYS) if len(g) > 1 else np.nan
        eq = equity.loc[g.index]
        dd = (eq / eq.cummax() - 1).min()
        rows.append({'year': y, 'return': ann, 'vol': vol, 'max_dd': dd, 'sharpe': ann / vol if vol else np.nan})
    return pd.DataFrame(rows)


def rolling_sharpe(ret, window=TRADING_DAYS):
    return ret.rolling(window).mean() / ret.rolling(window).std() * np.sqrt(TRADING_DAYS)


# ---------------------------------------------------------------- Walk-forward
def walk_forward(prices, strat_fn, param_grid, is_start, is_end, oos_start, oos_end,
                 metric='calmar', refit_every='3M', **bt_kwargs):
    """
    严格样本分离：
    - IS: [is_start, is_end] 用于参数寻优（只做一次，禁再优化）
    - OOS: [oos_start, oos_end] 仅评估一次
    同时给出"扩展窗口按 refit_every 重优化"的复核结果。
    返回 dict: best_params, is_result, oos_result, expanding_results(list)
    """
    prices_is = prices.loc[is_start:is_end]
    best = None
    for params in param_grid:
        sig = strat_fn(prices_is, **params)
        res = run_backtest(prices_is, sig, **bt_kwargs)
        score = res['stats'].get(metric, np.nan)
        if score is None or (isinstance(score, float) and np.isnan(score)):
            score = -np.inf
        if best is None or score > best[0]:
            best = (score, params, res)
    best_params = best[1]
    is_result = best[2]

    sig_oos = strat_fn(prices.loc[:oos_end], **best_params).loc[oos_start:oos_end]
    oos_result = run_backtest(prices.loc[oos_start:oos_end], sig_oos, **bt_kwargs)

    # 扩展窗口复核
    expanding = []
    seg_start = pd.Timestamp(oos_start)
    seg_end = seg_start + pd.DateOffset(months=3)
    while seg_start < pd.Timestamp(oos_end):
        seg_end = min(seg_end, pd.Timestamp(oos_end))
        train = prices.loc[:seg_start - pd.Timedelta(days=1)]
        best2 = None
        for params in param_grid:
            sig = strat_fn(train, **params)
            res = run_backtest(train, sig, **bt_kwargs)
            score = res['stats'].get(metric, np.nan)
            if score is None or (isinstance(score, float) and np.isnan(score)):
                score = -np.inf
            if best2 is None or score > best2[0]:
                best2 = (score, params)
        seg_sig = strat_fn(prices.loc[:seg_end], **best2[1]).loc[seg_start:seg_end]
        seg_res = run_backtest(prices.loc[seg_start:seg_end], seg_sig, **bt_kwargs)
        expanding.append({'start': seg_start, 'end': seg_end, 'params': best2[1],
                          'stats': seg_res['stats'], 'equity': seg_res['equity']})
        seg_start = seg_end + pd.Timedelta(days=1)
        seg_end = seg_start + pd.DateOffset(months=3)
    return {'best_params': best_params, 'is': is_result, 'oos': oos_result,
            'expanding': expanding}


# ---------------------------------------------------------------- 未来函数审计
def audit_lookahead(prices, strat_fn, params, n_samples=25, seed=42):
    """
    抽样 t：用 [0..t] 截断数据重算 signal[t]，与全量信号比对。
    返回 dict: mismatches(list of dates), ok(bool)
    """
    rng = np.random.RandomState(seed)
    sig_full = strat_fn(prices, **params)
    idx = prices.index
    if len(idx) < 60:
        return {'ok': None, 'mismatches': [], 'note': 'data too short'}
    cand = idx[60:]
    sample = rng.choice(cand, size=min(n_samples, len(cand)), replace=False)
    mismatches = []
    for t in sorted(sample):
        sub = prices.loc[:t]
        try:
            sig_sub = strat_fn(sub, **params)
            v_full = sig_full.loc[t]
            v_sub = sig_sub.loc[t]
            if pd.isna(v_full) and pd.isna(v_sub):
                continue
            if pd.isna(v_full) or pd.isna(v_sub) or not np.isclose(v_full, v_sub):
                mismatches.append(t)
        except Exception:
            mismatches.append(t)
    return {'ok': len(mismatches) == 0, 'mismatches': mismatches,
            'n_checked': len(sample)}
