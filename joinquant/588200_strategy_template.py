# -*- coding: utf-8 -*-
"""
588200 科创芯片ETF — 聚宽平台回测脚本（策略库模板）
用法：聚宽 → 我的策略 → 新建策略 → 粘贴本文件 → 回测（日频）。
纪律与本地引擎一致：before_open 时刻仅用昨日及以前数据计算信号，当日开盘价成交，
即"t 日收盘信号 → t+1 开盘成交"，无未来函数。
"""

# 策略选择与参数（在回测页面按需修改）
STRATEGY = 'dual_ma'      # dual_ma | macd | donchian | rsi_mr
FAST, SLOW, TREND_MA = 20, 60, 200
MACD_F, MACD_S, MACD_N = 12, 26, 9
DC_ENTRY, DC_EXIT, DC_ATR_MULT, DC_ATR_N = 55, 20, 3.0, 14
RSI_N, RSI_BUY, RSI_SELL, RSI_REGIME = 2, 10.0, 65.0, 60
COMMISSION = 0.0001        # 单边佣金（可加滑点：改 0.0006）
BENCH = '000300.XSHG'


def initialize(context):
    set_benchmark(BENCH)
    set_option('use_real_price', True)
    set_order_cost(OrderCost(open_tax=0, close_tax=0,
                             open_commission=COMMISSION, close_commission=COMMISSION,
                             min_commission=5), type='fund')
    g.etf = '588200.XSHG'
    g.lookback = max(FAST, SLOW, TREND_MA, MACD_S, DC_ENTRY, DC_ATR_N, RSI_REGIME) + 10
    run_daily(trade, time='before_open')


def trade(context):
    df = attribute_history(g.etf, g.lookback, '1d',
                           ['close', 'high', 'low'], df=True, skip_paused=True)
    if df is None or len(df) < g.lookback - 5:
        return
    target = signal(df)
    order_target_value(g.etf, target * context.portfolio.total_value)


def signal(df):
    c = df['close']
    if STRATEGY == 'dual_ma':
        f = c.rolling(FAST).mean()
        s = c.rolling(SLOW).mean()
        t = c.rolling(TREND_MA).mean()
        on = (f.iloc[-1] > s.iloc[-1]) and (c.iloc[-1] > t.iloc[-1])
    elif STRATEGY == 'macd':
        dif = c.ewm(span=MACD_F, adjust=False).mean() - c.ewm(span=MACD_S, adjust=False).mean()
        dea = dif.ewm(span=MACD_N, adjust=False).mean()
        on = (dif.iloc[-1] > dea.iloc[-1]) and (dif.iloc[-1] > 0)
    elif STRATEGY == 'donchian':
        h = df['high']
        l = df['low']
        up = h.iloc[-DC_ENTRY:-1].max()
        dn = l.iloc[-DC_EXIT:-1].min()
        if context_is_holding():
            # 移动止损：用 g 记录入场后最高价
            g.hh = max(getattr(g, 'hh', 0.0), c.iloc[-2])
            tr = (df['high'] - df['low']).rolling(DC_ATR_N).mean()
            stop = g.hh - DC_ATR_MULT * tr.iloc[-1]
            on = not (c.iloc[-2] < dn or df['low'].iloc[-2] < stop)
        else:
            on = c.iloc[-1] > up
        if on:
            g.hh = max(getattr(g, 'hh', 0.0), c.iloc[-1])
        else:
            g.hh = 0.0
    elif STRATEGY == 'rsi_mr':
        d = c.diff()
        up = d.clip(lower=0).rolling(RSI_N).mean()
        dn = (-d.clip(upper=0)).rolling(RSI_N).mean()
        rsi = 100 * up / (up + dn)
        ma = c.rolling(RSI_REGIME).mean()
        if context_is_holding():
            on = not (rsi.iloc[-1] > RSI_SELL or c.iloc[-1] < ma.iloc[-1])
        else:
            on = (rsi.iloc[-1] < RSI_BUY) and (c.iloc[-1] > ma.iloc[-1])
    else:
        on = False
    return 1.0 if on else 0.0


def context_is_holding():
    """判断当前是否持仓（用全局对象记录，避免 context 依赖）。"""
    return getattr(g, 'holding', False)


def before_trading_start(context):
    pos = context.portfolio.positions.get(g.etf)
    g.holding = pos is not None and pos.closeable_amount > 0
