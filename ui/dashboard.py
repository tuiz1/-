"""
加密货币交易系统 - Streamlit 实时监控面板

使用方法:
    streamlit run ui/dashboard.py
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timezone

from config.settings import settings
from data import store
from data.models import Candle, Order, SignalLog, Position, EquitySnapshot


st.set_page_config(
    page_title="加密货币交易系统",
    page_icon="📊",
    layout="wide",
)

st.title("📊 加密货币交易系统")
st.caption(f"交易所: {settings.exchange_id} | 数据库: {settings.database_url}")


# ============================================================
# 侧边栏 — 控制面板
# ============================================================

with st.sidebar:
    st.header("控制面板")

    symbol = st.selectbox(
        "交易对",
        ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT"],
    )
    timeframe = st.selectbox("K线周期", ["1m", "5m", "15m", "1h", "4h", "1d"])

    st.divider()

    if st.button("🔄 刷新数据", use_container_width=True):
        st.rerun()

    st.caption(f"上次刷新: {datetime.now().strftime('%H:%M:%S')}")


# ============================================================
# 数据加载（带缓存）
# ============================================================

@st.cache_data(ttl=30)
def load_candles(symbol: str, timeframe: str, limit: int = 200):
    """从数据库加载K线数据"""
    async def _load():
        await store.init_db()
        result = await store.get_candles(symbol, timeframe, limit=limit)
        await store.close_db()
        return result
    return asyncio.run(_load())


@st.cache_data(ttl=10)
def load_positions():
    """加载当前持仓"""
    async def _load():
        await store.init_db()
        result = await store.get_positions()
        await store.close_db()
        return result
    return asyncio.run(_load())


@st.cache_data(ttl=10)
def load_recent_signals(limit: int = 30):
    """加载最近信号"""
    async def _load():
        await store.init_db()
        result = await store.get_recent_signals(limit=limit)
        await store.close_db()
        return result
    return asyncio.run(_load())


@st.cache_data(ttl=10)
def load_recent_orders(limit: int = 30):
    """加载最近订单"""
    async def _load():
        await store.init_db()
        result = await store.get_open_orders()
        await store.close_db()
        return result
    return asyncio.run(_load())


@st.cache_data(ttl=30)
def load_equity_curve(limit: int = 365):
    """加载净值曲线"""
    async def _load():
        await store.init_db()
        result = await store.get_equity_curve(limit=limit)
        await store.close_db()
        return result
    return asyncio.run(_load())


# ============================================================
# 第一行: 关键指标卡片
# ============================================================

candles = load_candles(symbol, timeframe)
positions = load_positions()
signals = load_recent_signals()

col1, col2, col3, col4, col5 = st.columns(5)

if candles:
    latest = candles[-1]
    prev = candles[-2] if len(candles) > 1 else latest
    price_change = latest.close - prev.close
    price_change_pct = (price_change / prev.close) * 100 if prev.close else 0

    col1.metric(
        f"{symbol} 最新价",
        f"${latest.close:,.2f}",
        f"{price_change_pct:+.2f}%",
        delta_color="normal",
    )
    col2.metric("最高价", f"${latest.high:,.2f}")
    col3.metric("最低价", f"${latest.low:,.2f}")
    col4.metric("成交量", f"{latest.volume:,.2f}")
else:
    col1.metric("价格", "无数据")
    col2.metric("最高", "-")
    col3.metric("最低", "-")
    col4.metric("成交量", "-")

if positions:
    total_upl = sum(p.unrealized_pnl for p in positions)
    total_rpl = sum(p.realized_pnl for p in positions)
    col5.metric(
        "总盈亏",
        f"${total_upl + total_rpl:,.2f}",
        delta=f"未实现: ${total_upl:,.2f}  已实现: ${total_rpl:,.2f}",
    )
else:
    col5.metric("总盈亏", "$0.00")

st.divider()

# ============================================================
# 第二行: K线图 + 持仓表
# ============================================================

chart_col, pos_col = st.columns([3, 1])

with chart_col:
    st.subheader(f"📈 {symbol} · {timeframe} K线图")

    if candles:
        df = pd.DataFrame([{
            "时间": c.open_time,
            "开盘": c.open,
            "最高": c.high,
            "最低": c.low,
            "收盘": c.close,
            "成交量": c.volume,
        } for c in candles])

        fig = go.Figure()

        # K线图
        fig.add_trace(go.Candlestick(
            x=df["时间"],
            open=df["开盘"],
            high=df["最高"],
            low=df["最低"],
            close=df["收盘"],
            name="价格",
            increasing_line_color="#26a69a",
            decreasing_line_color="#ef5350",
        ))

        # 成交量柱状图
        fig.add_trace(go.Bar(
            x=df["时间"],
            y=df["成交量"],
            name="成交量",
            marker_color="rgba(128,128,128,0.3)",
            yaxis="y2",
        ))

        fig.update_layout(
            xaxis=dict(title="时间", rangeslider=dict(visible=False)),
            yaxis=dict(title="价格 (USDT)"),
            yaxis2=dict(
                title="成交量",
                overlaying="y",
                side="right",
                showgrid=False,
            ),
            height=450,
            margin=dict(l=0, r=0, t=0, b=0),
            template="plotly_dark",
            showlegend=False,
        )

        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("暂无数据，请先运行 'python main.py generate' 生成模拟数据。")

with pos_col:
    st.subheader("💼 当前持仓")

    if positions:
        pos_data = []
        for p in positions:
            pos_data.append({
                "交易对": p.symbol,
                "持仓量": f"{p.quantity:.6f}",
                "均价": f"${p.avg_price:,.2f}",
                "现价": f"${p.current_price:,.2f}",
                "浮动盈亏": f"${p.unrealized_pnl:,.2f}",
            })
        pos_df = pd.DataFrame(pos_data)
        st.dataframe(pos_df, use_container_width=True, hide_index=True)
    else:
        st.info("暂无持仓")

    st.divider()

    # 信号统计
    st.subheader("🔔 信号统计")

    action_names = {
        "generated": "已生成",
        "approved": "已批准",
        "rejected": "已拒绝",
        "executed": "已执行",
        "expired": "已过期",
    }

    if signals:
        signal_counts = {}
        for s in signals:
            signal_counts[s.action] = signal_counts.get(s.action, 0) + 1

        for action, count in signal_counts.items():
            color = {
                "generated": "blue",
                "approved": "green",
                "rejected": "red",
                "executed": "orange",
                "expired": "gray",
            }.get(action, "black")
            label = action_names.get(action, action)
            st.metric(f":{color}[{label}]", count)
    else:
        st.caption("暂无信号")

st.divider()

# ============================================================
# 第三行: 信号日志 + 订单列表
# ============================================================

sig_col, ord_col = st.columns(2)

direction_names = {"long": "做多", "short": "做空", "close": "平仓"}

with sig_col:
    st.subheader("📋 信号日志")
    if signals:
        sig_data = []
        for s in signals[:20]:
            sig_data.append({
                "时间": s.created_at.strftime("%m-%d %H:%M") if s.created_at else "-",
                "策略": s.strategy,
                "交易对": s.symbol,
                "方向": direction_names.get(s.direction, s.direction),
                "置信度": f"{s.confidence:.0%}",
                "状态": action_names.get(s.action, s.action),
                "原因": (s.reject_reason or s.reason or "")[:40],
            })
        st.dataframe(pd.DataFrame(sig_data), use_container_width=True, hide_index=True)
    else:
        st.info("暂无信号。请运行策略来生成信号。")

with ord_col:
    st.subheader("📝 订单记录")
    orders = load_recent_orders()

    side_names = {"buy": "买入", "sell": "卖出"}
    status_names = {"open": "待成交", "filled": "已成交", "canceled": "已取消", "rejected": "已拒绝"}

    if orders:
        ord_data = []
        for o in orders[:20]:
            ord_data.append({
                "ID": o.id,
                "交易对": o.symbol,
                "方向": side_names.get(o.side, o.side),
                "类型": "市价" if o.order_type == "market" else "限价",
                "数量": f"{o.amount:.4f}",
                "已成交": f"{o.filled:.4f}",
                "状态": status_names.get(o.status, o.status),
            })
        st.dataframe(pd.DataFrame(ord_data), use_container_width=True, hide_index=True)
    else:
        st.info("暂无订单")

st.divider()

# ============================================================
# 第四行: 净值曲线
# ============================================================

st.subheader("💰 净值曲线")
equity_data = load_equity_curve()

if equity_data:
    eq_df = pd.DataFrame([{
        "日期": e.timestamp,
        "净值": e.total_equity,
    } for e in reversed(equity_data)])

    fig_eq = go.Figure()
    fig_eq.add_trace(go.Scatter(
        x=eq_df["日期"],
        y=eq_df["净值"],
        mode="lines",
        fill="tozeroy",
        name="净值",
        line=dict(color="#26a69a", width=2),
        fillcolor="rgba(38, 166, 154, 0.1)",
    ))

    if len(eq_df) > 0 and eq_df["净值"].iloc[0] > 0:
        fig_eq.add_hline(
            y=eq_df["净值"].iloc[0],
            line_dash="dash",
            line_color="gray",
            annotation_text="初始资金",
        )

    fig_eq.update_layout(
        height=300,
        margin=dict(l=0, r=0, t=0, b=0),
        template="plotly_dark",
        showlegend=False,
    )

    st.plotly_chart(fig_eq, use_container_width=True)
else:
    st.info("暂无净值数据。执行交易或回测后将生成净值曲线。")

# ============================================================
# 底部
# ============================================================

st.divider()
st.caption(
    "加密货币交易系统 | "
    f"交易所: {settings.exchange_id} | "
    f"测试网: {'是' if settings.exchange_testnet else '否'}"
)
