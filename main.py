"""
加密货币交易系统 — 统一命令行入口

用法:
    # 数据采集
    python main.py collect --symbols BTC/USDT --timeframe 1h --days 7
    python main.py generate --symbols BTC/USDT --timeframe 1h --days 30
    python main.py list --symbols BTC/USDT --timeframe 1h

    # 实盘交易
    python main.py run --strategy ma_cross --symbols BTC/USDT
    python main.py run --strategy ma_cross --symbols BTC/USDT --mode auto

    # 回测
    python main.py backtest --strategy ma_cross --symbols BTC/USDT --from 2024-01-01 --to 2024-12-31

    # 面板
    python main.py dashboard
"""

import asyncio
import os
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from config.settings import settings
from utils.logger import setup_logging, get_logger
from data import store
from data.collector import fetch_historical_candles, generate_mock_candles

# 修复 Windows 终端 Unicode 编码问题
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

app = typer.Typer(
    name="ctrade",
    help="[bold cyan]加密货币量化交易系统[/bold cyan]",
    add_completion=False,
)
console = Console()
logger = get_logger(__name__)


# ============================================================
# collect — 从交易所拉取真实数据
# ============================================================

@app.command("collect")
def collect(
    symbols: str = typer.Option(
        "BTC/USDT", "--symbols", "-s", help="交易对，逗号分隔"
    ),
    timeframe: str = typer.Option(
        "1h", "--timeframe", "-t", help="K线周期 (1m,5m,15m,1h,4h,1d)"
    ),
    days: int = typer.Option(
        7, "--days", "-d", help="拉取多少天的历史数据"
    ),
    exchange: str = typer.Option(
        "binance", "--exchange", "-e", help="交易所ID (binance, okx, bybit, ...)"
    ),
):
    """
    从交易所拉取真实K线数据并存入本地数据库。

    需要网络能访问交易所API。
    如果被墙，请先在 .env 中设置 HTTP_PROXY。
    """
    setup_logging()

    async def _collect():
        await store.init_db()

        symbol_list = [s.strip() for s in symbols.split(",")]

        for sym in symbol_list:
            try:
                candles = await fetch_historical_candles(
                    symbol=sym,
                    timeframe=timeframe,
                    since_days=days,
                    exchange_id=exchange,
                )
            except ConnectionError as e:
                console.print(f"\n[red]✗ 连接失败:[/red] {e}")
                console.print(
                    "\n[yellow]解决方案:[/yellow]\n"
                    "  1. 在 .env 中设置代理: HTTP_PROXY=http://127.0.0.1:7890\n"
                    f"  2. 使用模拟数据: [cyan]python main.py generate -s {sym} -t {timeframe} -d {days}[/cyan]"
                )
                raise typer.Exit(code=1)

            count = await store.save_candles(candles)
            total = await store.get_candle_count(sym, timeframe)

            console.print(
                f"[green]✓[/green] {sym} {timeframe}: "
                f"新增 {count} 根K线 (数据库共 {total} 根)"
            )

        await store.close_db()

    asyncio.run(_collect())


# ============================================================
# generate — 生成模拟数据
# ============================================================

@app.command("generate")
def generate(
    symbols: str = typer.Option(
        "BTC/USDT", "--symbols", "-s", help="交易对，逗号分隔"
    ),
    timeframe: str = typer.Option(
        "1h", "--timeframe", "-t", help="K线周期"
    ),
    days: int = typer.Option(
        30, "--days", "-d", help="生成多少天的模拟数据"
    ),
    base_price: float = typer.Option(
        50000.0, "--price", "-p", help="起始价格"
    ),
):
    """
    生成逼真的模拟K线数据，用于开发和测试。

    无需联网 — 使用几何布朗运动 + 均值回归在本地模拟。
    """
    setup_logging()

    async def _generate():
        await store.init_db()

        symbol_list = [s.strip() for s in symbols.split(",")]

        for i, sym in enumerate(symbol_list):
            # 不同币种的价格不同
            sym_price = base_price * (0.06 ** i) if i > 0 else base_price
            if sym.startswith("ETH"):
                sym_price = base_price * 0.06
            elif sym.startswith("SOL"):
                sym_price = base_price * 0.003
            elif sym.startswith("BNB"):
                sym_price = base_price * 0.01

            candles = generate_mock_candles(
                symbol=sym,
                timeframe=timeframe,
                since_days=days,
                base_price=sym_price,
            )

            count = await store.save_candles(candles)
            total = await store.get_candle_count(sym, timeframe)

            console.print(
                f"[green]✓[/green] {sym} {timeframe}: "
                f"新增 {count} 根模拟K线 (数据库共 {total} 根)"
            )

        await store.close_db()

    asyncio.run(_generate())


