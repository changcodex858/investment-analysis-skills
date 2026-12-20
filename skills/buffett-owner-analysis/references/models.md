# 2.0 条件估值与行业建模

在技能目录运行 `python scripts/scenarios.py cases.json`。只读本地JSON，金额和股数可用亿元、亿股；报价、每股值和分红同币种。每份文件限同一证券同一时点，记录数据来源、单位、可见日期与假设依据。缺报价时省略 price；有报价须附 as_of。没有可持续盈利依据，不强做DCF或给出“安全价”。以下为虚构的接口算例，参数不得照搬：

```json
{
  "as_of":"2025-12-31","price":80,
  "cases":{
    "悲观":{"method":"pe","normalized_eps":4,"pe":15},
    "基准":{"method":"pe","normalized_eps":5,"pe":20,"exit_price":110,"dividends":[2,2,2]},
    "乐观":{"method":"pe","normalized_eps":6,"pe":20}
  }
}
```

所有方法都列10%、20%、30%折价对应价，仅作敏感性参照。价值为正且有现价才给安全边际与上涨空间。每股价不是市值；多地上市同权股份用一致稀释股本，市值另按各地报价折汇。有独立退出假设时，填未来3、4或5年逐年期末每股现金分红 dividends（无则填0）与末年除息后退出价 exit_price，返回税费前条件年化内部收益率。不要把今日内在价值当未来卖价，或把所有FCFE当实际分红。

## 行业路径

- 品牌消费：销量×成交单价，扣渠道费用、维护品牌和存货资金。用正常利润、分红覆盖与FCFE互证。
- 电力：正常水文/利用小时×实际结算电价，扣检修更新与到期净还本；丰水、枯水、正常来水分别估。高股息看是否靠借款。
- 周期养殖：头数×公斤/头×售价成本差，再桥接其他业务、税、利息及少数股东。完全成本含折旧或期间费用时不可重复扣。以跨完整周期的价差和必要改造投资估计，列低价延续与融资稀释情景。
- 芯片：分产品出货×单价，区分补库与终端，正常化毛利、存货减值、研发和设备重置；高峰PE只作反例。
- 银行：bank 输入普通股每股净资产 bvps、跨周期普通股 roe、长期增长 growth 和要求回报 rate。稳定ROE、清洁盈余且满足资本充足约束时 PB=(roe−growth)/(rate−growth)，用息差、不良与拨备压力测试；不可套工业企业现金流。
- 多业务：segments 输入 attributable_equity（各分部归属普通股权益价值的字典）、net_adjustment（未含总部负担或剩余资产的有符号现值）、shares。汽车齿轮与机器人拆开；按持股比例、抵销内部交易，不重复加总子公司。仅有远期意向不得按满产估值。
- 宽基：index 输入 reference_points、同日同口径 reference_pe、normalized_factor（正常盈利/当前盈利）、情景 pe。点位=参考点位/参考PE×正常化因子×假设PE。对比PB、股息率、调样和行业变化；历史分位不是内在价值。指数与单股分文件，不推导保证回报。

## 股东盈余与估值桥

pe 仅作正常化盈利倍数敏感性；同时反推现价需要的EPS及留20%折价时的要求，避免循环论证。fcfe 示例（单个 cases 成员）：

```json
{
  "method":"fcfe","shares":1,"rate":0.10,"growth":0,"extra":0,
  "years":[{"reported":9,"normalization":1,"noncash":3,"maintenance":2,"working_capital":1,"expansion":0,"net_borrowing":0}],
  "terminal":{"reported":10,"normalization":0,"noncash":3,"maintenance":2,"working_capital":1,"expansion":0,"net_borrowing":0}
}
```

years 为预测各年，terminal 为终值首年，均为归属普通股、匹配税后口径。reported 为各期预计会计利润，normalization 有符号调整，noncash 为可加回的净非现金项，maintenance 为维持投入，working_capital 是必要营运资金增量。股东盈余再减 expansion（扩张投入，勿漏增长所需营运资金）、加 net_borrowing（新增借款减还本），得到可分配权益现金流。利息已在利润中，不重复扣债；extra 仅填未含的非经营权益现值。终值增长须有再投资支持，股数变化大则先建逐股摊薄表，无法对齐时不要用固定股数硬算。

强制报告终值占比和折现率上下1个百分点的有效情景；若终值占主要部分、折现率接近增长率或跨情景安全边际变号，标为假设敏感。估值受限时可直接用原 equity_value.py 输入已核实的FCFE序列，省略 --price 时不报相对价格指标。
