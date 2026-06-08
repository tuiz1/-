# 加密货币量化交易系统 — 使用文档

## 目录

1. [快速开始](#快速开始)
2. [项目结构](#项目结构)
3. [环境配置](#环境配置)
4. [CLI 命令详解](#cli-命令详解)
5. [交易模式](#交易模式)
6. [策略开发](#策略开发)
7. [风控体系](#风控体系)
8. [回测引擎](#回测引擎)
9. [监控面板](#监控面板)
10. [常见问题](#常见问题)

---

## 快速开始

### 1. 安装依赖

```bash
cd crypto-trading
pip install -r requirements.txt
```

### 2. 配置环境

```bash
# 复制配置模板
cp .env.example .env

# 编辑 .env，填入你的交易所 API 密钥（可选，模拟模式无需）
```

### 3. 生成模拟数据

```bash
# 生成一年 BTC 1小时K线
python main.py generate --symbols BTC/USDT --timeframe 1h --days 365
```

### 4. 运行第一次回测

```bash
python main.py backtest --strategy ma_cross --symbols BTC/USDT --timeframe 1h
```

### 5. 启动监控面板

```bash
python main.py dashboard
# 浏览器打开 http://localhost:8501
```

---

## 项目结构

```
crypto-trading/
├── main.py                    # 统一 CLI 入口（8 个命令）
│
├── config/
│   └── settings.py            # 配置管理（交易所、数据库、风控参数）
│
├── data/                      # 数据层
│   ├── models.py              # 数据库模型（K线/订单/持仓/信号）
│   ├── store.py               # 异步数据库操作
│   └── collector.py           # 行情采集（REST + WebSocket + 模拟生成）
│
├── strategy/                  # 策略层
│   ├── base.py                # 策略基类
│   ├── signal.py              # 信号数据结构
│   ├── registry.py            # 策略注册表
│   └── examples/
│       ├── ma_cross.py        # 双均线交叉策略
│       └── grid.py            # 网格交易策略
│
├── risk/                      # 风控层（强制执行，不可绕过）
│   ├── rules.py               # 7 条风控规则
│   └── manager.py             # 风控管理器
│
├── backtest/                  # 回测层
│   ├── engine.py              # 事件驱动回测引擎
│   ├── broker.py              # 模拟撮合（含滑点和手续费）
│   ├── metrics.py             # 绩效指标计算
│   └── reporter.py            # 报告生成
│
├── execution/                 # 执行层
│   ├── exchange.py            # 交易所接口（ccxt + Mock）
│   ├── orders.py              # 订单管理
│   └── position.py            # 持仓追踪
│
└── ui/                        # 界面层
    ├── cli.py                 # 交互式命令行（半自动模式）
    └── dashboard.py           # Streamlit 监控面板
```

---

## 环境配置

### .env 文件说明

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `EXCHANGE_ID` | 交易所 ID | `binance` |
| `EXCHANGE_TESTNET` | 是否使用测试网 | `true` |
| `EXCHANGE_API_KEY` | API 密钥 | 空 |
| `EXCHANGE_SECRET_KEY` | API 密钥 | 空 |
| `HTTP_PROXY` | HTTP 代理地址 | 空（国内用户需设置） |
| `DATABASE_URL` | 数据库地址 | `sqlite+aiosqlite:///trading.db` |
| `LOG_LEVEL` | 日志级别 | `INFO` |

### 国内网络配置

由于 Binance/OKX 等交易所 API 被墙，需要配置代理：

```bash
# .env 中添加（以 Clash 为例）
HTTP_PROXY=http://127.0.0.1:7890
HTTPS_PROXY=http://127.0.0.1:7890
```

如果不想用代理，直接用模拟数据（`--mock`，默认开启），无需联网。

---

## CLI 命令详解

### `collect` — 拉取真实数据

```bash
python main.py collect [选项]

选项:
  -s, --symbols    交易对，逗号分隔      默认: BTC/USDT
  -t, --timeframe  K线周期               默认: 1h
  -d, --days       拉取多少天            默认: 7
  -e, --exchange   交易所ID              默认: binance

示例:
  python main.py collect -s "BTC/USDT,ETH/USDT" -t 1h -d 30 -e okx
```

### `generate` — 生成模拟数据

```bash
python main.py generate [选项]

选项:
  -s, --symbols    交易对                默认: BTC/USDT
  -t, --timeframe  K线周期               默认: 1h
  -d, --days       天数                  默认: 30
  -p, --price      起始价格              默认: 50000

示例:
  python main.py generate -s BTC/USDT -t 1h -d 365 -p 50000
```

### `list` — 查看本地数据

```bash
python main.py list [选项]

选项:
  -s, --symbols    交易对                默认: BTC/USDT
  -t, --timeframe  K线周期               默认: 1h
  -n, --limit      显示条数              默认: 10

示例:
  python main.py list -s BTC/USDT -t 1h -n 20
```

### `run` — 运行交易策略

```bash
python main.py run --strategy <策略名> [选项]

选项:
  --strategy        策略名称（必填）      如: ma_cross, grid
  -s, --symbols     交易对                默认: BTC/USDT
  -m, --mode        交易模式              默认: dry
                    dry   — 仅信号，不下单
                    semi  — 人工确认后下单
                    auto  — 全自动下单
  -t, --timeframe   K线周期               默认: 1m
  --mock/--live     模拟/真实交易所       默认: --mock
  -d, --duration    运行秒数              默认: 0（直到Ctrl+C）
  -p, --params      策略参数              如: "fast=5,slow=10"
  -c, --capital     初始资金              默认: 10000

示例:
  # 模拟环境，仅看信号
  python main.py run --strategy ma_cross --mode dry

  # 模拟环境，半自动（你确认每笔交易）
  python main.py run --strategy grid --mode semi

  # 模拟环境，全自动
  python main.py run --strategy ma_cross --mode auto -d 60

  # 自定义策略参数
  python main.py run --strategy ma_cross --mode auto \
      --params "fast=5,slow=20,min_confidence=0.7"
```

### `backtest` — 回测策略

```bash
python main.py backtest --strategy <策略名> [选项]

选项:
  --strategy        策略名称（必填）
  -s, --symbols     交易对                默认: BTC/USDT
  --from            起始日期              默认: 2024-01-01
  --to              结束日期              默认: 2024-12-31
  -t, --timeframe   K线周期               默认: 1h
  -c, --capital     初始资金              默认: 10000
  -p, --params      策略参数
  --fee             手续费率              默认: 0.001 (0.1%)
  --save            保存报告到文件

示例:
  # 基础回测
  python main.py backtest --strategy ma_cross -s BTC/USDT -t 1h

  # 指定参数和日期
  python main.py backtest --strategy ma_cross \
      --params "fast=20,slow=50" \
      --from 2023-01-01 --to 2024-12-31 \
      --capital 50000 --fee 0.001

  # 保存报告
  python main.py backtest --strategy grid --save report.txt
```

### `dashboard` — 启动面板

```bash
python main.py dashboard
# 浏览器打开 http://localhost:8501
```

---

## 交易模式

系统支持 **三种交易模式**，风险逐步升级：

```
dry (纸上信号) ──▶ semi (半自动) ──▶ auto (全自动)
  无资金风险        你说了算          策略说了算
```

### dry — 仅信号模式

- 策略生成信号 → 风控检查 → **仅显示，不执行**
- 适合：观察策略表现、验证信号质量
- 资金风险：**零**

```bash
python main.py run --strategy ma_cross --mode dry
```

### semi — 半自动模式

- 策略生成信号 → 风控检查 → **你确认 Y/N → 执行下单**
- 适合：对策略有基本信心、想保留人工决策权
- 资金风险：**可控**

```bash
python main.py run --strategy ma_cross --mode semi
```

### auto — 全自动模式

- 策略生成信号 → 风控检查 → **自动执行**
- 适合：策略经过充分回测验证
- 资金风险：**依赖风控保护**

```bash
python main.py run --strategy ma_cross --mode auto
```

> ⚠️ **建议**：先在 `--mock` 模拟环境下跑一周，确认信号质量后再接真实交易所。

---

## 策略开发

### 内置策略

| 策略 | 命令名 | 原理 | 适用场景 |
|------|--------|------|---------|
| 双均线交叉 | `ma_cross` | 快线上穿慢线做多，下穿平仓 | 趋势市场 |
| 网格交易 | `grid` | 在固定价格区间买卖 | 震荡市场 |

### 写一个新策略

只需 3 步：

**1. 创建策略文件** `strategy/examples/my_strategy.py`：

```python
from typing import Optional
from strategy.base import BaseStrategy, CandleData
from strategy.signal import Signal
from strategy.registry import register


@register("my_strategy")
class MyStrategy(BaseStrategy):
    # 默认参数
    params = {
        "threshold": 0.05,
        "min_confidence": 0.6,
    }
    name = "my_strategy"

    async def on_init(self) -> None:
        """策略启动时调用一次"""
        self.logger.info("我的策略已就绪")

    async def on_candle(self, candle: CandleData) -> Optional[Signal]:
        """每根新K线调用"""
        history = self.get_history(candle.symbol)

        if len(history) < 2:
            return None

        prev = history[-2]
        change = (candle.close - prev.close) / prev.close

        # 价格涨超阈值 → 做多
        if change > self.params["threshold"]:
            return self.create_signal(
                symbol=candle.symbol,
                direction="long",
                confidence=0.7,
                reason=f"价格上涨 {change:.2%}",
                amount_pct=0.5,
            )

        # 价格跌超阈值 → 平仓
        if change < -self.params["threshold"]:
            return self.create_signal(
                symbol=candle.symbol,
                direction="close",
                confidence=0.7,
                reason=f"价格下跌 {change:.2%}",
            )

        return None
```

**2. 在 `main.py` 中导入**（触发自动注册）：

```python
# 在 run 和 backtest 命令的 import 区域添加
import strategy.examples.my_strategy as _my  # noqa: F401
```

**3. 测试**：

```bash
# 验证策略已注册
python main.py strategies

# 回测
python main.py backtest --strategy my_strategy

# 模拟运行
python main.py run --strategy my_strategy --mode dry
```

### 策略基类 API

```python
class BaseStrategy(ABC):
    params: dict          # 可配置参数
    name: str             # 策略名称
    symbols: list[str]    # 关注的交易对

    async def on_init(self) -> None                          # 初始化
    async def on_candle(self, candle: CandleData) -> Signal | None  # K线回调（必覆写）
    async def on_orderbook(self, symbol, bids, asks) -> Signal | None  # 订单簿回调
    async def on_trade(self, symbol, price, amount) -> Signal | None   # 成交回调

    def get_history(self, symbol) -> list[CandleData]   # 获取K线历史
    def create_signal(...) -> Signal                      # 创建信号
    def get_param(self, key, default=None)                # 获取参数
```

### Signal（信号）字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `symbol` | str | 交易对 |
| `direction` | "long" / "short" / "close" | 方向 |
| `price` | float / None | 限价（None=市价） |
| `confidence` | float | 置信度 0~1 |
| `reason` | str | 信号原因 |
| `amount_pct` | float | 仓位占比 0~1 |
| `stop_loss` | float / None | 止损价 |
| `take_profit` | float / None | 止盈价 |

---

## 风控体系

风控层**独立于策略**，所有模式强制执行。7 条规则如下：

| 规则 | 默认值 | 说明 |
|------|--------|------|
| 单笔仓位上限 | 20% | 单笔不能超过总资金的 20% |
| 日亏损上限 | 5% | 当日亏损超限停止交易 |
| 持仓集中度 | 50% | 单一币种不能超 50% |
| 连续亏损熔断 | 5 次 | 连亏 N 笔后暂停 |
| 最低置信度 | 60% | 信号置信度低于阈值拒绝 |
| 最大挂单数 | 10 | 同时最多 10 个挂单 |
| 信号过期 | 60 秒 | 超时信号自动失效 |

### 自定义风控参数

在代码中创建 RiskManager 时传入：

```python
from risk.manager import RiskManager

rm = RiskManager(
    total_capital=50000.0,
    max_pct=0.30,           # 单笔上限改为 30%
    max_loss_pct=0.03,      # 日亏损上限改为 3%
    max_losses=3,           # 连亏 3 次熔断
    min_confidence=0.70,    # 最低置信度 70%
)
```

---

## 回测引擎

### 回测原理

```
历史K线数据 → 逐根推入策略 → 生成信号 → 风控检查
                                         ↓
                                    模拟撮合（含滑点+手续费）
                                         ↓
                                    更新持仓/资金
                                         ↓
                                (循环直到数据结束)
                                         ↓
                               计算指标 → 生成报告
```

### 模拟撮合参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| 手续费 | 0.1% | 每笔交易收取 |
| 滑点 | 0.05% | 市价单在成交价基础上加点 |
| 限价单 | 无滑点 | 价格触及才成交 |

### 绩效指标说明

| 指标 | 说明 | 优秀 | 合格 | 差 |
|------|------|------|------|-----|
| 总收益率 | 最终收益百分比 | >50% | >0% | <0% |
| 年化收益率 | 折算年化 | >30% | >10% | <0% |
| 夏普比率 | 风险调整后收益 | >2 | >1 | <0.5 |
| 最大回撤 | 最大亏损幅度 | <10% | <20% | >30% |
| 胜率 | 盈利交易占比 | >50% | >40% | <35% |
| 盈亏比 | 总盈利/总亏损 | >2 | >1.5 | <1 |
| 期望值 | 每笔交易平均收益 | >$10 | >$0 | <$0 |

---

## 监控面板

### 启动

```bash
python main.py dashboard
```

或直接：

```bash
streamlit run ui/dashboard.py
```

### 面板功能

| 区域 | 内容 |
|------|------|
| **顶部 KPI** | 最新价、最高/最低、成交量、总盈亏 |
| **K线图** | Plotly 蜡烛图 + 成交量 |
| **持仓表** | 持仓量、均价、现价、浮动盈亏 |
| **信号统计** | 已生成/已批准/已拒绝/已执行 数量 |
| **信号日志** | 时间、策略、方向、置信度、原因 |
| **订单记录** | 订单 ID、交易对、方向、成交情况 |
| **净值曲线** | 历史净值走势 + 初始资金基准线 |

### 侧边栏

- **交易对选择**：BTC/USDT、ETH/USDT、SOL/USDT、BNB/USDT
- **K线周期切换**：1m、5m、15m、1h、4h、1d
- **刷新按钮**：手动刷新数据

---

## 常见问题

### Q: 国内无法连接交易所 API？

**A**: 两种方案：
1. 在 `.env` 中配置代理：`HTTP_PROXY=http://127.0.0.1:7890`
2. 使用模拟数据（默认）：`--mock`，无需联网

### Q: 回测没有交易记录？

**A**: 检查以下几点：
- 数据量是否足够（至少 100 根 K线）
- 风控规则是否过严（如仓位限制太小）
- 策略参数是否合理（如均线周期是否超出数据范围）

### Q: 如何切换到真实交易所？

**A**:
1. 在 `.env` 中填入 API 密钥
2. 设 `EXCHANGE_TESTNET=false`
3. 运行时加 `--live` 参数

```bash
python main.py run --strategy ma_cross --mode dry --live
```

### Q: 策略信号很多但都被风控拦截了？

**A**: 查看拒绝原因，调整策略或风控参数。常见原因：
- 单笔仓位超过上限（默认 20%）
- 置信度低于阈值（默认 60%）
- 连续亏损触发熔断

### Q: 如何保存回测报告？

**A**:
```bash
python main.py backtest --strategy ma_cross --save report.txt
```

### Q: 数据库文件在哪？

**A**: 默认在项目根目录的 `trading.db`（SQLite 单文件）。

---

## 技术栈

| 层面 | 技术 | 用途 |
|------|------|------|
| 交易所 | ccxt | 统一 API 抽象 |
| 异步 | asyncio | 实时行情 + 订单管理 |
| 数据库 | SQLite + SQLAlchemy | 本地数据持久化 |
| 数据处理 | pandas + numpy | 策略计算、回测分析 |
| CLI | typer + rich | 命令行界面 |
| 可视化 | Streamlit + Plotly | Web 监控面板 |
| 日志 | loguru | 结构化日志 |