# ============================================================
# list — 查看本地数据
# ============================================================

@app.command("list")
def list_data(
    symbols: str = typer.Option(
        "BTC/USDT", "--symbols", "-s", help="交易对，逗号分隔"
    ),
    timeframe: str = typer.Option(
        "1h", "--timeframe", "-t", help="K线周期"
    ),
    limit: int = typer.Option(
        10, "--limit", "-n", help="显示最近多少根K线"
    ),
):
    """
    查看本地数据库中最近的K线数据。
    """
    setup_logging()

    async def _list():
        await store.init_db()

        symbol_list = [s.strip() for s in symbols.split(",")]
        for sym in symbol_list:
            candles = await store.get_candles(sym, timeframe, limit=limit)

            if not candles:
                console.print(
                    f"[yellow]{sym} {timeframe} 暂无数据，"
                    f"请先运行 'collect' 或 'generate'[/yellow]"
                )
                continue

            table = Table(
                title=f"{sym} {timeframe} — 最近 {len(candles)} 根K线"
            )
            table.add_column("时间", style="cyan", no_wrap=True)
            table.add_column("开盘", justify="right")
            table.add_column("最高", justify="right")
            table.add_column("最低", justify="right")
            table.add_column("收盘", justify="right")
            table.add_column("成交量", justify="right")

            for c in candles:
                close_style = "[green]" if c.close >= c.open else "[red]"
                table.add_row(
                    c.open_time.strftime("%Y-%m-%d %H:%M"),
                    f"{c.open:.2f}",
                    f"{c.high:.2f}",
                    f"{c.low:.2f}",
                    f"{close_style}{c.close:.2f}[/]",
                    f"{c.volume:.4f}",
                )

            console.print(table)
            console.print()

        await store.close_db()

    asyncio.run(_list())


# ============================================================
# run — 运行交易策略
# ============================================================

