# 中文投资分析技能 2.0

三套可独立使用的 Codex Skills，分别用于企业价值研究、金融书库综合分析和个人量价观察法选股。

| 技能 | 适用问题 | 示例 |
|---|---|---|
| [buffett-owner-analysis](skills/buffett-owner-analysis/SKILL.md) | 竞争优势、股东盈余、资本配置、估值和安全边际 | “用巴菲特框架分析一家水电公司，列出基准估值和最有力的反对理由。” |
| [market-research-library](skills/market-research-library/SKILL.md) | 宏观政策传导、指数复盘、基本面与量价、VCP、修复率、夏普率和期权风险 | “用金融书库复盘最近一个交易日的 A 股，区分已确认消息和推测。” |
| [stock-platform-scout](skills/stock-platform-scout/SKILL.md) | 分析指定股票，或按全均线平台法批量筛候选，验证上破、下破与趋势衰竭 | “用我的平台法找尚未突破的日线候选，另列失效条件。” |

## 下载与使用

1. 在 GitHub 选择 **Code → Download ZIP** 并解压，或使用 Git 克隆本仓库。
2. 将 `skills/` 下需要的**整个技能文件夹**放入 Codex 的个人技能目录（通常为 `~/.codex/skills/`，Windows 通常为 `%USERPROFILE%\.codex\skills\`）。若已有同名自定义版本，请先比较，不要覆盖自己的修改。
3. 在新会话中点名使用，如 `$stock-platform-scout`。不用 Codex 也可直接阅读相应的 SKILL.md 及配套研究笔记。

联合示例：“用 $market-research-library 联动 $buffett-owner-analysis 和 $stock-platform-scout 分析同一只股票，分别判断经营、估值、交易位置，保留冲突和失效条件。”

## 2.0 复算

- [长平台回放与短平台跟随](skills/stock-platform-scout/references/replay.md)：旧箱冻结、假突破、收复观察、相对强度、已收盘周月线与波段衰竭。scan 的 JSON 新增状态组，旧调用方应按键读取，不要假设只有四组。
- [历史事件检验](skills/market-research-library/references/risk.md)：对照无条件基准、重叠和去重信号、分市况、时间切分及成本敏感性。
- [行业与估值情景](skills/buffett-owner-analysis/references/models.md)：股东盈余到权益现金流、分部和银行估值、指数条件点位、折价和退出回报。示例仅用于验证算法。

命令行工具使用 Python 3.9+ 标准库。例如，在仓库根目录运行：

```sh
python skills/market-research-library/scripts/metrics.py recovery 100 60 78 70
python skills/buffett-owner-analysis/scripts/equity_value.py --flows 10 10 10 --terminal-cash 10 --rate 0.10 --growth 0 --shares 1 --price 80
python -B -m unittest discover -s tests -v
```

第一例的反弹最高修复率是 45%，当前修复率是 25%。第二例在给定假设下，每股价值为 100，安全边际为 20%，上涨空间为 25%。

研究框架、书目索引和计算脚本不需要原书或密钥；只有逐页全文检索工具 `lookup.py` 需要读者自备兼容的本地 SQLite 索引。东方财富妙想等行情工具不随包提供；没有这些工具时应使用交易所、公司公告等可核实来源，无法获取实时数据须说明。

本仓库不包含原书 PDF、扫描图像、OCR 全文、账户信息或 API 密钥。书名与页码用于定位相应版本的原著；原著权利归各自权利人所有。本项目为独立研究工具，不代表作者、发行人或数据提供商，不提供收益保证。
