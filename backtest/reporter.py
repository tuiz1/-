"""
回测报告生成器 — 终端输出和文件保存。
"""

from rich.console import Console
from rich.table import Table
from rich.panel import Panel


def print_report(result: dict) -> None:
    """
    在终端打印格式化的回测报告。

    参数:
        result: BacktestEngine.run() 返回的字典，
                包含 'metrics', 'trades', 'equity_curve', 'signals_count'。
    """
    console = Console()
    m = result["metrics"]
    trades = result.get("trades", [])

    console.print()
    console.print(Panel.fit("[bold]回测结果[/bold]", border_style="cyan"))

    # --- 收益概况 ---
    perf_table = Table(title="收益概况")
    perf_table.add_column("指标", style="cyan")
    perf_table.add_column("数值", justify="right")

    perf_table.add_row("初始资金", f"${m['initial_capital']:,.2f}")
    perf_table.add_row("最终权益", f"${m['final_equity']:,.2f}")

    pnl_color = "green" if m["total_pnl"] >= 0 else "red"
    perf_table.add_row("总盈亏", f"[{pnl_color}]${m['total_pnl']:,.2f}[/{pnl_color}]")
    perf_table.add_row("总收益率", f"[{pnl_color}]{m['total_return_pct']:.2f}%[/{pnl_color}]")
    perf_table.add_row("年化收益率", f"{m['annualized_return_pct']:.2f}%")
    perf_table.add_row("最大回撤", f"[red]{m['max_drawdown_pct']:.2f}%[/red]")

    console.print(perf_table)

    # --- 风险指标 ---
    risk_table = Table(title="风险调整指标")
    risk_table.add_column("指标", style="cyan")
    risk_table.add_column("数值", justify="right")

    s_color = "green" if m["sharpe_ratio"] >= 1 else ("yellow" if m["sharpe_ratio"] >= 0 else "red")
    risk_table.add_row("夏普比率", f"[{s_color}]{m['sharpe_ratio']:.3f}[/{s_color}]")
    risk_table.add_row("索提诺比率", f"{m['sortino_ratio']:.3f}")
    risk_table.add_row("卡玛比率", f"{m['calmar_ratio']:.3f}")

    console.print(risk_table)

    # --- 交易分析 ---
    trade_table = Table(title="交易分析")
    trade_table.add_column("指标", style="cyan")
    trade_table.add_column("数值", justify="right")

    trade_table.add_row("总交易次数", str(m["total_trades"]))
    trade_table.add_row("盈利次数", f"[green]{m['winning_trades']}[/green]")
    trade_table.add_row("亏损次数", f"[red]{m['losing_trades']}[/red]")
    trade_table.add_row("胜率", f"{m['win_rate_pct']:.1f}%")
    trade_table.add_row("平均盈利", f"[green]${m['avg_win']:,.2f}[/green]")
    trade_table.add_row("平均亏损", f"[red]${m['avg_loss']:,.2f}[/red]")
    trade_table.add_row("盈亏比", str(m["profit_factor"]))
    trade_table.add_row("期望值", f"${m['expectancy']:,.2f}")
    trade_table.add_row("最大连胜", str(m["max_consecutive_wins"]))
    trade_table.add_row("最大连亏", str(m["max_consecutive_losses"]))
    trade_table.add_row("总手续费", f"${m['total_fees']:,.2f}")

    console.print(trade_table)

    # --- 最近交易记录 ---
    if trades:
        recent = trades[-10:]
        rt_table = Table(title=f"最近 {len(recent)} 笔交易")
        rt_table.add_column("时间", style="dim")
        rt_table.add_column("交易对", style="cyan")
        rt_table.add_column("方向")
        rt_table.add_column("入场价", justify="right")
        rt_table.add_column("出场价", justify="right")
        rt_table.add_column("盈亏", justify="right")

        side_names = {"buy": "买入", "sell": "卖出"}

        for t in recent:
            pnl_c = "green" if t["pnl"] >= 0 else "red"
            rt_table.add_row(
                str(t["timestamp"])[:16] if t.get("timestamp") else "-",
                t["symbol"],
                side_names.get(t.get("side", ""), t.get("side", "-")),
                f"{t['entry_price']:.2f}",
                f"{t['exit_price']:.2f}",
                f"[{pnl_c}]${t['pnl']:.2f}[/{pnl_c}]",
            )
        console.print(rt_table)

    # --- 信号统计 ---
    broker = result.get("broker_stats", {})
    console.print(f"\n  策略信号数: {result.get('signals_count', 0)}")
    console.print(f"  模拟成交数: {broker.get('trade_count', 0)}")
    console.print(f"  滑点成本: ${broker.get('total_slippage_cost', 0):.2f}")


def save_report(result: dict, filepath: str) -> None:
    """保存回测报告为文本文件"""
    m = result["metrics"]
    lines = [
        "=" * 50,
        "回测报告",
        "=" * 50,
        "",
        f"初始资金: ${m['initial_capital']:,.2f}",
        f"最终权益: ${m['final_equity']:,.2f}",
        f"总盈亏: ${m['total_pnl']:,.2f} ({m['total_return_pct']:.2f}%)",
        f"年化收益率: {m['annualized_return_pct']:.2f}%",
        f"最大回撤: {m['max_drawdown_pct']:.2f}%",
        f"夏普比率: {m['sharpe_ratio']:.3f}",
        f"索提诺比率: {m['sortino_ratio']:.3f}",
        f"卡玛比率: {m['calmar_ratio']:.3f}",
        "",
        f"总交易次数: {m['total_trades']}",
        f"胜率: {m['win_rate_pct']:.1f}%",
        f"盈亏比: {m['profit_factor']}",
        f"期望值: ${m['expectancy']:,.2f}",
        f"平均盈利: ${m['avg_win']:,.2f}",
        f"平均亏损: ${m['avg_loss']:,.2f}",
        f"最大连胜: {m['max_consecutive_wins']}",
        f"最大连亏: {m['max_consecutive_losses']}",
        f"总手续费: ${m['total_fees']:,.2f}",
        "",
        "=" * 50,
        "交易明细",
        "=" * 50,
    ]

    for t in result.get("trades", []):
        lines.append(
            f"  {str(t.get('timestamp',''))[:16]} | {t['symbol']} "
            f"入场={t['entry_price']:.2f} 出场={t['exit_price']:.2f} "
            f"盈亏=${t['pnl']:.2f}"
        )

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    from loguru import logger
    logger.info(f"报告已保存到 {filepath}")