@app.command("run")
def run_strategy(
    strategy: str = typer.Option(
        ..., "--strategy", help="策略名称 (如 ma_cross, grid)"
    ),
    symbols: str = typer.Option(
        "BTC/USDT", "--symbols", "-s", help="交易对，逗号分隔"
    ),
    mode: str = typer.Option(
        "dry", "--mode", "-m", help="交易模式: dry(仅信号) | semi(手动确认) | auto(全自动)"
    ),
    timeframe: str = typer.Option(
        "1m", "--timeframe", "-t", help="K线周期"
    ),
    use_mock: bool = typer.Option(
        True, "--mock/--live", help="使用模拟数据 (默认) 或真实交易所"
    ),
    duration: int = typer.Option(
        0, "--duration", "-d", help="运行时长(秒)，0表示直到Ctrl+C"
    ),
    params: str = typer.Option(
        "", "--params", "-p", help="策略参数，格式: 'fast=5,slow=10'"
    ),
    capital: float = typer.Option(
        10000.0, "--capital", "-c", help="初始资金(USDT)"
    ),
):
    """
    实时运行交易策略。

    模式说明:
      dry  — 仅生成信号，不执行下单（纸上信号）
      semi — 生成信号后，由你确认是否执行
      auto — 全自动执行（量化交易）
    """
    # 导入策略模块（触发自动注册）
    import strategy.examples.ma_cross as _ma_cross  # noqa: F401
    import strategy.examples.grid as _grid          # noqa: F401
    from strategy.registry import create_strategy, list_strategies
    from strategy.base import CandleData
    from data.collector import RealTimeCollector
    from risk.manager import RiskManager
    from execution.exchange import MockExchangeClient, ExchangeClient
    from execution.orders import OrderManager
    from execution.position import PositionTracker
    from ui.cli import confirm_signal, display_order_result

    setup_logging()

    strategy_name = strategy
    trade_mode = mode

    async def _run():
        await store.init_db()

        symbol_list = [s.strip() for s in symbols.split(",")]

        # 验证策略是否存在
        available = list_strategies()
        if strategy_name not in available:
            console.print(
                f"[red]策略 '{strategy_name}' 不存在[/red]\n"
                f"可用策略: {', '.join(available)}"
            )
            raise typer.Exit(code=1)

        # 验证模式
        if trade_mode not in ("dry", "semi", "auto"):
            console.print(f"[red]无效模式: {trade_mode}，请使用 dry/semi/auto[/red]")
            raise typer.Exit(code=1)

        # 解析自定义参数
        extra_params = {}
        if params:
            for pair in params.split(","):
                key, _, value = pair.partition("=")
                key, value = key.strip(), value.strip()
                if key and value:
                    try:
                        extra_params[key] = int(value)
                    except ValueError:
                        try:
                            extra_params[key] = float(value)
                        except ValueError:
                            extra_params[key] = value

        # 创建策略实例
        strat = create_strategy(strategy_name, symbols=symbol_list, **extra_params)
        await strat.on_init()

        # 创建风控管理器
        risk_mgr = RiskManager(total_capital=capital)

        # 创建执行层
        if use_mock:
            exchange = MockExchangeClient()
        else:
            exchange = ExchangeClient()
        await exchange.connect()
        order_mgr = OrderManager(exchange)
        position_tracker = PositionTracker()

        # 初始化模拟价格
        if isinstance(exchange, MockExchangeClient):
            for sym in symbol_list:
                exchange.set_price(sym, 50000.0)

        # 创建数据采集器
        collector = RealTimeCollector()

        # === 信号处理流水线 ===
        async def on_candle(data: dict):
            candle = CandleData(**data)

            if isinstance(exchange, MockExchangeClient):
                exchange.set_price(candle.symbol, candle.close)

            position_tracker.update_price(candle.symbol, candle.close)

            signal = await strat.push_candle(candle)

            if not signal:
                return

            # 1. 记录信号
            await store.log_signal({**signal.to_dict(), "action": "generated"})

            # 2. 风控检查（强制执行）
            risk_result = risk_mgr.check(signal)
            if not risk_result.passed:
                await store.log_signal({
                    **signal.to_dict(),
                    "action": "rejected",
                    "reject_reason": risk_result.reason,
                })
                console.print(
                    f"[red]已拦截[/red] {signal.direction.upper()} "
                    f"{signal.symbol} | {risk_result.reason}"
                )
                return

            # 3. 按模式处理
            if trade_mode == "dry":
                _display_signal(signal)
                await store.log_signal({**signal.to_dict(), "action": "approved"})

            elif trade_mode == "semi":
                _display_signal(signal)
                confirmed = await confirm_signal(signal)
                if not confirmed:
                    await store.log_signal({
                        **signal.to_dict(),
                        "action": "rejected",
                        "reject_reason": "用户拒绝",
                    })
                    console.print(f"  [dim]用户拒绝了此信号[/dim]")
                    return
                await _execute_signal(signal, order_mgr, position_tracker)

            elif trade_mode == "auto":
                _display_signal(signal)
                await _execute_signal(signal, order_mgr, position_tracker)

        collector.on_candle(on_candle)

        # 显示启动信息
        mode_desc = {
            "dry": "仅信号，不执行",
            "semi": "需用户确认",
            "auto": "全自动执行",
        }
        console.print(Panel.fit(
            f"[bold]策略运行器[/bold]\n"
            f"  策略:     {strategy_name}\n"
            f"  交易对:   {symbols}\n"
            f"  模式:     {trade_mode} ({mode_desc.get(trade_mode, '')})\n"
            f"  K线周期:  {timeframe}\n"
            f"  初始资金: ${capital:,.2f}\n"
            f"  数据源:   {'模拟' if use_mock else '真实交易所'}\n"
            f"  运行时长: {'直到Ctrl+C' if duration == 0 else f'{duration}秒'}",
            title="启动",
            border_style="cyan",
        ))

        # 启动采集器
        try:
            if duration > 0:
                try:
                    await asyncio.wait_for(
                        collector.start(symbol_list, timeframe, use_mock=use_mock),
                        timeout=duration,
                    )
                except asyncio.TimeoutError:
                    pass
            else:
                await collector.start(symbol_list, timeframe, use_mock=use_mock)
        except KeyboardInterrupt:
            pass
        finally:
            await collector.stop()
            await exchange.close()

        # 显示总结
        console.print("\n[bold]本次运行总结[/bold]")
        risk_summary = risk_mgr.get_summary()
        pos_summary = position_tracker.get_summary()
        console.print(f"  总资金: ${risk_summary['total_capital']:,.2f}")
        console.print(f"  日盈亏: ${risk_summary['daily_pnl']:,.2f}")
        console.print(f"  总盈亏: ${pos_summary['total_pnl']:,.2f}")
        console.print(f"  总手续费: ${pos_summary['total_fees']:,.2f}")

        await store.close_db()

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        console.print("\n[dim]用户手动停止[/dim]")


