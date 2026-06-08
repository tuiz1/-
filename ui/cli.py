"""
交互式命令行 — 用于半自动交易模式。
显示信号并等待用户确认。
"""

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm

from strategy.signal import Signal

console = Console()


async def confirm_signal(signal: Signal) -> bool:
    """
    显示交易信号并等待用户输入 Y/N 确认。

    返回 True 表示确认执行，False 表示拒绝。
    """
    direction_text = {
        "long": "[green]做多[/green]",
        "short": "[red]做空[/red]",
        "close": "[yellow]平仓[/yellow]",
    }.get(signal.direction, signal.direction)

    price_str = f"@{signal.price:.2f}" if signal.price else "@市价"

    # 构建显示面板
    panel_content = (
        f"方向:     {direction_text}\n"
        f"交易对:   {signal.symbol}\n"
        f"价格:     {price_str}\n"
        f"置信度:   {signal.confidence:.0%}\n"
        f"原因:     {signal.reason}\n"
        f"策略:     {signal.strategy}\n"
        f"仓位:     {signal.amount_pct:.0%} 资金\n"
    )

    if signal.stop_loss:
        panel_content += f"止损价:   {signal.stop_loss:.2f}\n"
    if signal.take_profit:
        panel_content += f"止盈价:   {signal.take_profit:.2f}\n"

    console.print()
    console.print(Panel.fit(
        panel_content,
        title="[bold]交易信号[/bold]",
        border_style="cyan",
    ))

    # 等待确认
    try:
        confirmed = Confirm.ask(
            "是否执行此交易?",
            default=False,
        )
        return confirmed
    except (KeyboardInterrupt, EOFError):
        return False


def display_order_result(order: dict) -> None:
    """显示订单执行结果"""
    status_text = {
        "closed": "已成交",
        "filled": "已成交",
        "open": "待成交",
        "canceled": "已取消",
        "rejected": "已拒绝",
    }
    status_color = {
        "closed": "green",
        "filled": "green",
        "open": "yellow",
        "canceled": "dim",
        "rejected": "red",
    }

    status = order.get("status", "")
    console.print(
        f"  订单 [{status_color.get(status, 'white')}]"
        f"{status_text.get(status, status)}[/{status_color.get(status, 'white')}] "
        f"| ID={order.get('id', 'N/A')} "
        f"| 成交={order.get('filled', 0)} "
        f"| 金额={order.get('cost', 'N/A')}"
    )


def display_rejection(reason: str) -> None:
    """显示风控拒绝信息"""
    console.print(f"  [red]已拦截:[/red] {reason}")


def display_position_summary(positions: dict) -> None:
    """显示当前持仓摘要"""
    if not positions.get("positions"):
        console.print("  [dim]暂无持仓[/dim]")
        return

    for sym, pos in positions["positions"].items():
        pnl_color = "green" if pos["unrealized_pnl"] >= 0 else "red"
        console.print(
            f"  {sym}: 持仓={pos['quantity']:.6f} "
            f"均价={pos['avg_price']:.2f} 现价={pos['current_price']:.2f} "
            f"浮动盈亏=[{pnl_color}]{pos['unrealized_pnl']:.2f}[/{pnl_color}]"
        )
    console.print(
        f"  总盈亏: {positions['total_pnl']:.2f} "
        f"(已实现: {positions['realized_pnl']:.2f})"
    )
