# 事后探索性分析计划（2026-12-14，看过 H2 结果后制定）

性质：事后定义的探索性分析，不属于预注册终点；结果不做多重比较校正，不作假设检验结论。

共同口径：分析单位为任务；同一任务各轮先平均（A 档 3 轮、B 档 2 轮）；区间为任务层配对 bootstrap，10,000 次，seed 20261212，percentile 法，95%，无 p 值。数据来源为 formal/score_rows.csv。规则：protocol.json 中全部 8 条接受规则（R0e、R0l、R1e、R1l、R2e、R2l、R3e、R3l）。正文展示 condition = correction，clean 条件全部进附录。

规则清单（`protocol.json` → `acceptance_rules.general`，原样抄入）：

- `R0e` — extract: `whole response json.loads`; validate: `exact`
- `R0l` — extract: `whole response json.loads`; validate: `pydantic_lax`
- `R1e` — extract: `one complete enclosing json or unlabelled fence`; validate: `exact`
- `R1l` — extract: `one complete enclosing json or unlabelled fence`; validate: `pydantic_lax`
- `R2e` — extract: `first decodable object after whole-response failure, validate once`; validate: `exact`
- `R2l` — extract: `first decodable object after whole-response failure, validate once`; validate: `pydantic_lax`
- `R3e` — extract: `json_repair then parse`; validate: `exact`
- `R3l` — extract: `json_repair then parse`; validate: `pydantic_lax`

## E1 接受率与规则极差

- 对每个 模型 × 任务族 × 模式 × 策略，计算每条规则下的接受率（accepted 的均值）与联合正确率（joint_correct 的均值）。
- 规则极差 = 8 条规则中联合正确率的最大值 − 最小值；最大和最小对应的规则在全样本上确定后固定，再对这一对规则的差做 bootstrap 区间。
- 主指标：每格的规则极差及其 95% 区间。

## E2 排名稳定性

- 对每个 任务族 × 模式 × 策略，按联合正确率给 A 档模型排名（M1 下不含 Claude Haiku，只有 5 个模型）。
- 对 8 条规则两两计算 Kendall tau-b（共 28 对），报告最小 tau 及对应的规则对，以及第一名是否随规则改变。
- 主指标：R0e 与全样本中最宽松规则之间的 tau-b，任务层 bootstrap 95% 区间（各模型按同一组任务重抽）。
- B 档 3 个模型单独描述，不做区间。

## E3 M2 对 M0

- 对每个 模型 × 任务族 × 策略，比较 M2 与 M0：(a) 规则极差之差 = M2 极差 − M0 极差；(b) R0e 下 binding − boundary 的 Δ，M2 与 M0 之差。
- 按任务配对，95% bootstrap 区间。
- 主指标：(a)。