def _display_signal(signal) -> None:
    """在终端显示一个交易信号"""
    direction_text = {
        "long": "[green]做多[/green]",
        "short": "[red]做空[/red]",
        "close": "[yellow]平仓[/yellow]",
    }.get(signal.direction, str(signal.direction))
    price_str = f"@{signal.price:.2f}" if signal.price else "@市价"
    console.print(
        f"\n[bold]>>> 交易信号 <<<[/bold] "
        f"{direction_text} {signal.symbol} {price_str}\n"
        f"  置信度: {signal.confidence:.0%} | {signal.reason}"
    )


async def _execute_signal(signal, order_mgr, position_tracker) -> None:
    """执行信号并更新持仓"""
    from ui.cli import display_order_result
    order = await order_mgr.execute_signal(signal)
    if order:
        display_order_result(order)
        side = "buy" if signal.direction == "long" else "sell"
        price = order.get("price", signal.price or 0)
        amount = order.get("amount", 0) or order.get("filled", 0)
        fee = order.get("fee", {}).get("cost", 0) if isinstance(order.get("fee"), dict) else 0
        await position_tracker.update_from_fill(
            symbol=signal.symbol,
            side=side,
            amount=amount,
            price=price,
            fee=fee,
        )
    else:
        console.print("  [red]订单执行失败[/red]")


# ============================================================
# strategies — 列出可用策略
# ============================================================

@app.command("strategies")
def list_strategies_cmd():
    """
    列出所有已注册的交易策略。
    """
    import strategy.examples.ma_cross  # noqa: F401
    import strategy.examples.grid      # noqa: F401
    from strategy.registry import list_strategies, get_strategy

    console.print("\n[bold]可用策略[/bold]\n")

    for name in list_strategies():
        cls = get_strategy(name)
        if cls and hasattr(cls, "params"):
            params_str = ", ".join(
                f"{k}={v}" for k, v in (cls.params or {}).items()
            )
        else:
            params_str = "无"
        console.print(f"  [cyan]{name}[/cyan] — 参数: {params_str}")

    console.print()


# ============================================================
# backtest — 策略回测
# ============================================================

@app.command("backtest")
def backtest(
    strategy: str = typer.Option(
        ..., "--strategy", help="策略名称 (如 ma_cross, grid)"
    ),
    symbols: str = typer.Option(
        "BTC/USDT", "--symbols", "-s", help="交易对，逗号分隔"
    ),
    from_date: str = typer.Option(
        "2024-01-01", "--from", help="起始日期 (YYYY-MM-DD)"
    ),
    to_date: str = typer.Option(
        "2024-12-31", "--to", help="结束日期 (YYYY-MM-DD)"
    ),
    timeframe: str = typer.Option(
        "1h", "--timeframe", "-t", help="K线周期"
    ),
    capital: float = typer.Option(
        10000.0, "--capital", "-c", help="初始资金(USDT)"
    ),
    params: str = typer.Option(
        "", "--params", "-p", help="策略参数 (如 'fast=10,slow=30')"
    ),
    fee_pct: float = typer.Option(
        0.001, "--fee", help="手续费率 (0.001 = 0.1%%)"
    ),
    save: str = typer.Option(
        "", "--save", help="保存报告到指定文件路径"
    ),
):
    """
    在历史数据上回测策略表现。

    需要先用 'collect' 或 'generate' 准备数据。
    """
    import strategy.examples.ma_cross as _ma  # noqa: F401
    import strategy.examples.grid as _g       # noqa: F401
    from strategy.registry import create_strategy, list_strategies
    from strategy.base import CandleData
    from backtest.engine import BacktestEngine
    from backtest.reporter import print_report, save_report

    setup_logging()

    async def _backtest():
        await store.init_db()

        symbol_list = [s.strip() for s in symbols.split(",")]

        # 验证策略
        available = list_strategies()
        if strategy not in available:
            console.print(
                f"[red]策略 '{strategy}' 不存在[/red]\n"
                f"可用策略: {', '.join(available)}"
            )
            raise typer.Exit(code=1)

        # 解析自定义参数
        extra_params = {}
        if params:
            for pair in params.split(","):
                key, _, value = pair.partition("=")
                key, value = key.strip(), value.strip()
                if key and value:
                    try:
                        extra_params[key] = int(value)
                    except ValueError:
                        try:
                            extra_params[key] = float(value)
                        except ValueError:
                            extra_params[key] = value

        # 从数据库加载K线
        console.print("\n[bold]加载数据...[/bold]")
        all_candles: list[CandleData] = []
        for sym in symbol_list:
            db_candles = await store.get_candles(
                sym, timeframe,
                since=f"{from_date} 00:00:00",
                until=f"{to_date} 23:59:59",
                limit=50000,
            )
            if not db_candles:
                console.print(
                    f"[yellow]{sym} {timeframe} 在 {from_date}~{to_date}"
                    f" 期间无数据[/yellow]"
                )
                console.print(
                    "  提示: 使用 [cyan]generate[/cyan] 生成模拟数据，"
                    "或调整 --from/--to 日期"
                )
                # 尝试加载所有可用数据
                db_candles = await store.get_candles(sym, timeframe, limit=50000)
                if db_candles:
                    console.print(
                        f"  已加载 {len(db_candles)} 根K线 "
                        f"({db_candles[0].open_time} ~ {db_candles[-1].open_time})"
                    )

            for c in db_candles:
                all_candles.append(CandleData(
                    symbol=c.symbol,
                    timeframe=c.timeframe,
                    open_time=c.open_time,
                    open=c.open,
                    high=c.high,
                    low=c.low,
                    close=c.close,
                    volume=c.volume,
                ))

        if not all_candles:
            console.print("[red]没有可用于回测的数据[/red]")
            console.print("请先运行 [cyan]python main.py generate -d 365[/cyan]")
            raise typer.Exit(code=1)

        # 按时间排序
        all_candles.sort(key=lambda x: x.open_time)

        console.print(
            f"  已加载 {len(all_candles)} 根K线 "
            f"({all_candles[0].open_time} ~ {all_candles[-1].open_time})"
        )

        # 创建策略
        strat = create_strategy(strategy, symbols=symbol_list, **extra_params)

        # 运行回测
        console.print(f"\n[bold]运行回测...[/bold]")
        console.print(
            f"  策略: {strategy} | 初始资金: ${capital:,.2f} "
            f"| 手续费: {fee_pct:.2%}"
        )

        engine = BacktestEngine(
            strategy=strat,
            initial_capital=capital,
            fee_pct=fee_pct,
        )

        result = await engine.run(all_candles)

        # 打印报告
        print_report(result)

        # 保存报告
        if save:
            save_report(result, save)

        await store.close_db()

    asyncio.run(_backtest())


# ============================================================
# dashboard — 启动监控面板
# ============================================================

@app.command("dashboard")
def dashboard():
    """
    启动 Streamlit 实时监控面板。
    """
    import subprocess
    from pathlib import Path

    dashboard_path = Path(__file__).parent / "ui" / "dashboard.py"
    console.print(
        f"\n[bold cyan]启动监控面板...[/bold cyan]\n"
        f"  浏览器打开 [link=http://localhost:8501]http://localhost:8501[/link]\n"
        f"  按 Ctrl+C 停止\n"
    )
    subprocess.run([
        sys.executable, "-m", "streamlit", "run",
        str(dashboard_path),
        "--server.headless", "true",
    ])


# ============================================================
# status — 系统状态
# ============================================================

@app.command("status")
def status():
    """
    显示系统配置和数据库概况。
    """
    setup_logging()

    async def _status():
        await store.init_db()

        api_status = "已配置" if settings.is_configured else "[red]未配置[/red]"
        proxy_status = settings.http_proxy or "未设置"

        console.print(Panel.fit(
            f"[bold]系统状态[/bold]\n"
            f"  交易所:   {settings.exchange_id}\n"
            f"  测试网:   {'是' if settings.exchange_testnet else '否'}\n"
            f"  代理:     {proxy_status}\n"
            f"  数据库:   {settings.database_url}\n"
            f"  API密钥:  {api_status}",
            title="⚙ 配置",
            border_style="blue",
        ))

        # 显示数据概况
        from data.models import Candle
        from sqlalchemy import select, func
        from data.store import get_session

        async with store.get_session() as session:
            stmt = select(
                Candle.symbol,
                Candle.timeframe,
                func.count().label("count"),
                func.min(Candle.open_time).label("first"),
                func.max(Candle.open_time).label("last"),
            ).group_by(Candle.symbol, Candle.timeframe)

            result = await session.execute(stmt)
            rows = result.all()

            if rows:
                table = Table(title="📦 数据库概况")
                table.add_column("交易对", style="cyan")
                table.add_column("周期", style="magenta")
                table.add_column("K线数", justify="right")
                table.add_column("起始时间", style="dim")
                table.add_column("结束时间", style="dim")

                for row in rows:
                    table.add_row(
                        row.symbol,
                        row.timeframe,
                        str(row.count),
                        str(row.first)[:16] if row.first else "-",
                        str(row.last)[:16] if row.last else "-",
                    )
                console.print(table)
            else:
                console.print(
                    "[dim]数据库为空，请运行 'collect' 或 'generate' 添加数据[/dim]"
                )

        await store.close_db()

    asyncio.run(_status())


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    app()
