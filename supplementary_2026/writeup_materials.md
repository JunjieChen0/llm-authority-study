# 补充实验写作材料（2026-12-14 重建）

本文件由现行产物重新生成，**覆盖** 2026-12-13 的旧版。旧版数字取自 A-20 修正之前（`load_rows` 按 M2/correction 取行、且只取 repeat 0），已全部作废，其分析产物保留在 `formal/analysis_pre_fix.json`。

本文件只整理已完成的分析产物，不改论文。所有数字取自下表文件，未重算、未修约（显示时截断到三位小数）。**凡标【探索性】的内容均为事后定义、未做多重比较校正、不作假设检验结论。**

## 0. 来源文件与字段

| 文件 | sha256 前缀 | 本文件用到的字段 |
|---|---|---|
| `supplementary_2026/formal/analysis.json` | `bdd11c2b` | `H2.cells`、`H2.supported`、`H2.n_strong_flip`、`H2.bonferroni_interval`、`secondary`、`B_tier_exploratory.cells_detail`、`estimand_filter`、`h2_correction` |
| `supplementary_2026/formal/exploratory.json` | `00c494b3` | `E1.cells`/`E1.summary`、`E2.cells.A`/`E2.summary`、`E3.cells`、`rule_selection` |
| `supplementary_2026/formal/integrity_report.json` | — | `counts`、`statuses`、`finish_reasons`、`empty_content_*`、`reasoning_tokens_by_model`、`overall_pass` |
| `supplementary_2026/formal/score_report.json` | `36772a69` | `records_scored`、`m2_gate`、`completeness_by_cell` |
| `supplementary_2026/pilot/release_report.json` | — | `status`、`items[].verdict` |
| `supplementary_2026/amendments.md` | — | A-1 至 A-22（正文与索引） |
| `supplementary_2026/deviations.md` | — | DEV-1 至 DEV-6 |
| `supplementary_2026/protocol.json` | — | 冻结的终点定义、区间水平、`analysis.missing` |
| `supplementary_2026/formal/score_rows.csv` | `c034d940` | 本文件 §8 的分模型接受率（518,400 行，见 `formal/SCORE_ROWS.md`） |

## 1. 写作前必须交代的口径

- **估计量**：`analysis.json` → `estimand_filter.mode = "M0_plain"`、`.condition = "correction"`，依据 `protocol.json` 第 361 行（`Delta_r = binding joint_correct - boundary joint_correct under M0/correction`）。A-20 之前分析层误读 M2，已修正并重跑。
- **分析单位**：任务；同一任务各轮先平均再配对（`estimand_filter.repeat_handling`，依据 `protocol.json` 第 354 行；A 档 3 轮、B 档 2 轮）。这是 A-21 的修正，上一版只用 repeat 0。
- **区间**：任务层配对 bootstrap，10,000 次、seed 20261212、percentile 法、无 p 值（`bootstrap`）。
- **水平**：H2 用 Bonferroni **99.722%**（`H2.bonferroni_interval`，18 格，DEV-5 contingency，见 A-17）；B 档与探索性分析用 **95%**。
- **判定**：区间下界 > 0 为 `binding_better`，上界 < 0 为 `boundary_better`，跨 0 为 `no_difference`。
- **强翻转**：R0e 与 R1e 两个区间都排除 0 且方向相反。18 个 A 格中 R0e 与 R1e 判定全同，故为 0；这是本数据的经验结果，**不能**由“R1 是 R0 的超集”推出——R1 多接受的值同时落在 binding 与 boundary 上，配对差值可增大、减小甚至换号（B 档 Claude Opus 5.5|T2 即是，见 §4）。

## 2. 主终点 H2（18 格，M0/correction，三轮平均）

来源：`analysis.json` → `H2.cells[*].R0e`（`n_tasks` = 100，`repeat_counts` = [3]）。

| 模型 | 族 | Δ（binding − boundary） | 99.722% 区间 | 判定 |
|---|---|---:|---|---|
| gpt-6-luna | T1 | -0.020 | [-0.093, 0.043] | no_difference |
| gpt-6-luna | T2 | +0.010 | [-0.060, 0.070] | no_difference |
| gpt-6-luna | T3 | -0.027 | [-0.087, 0.013] | no_difference |
| Claude Haiku 5.5 | T1 | **+0.147** | **[0.070, 0.240]** | **binding_better** |
| Claude Haiku 5.5 | T2 | +0.003 | [0.000, 0.017] | no_difference |
| Claude Haiku 5.5 | T3 | **+0.133** | **[0.067, 0.213]** | **binding_better** |
| GLM-5.4 | T1 | +0.000 | [-0.020, 0.020] | no_difference |
| GLM-5.4 | T2 | +0.020 | [-0.010, 0.067] | no_difference |
| GLM-5.4 | T3 | +0.000 | [0.000, 0.000] | no_difference |
| Kimi K3.1 Pro | T1 | +0.000 | [0.000, 0.000] | no_difference |
| Kimi K3.1 Pro | T2 | **+0.073** | **[0.020, 0.140]** | **binding_better** |
| Kimi K3.1 Pro | T3 | +0.007 | [0.000, 0.027] | no_difference |
| DeepSeek-V4.1-Flash | T1 | +0.043 | [-0.003, 0.107] | no_difference |
| DeepSeek-V4.1-Flash | T2 | +0.033 | [-0.037, 0.107] | no_difference |
| DeepSeek-V4.1-Flash | T3 | +0.033 | [-0.030, 0.103] | no_difference |
| Doubao | T1 | **+0.393** | **[0.310, 0.477]** | **binding_better** |
| Doubao | T2 | **+0.173** | **[0.076, 0.277]** | **binding_better** |
| Doubao | T3 | **+0.080** | **[0.010, 0.147]** | **binding_better** |

- `H2.supported = false`，`n_strong_flip = 0`，`strong_flip_cells = []`。
- 18 格中 6 格 `binding_better`（Haiku T1/T3、Kimi T2、Doubao T1/T2/T3），12 格 `no_difference`，无 `boundary_better`。上一版（repeat 0、M0）只有 4 格显著，Kimi|T2 与 Doubao|T3 是在任务内平均之后才越过区间下界的（A-21）。
- 配对不一致：18 格合计 **352** 个任务的配对差非零、**350** 个任务在某一策略内部各轮不一致（`H2.cells[*].R0e.n_discordant` / `.n_repeat_unstable` 求和）；最多为 Doubao|T1（79 / 73），其次 DeepSeek|T2（27 / 32）。
- 零宽区间：GLM-5.4|T3 与 Kimi K3.1 Pro|T1 为 [0.000, 0.000]，表示 100 个任务在两策略下结果完全一致（`n_discordant = 0`），是 bootstrap 退化，**不能**读作“精确零效应”。

## 3. 次要终点

来源：`analysis.json` → `secondary`。

- `secondary.any_judgement_change`：`status = "computed"`、`cells_changed = 0`、`cells = []`、`tier = "A"`、`interval_level = 0.99722`。即 H2 的 18 格中，没有任何一格因 R0e → R1e 改变判定。
- 协议 `analysis.secondary` 另列 7 项（acceptance rates H1/H3、rule range、judgement agreement matrix H5、leaderboard Kendall tau、Kb−Ka decomposition H4、generation variability、M2−M0 comparison），冻结协议只给名称、未给可执行定义，全部 `status = "not_computed"`，理由字段一致：*"frozen protocol names this endpoint but supplies no executable definition; none was invented"*。写作时不得为这 7 项补数字。

## 4. B 档 9 格【探索性】

3 模型 × 3 族 = 9 格，每格 50 任务（`repeat_counts = [2]`），95%，每格 `status = "exploratory_uncorrected"`。来源：`analysis.json` → `B_tier_exploratory.cells_detail`。

> **【探索性】以下 9 格不参与 H2 的 Bonferroni 校正，不作确证性结论。**

| 模型 | 族 | Δ（R0e） | 95% 区间（R0e） | 判定（R0e） | 判定（R1e） |
|---|---|---:|---|---|---|
| GPT-6.2-Sol | T1 | +0.000 | [0.000, 0.000] | no_difference | no_difference |
| GPT-6.2-Sol | T2 | -0.010 | [-0.030, 0.000] | no_difference | no_difference |
| GPT-6.2-Sol | T3 | +0.000 | [0.000, 0.000] | no_difference | no_difference |
| Claude Sonnet 5.5 | T1 | **+0.310** | **[0.200, 0.430]** | **binding_better** | binding_better |
| Claude Sonnet 5.5 | T2 | +0.000 | [0.000, 0.000] | no_difference | no_difference |
| Claude Sonnet 5.5 | T3 | **+0.870** | **[0.780, 0.950]** | **binding_better** | binding_better |
| Claude Opus 5.5 | T1 | +0.000 | [0.000, 0.000] | no_difference | no_difference |
| Claude Opus 5.5 | T2 | -0.050 | [-0.130, 0.020] | no_difference | **boundary_better**（-0.070 [-0.140, -0.010]） |
| Claude Opus 5.5 | T3 | +0.000 | [0.000, 0.000] | no_difference | no_difference |

- 9 格中 2 格 `binding_better`（Sonnet T1/T3），7 格 `no_difference`。
- **唯一的判定变化**：Claude Opus 5.5|T2 在 R0e 下为 `no_difference`（-0.050 [-0.130, 0.020]），在 R1e 下为 `boundary_better`（-0.070 [-0.140, -0.010]）。这正是“换号/换判定可能发生”的实证。H2 的 `any_judgement_change` 按协议只统计 A 档，仍为 0；此处的变化只作探索性披露。

## 5. 探索性分析 E1–E3【探索性】

> **【探索性】本节全部结果来自事后定义的计划**（`drafts/exploratory_plan.md`，提交 `6ccf9b6`、tag `exploratory-plan-2026-12-14`，在任何计算之前冻结）。未做多重比较校正，95% 区间，无 p 值，数据源 `formal/score_rows.csv`。实现中固定的六处口径见 `amendments.md` A-22。以下只报 `condition = correction`，clean 结果在 `exploratory.json` 里对应 clean 行。

### 5.1 E1 规则极差

来源：`exploratory.json` → `E1.cells[*].range` / `.interval` / `.range_rules`。

- 138 个 correction 格中 **24 格极差非零**，其余 114 格八条规则取值完全相同（极差恰为 0）。按模式拆：M0 54 格中 21 格非零、M1 30 格中 3 格非零、M2 54 格中 **0 格**非零。
- 极差集中体现为“解析失败导致的规则敏感性”：M0 下 `R0e` 与最宽松规则的差可达 1.000，M2 下八规则同值。

| 模型 | 族 | 模式 | 策略 | 极差 | 95% 区间 | 规则对 |
|---|---|---|---:|---|---|---|
| Claude Sonnet 5.5 | T1 | M0_plain | boundary | 1.000 | [1.000, 1.000] | R2e − R0e |
| Claude Sonnet 5.5 | T3 | M0_plain | boundary | 1.000 | [1.000, 1.000] | R2e − R0e |
| Claude Sonnet 5.5 | T2 | M0_plain | boundary | 0.990 | [0.970, 1.000] | R2e − R0e |
| Claude Haiku 5.5 | T3 | M0_plain | boundary | 0.980 | [0.963, 0.993] | R2e − R0e |
| Claude Sonnet 5.5 | T2 | M0_plain | binding | 0.930 | [0.860, 0.980] | R2e − R0e |

- 规则极差按格选定后固定（该格全部任务上取 argmax/argmin），24 个非零格中选中的规则对并不统一：`R2e−R0e` 14 格、`R3e−R0e` 6 格、`R0l−R0e` 3 格、`R1e−R0e` 1 格（A-22 第 1 条）。

### 5.2 E2 排名稳定性

来源：`exploratory.json` → `E2.cells.A[*].main_tau` / `.min_tau` / `.top1_set_by_rule`、`E2.summary`。

- 主指标（R0e 与最宽松规则 `R3l`，A 档模型按同一组任务重抽）：18 个正文格中 **9 格 tau = 1.000**，最低为 `T3|M0_plain|binding` 的 **+0.267 [0.200, 0.667]**，次低为同格 boundary 的 +0.467 [0.333, 0.690]。其余低值：T3|M1|boundary 0.800、T1|M0|boundary 0.867、T1|M1|binding 0.900、T3|M1|binding 0.900、T3|M2 两格 0.933、T1|M0|binding 0.966。
- 28 对规则中的最小 tau 也是 **0.267**（同一格 `T3|M0_plain|binding|correction` 的 `R0e~R3e`，6 个模型、9 一致 / 5 不一致），即 `E2.summary.global_min_pairwise_tau`。
- 第一名：**正文 18 格均无变化**（`top1_changed = false`）。附录 clean 有 3 格变化，其中**只有 1 处是唯一第一名换位**（`T3|M0|boundary|clean`：6 条规则下 GLM-5.4 → `R3e`/`R3l` 下 Doubao），另 2 处是并列集合伸缩（`T1|M0|binding|clean` 四人并列扩为五人；`T1|M0|boundary|clean` 三人并列收缩为 Haiku 独占）。写作时按“1 处唯一换位，另 2 处并列伸缩”表述。
- B 档 3 个模型只作描述、不算区间（`E2.cells.B`，12 格）：8 格最小 tau = 0.000，1 格 0.667，2 格 1.000。这里的 0.000 是因为三个模型的联合正确率在该格完全并列（多为全 1.000），**没有方差可供排序**，不等于“排名反转”，不宜引用。

### 5.3 E3 M2 对 M0 —— (a) 规则极差之差

来源：`exploratory.json` → `E3.cells[*].a_range_difference`、`.M0.range`、`.M2.range`。

- 全样本结构：**A 档 36 格与 B 档 18 格里，M2 的规则极差全部为 0**，故 (a) 恒等于 −(M0 极差)。
- A 档：36 格中 23 格 (a) = 0.000，13 格非零，其中 10 格区间不含 0（Haiku 6 格、Doubao 4 格），方向全为负。

| 模型 | 族 | 策略 | M0 极差 | (a) | 95% 区间 |
|---|---|---|---:|---:|---|
| Haiku 5.5 | T1 | binding | 0.713 | -0.713 | [-0.787, -0.640] |
| Haiku 5.5 | T1 | boundary | 0.910 | -0.910 | [-0.940, -0.877] |
| Haiku 5.5 | T2 | binding | 0.367 | -0.367 | [-0.440, -0.297] |
| Haiku 5.5 | T2 | boundary | 0.337 | -0.337 | [-0.413, -0.263] |
| Haiku 5.5 | T3 | binding | 0.850 | -0.850 | [-0.897, -0.800] |
| Haiku 5.5 | T3 | boundary | 0.980 | -0.980 | [-0.993, -0.963] |
| DeepSeek-V4.1-Flash | T2 | boundary | 0.003 | -0.003 | [-0.010, 0.000] |
| Doubao | T1 | binding | 0.003 | -0.003 | [-0.010, 0.000] |
| Doubao | T1 | boundary | 0.020 | -0.020 | [-0.040, -0.003] |
| Doubao | T2 | binding | 0.020 | -0.020 | [-0.037, -0.007] |
| Doubao | T2 | boundary | 0.007 | -0.007 | [-0.017, 0.000] |
| Doubao | T3 | binding | 0.037 | -0.037 | [-0.060, -0.017] |
| Doubao | T3 | boundary | 0.087 | -0.087 | [-0.117, -0.057] |

- B 档 18 格【探索性】：10 格为 0.000（Sol 全 6 格、Opus T1/T3 各两策略），8 格为负且**全部区间不含 0**：Sonnet|T1|boundary -1.000 [-1.000, -1.000]、Sonnet|T3|boundary -1.000 [-1.000, -1.000]、Sonnet|T2|boundary -0.990 [-1.000, -0.970]、Sonnet|T2|binding -0.930 [-0.980, -0.860]、Sonnet|T1|binding -0.690 [-0.800, -0.570]、Sonnet|T3|binding -0.130 [-0.220, -0.050]、Opus|T2|binding -0.080 [-0.140, -0.030]、Opus|T2|boundary -0.040 [-0.080, -0.010]。

## 6. 完整性与放行

**完整性（一句话）**：64,800 条计划对 64,800 条记录，0 缺失、0 多余、0 重复 `job_id`、0 请求 sha256 不符，23 个 model×mode 格逐格匹配，0 截断、0 usage 缺失，全部 `completed`，7 条空正文按冻结规则披露而非排除，`overall_pass = true`。

来源：`integrity_report.json`。

- `counts`：`planned = recorded = 64,800`，`plan_duplicate_job_ids = 0`，`record_duplicate_job_ids = 0`；`missing_job_ids.n = 0`、`extra_job_ids.n = 0`（两项为 `{n, ids}` 结构，旧版曾把字典误读成 “missing 2 / extra 2”）。
- `request_sha256_mismatch = 0`；`cells_all_match = true`；`returned_model_all_match = true`；`truncation_count = 0`；`usage_missing_count = 0`。
- `statuses = {completed: 64,800}`；`finish_reasons = {end_turn: 9,600, stop: 55,198, tool_calls: 2}`。
- `empty_content_count = 7`，其中 `empty_content_without_tool_calls = 5`（均为 Kimi K3.1 Pro、`finish_reason = stop`），`empty_content_is_gate = false`（A-18）。
- 打分：`score_report.json` → `records_scored = 64,800`、`unmatched_records = 0`、`analysis_eligible = true`、`rules` 八条、`m2_gate[model].status = "enforced"`（9/9 模型）。

**放行表七项（各一句，全部 pass）**：来源 `pilot/release_report.json`（`status = "pass"`，`items[].verdict` 全为 `pass`，`open_items = []`）。

1. 请求/批次：所有批次提交数等于成功数、错误数为 0，状态均为 ended。
2. 版本：9 个模型的返回名全部落在各自允许集合内，无版本漂移。
3. 思考 token：9 个模型的思考设置与实测均值均已记录，Opus 无法关闭思考，按实测记录而非设阈值。
4. 截断：截断计数为 0，满足“截断即失败、计数须为零”。
5. 结构化输出：9/9 模型的 M2 均达 12/12 门槛，全部 `enforced`。
6. 记录完整：pilot 324 计划 / 324 记录 / 288 completed / 36 structural_missing / 0 missing / 0 unmatched，覆盖 27 格。
7. 成本：pilot 实耗 Anthropic $0.1202、Volcano $0.0、OpenAI $0.0285；正式跑按计费口径 OpenAI $1.3024、Anthropic $6.5557，调用 21,600 次境外 + 43,200 次 Volcano。

**正式跑实测 token**（源：`formal/responses.jsonl` 的 `usage_*` 列，64,800 条求和）：输入 **48,552,046**、输出 **3,369,795**、合计 **51,921,841**；其中 reasoning **159,948**（**已含在 output 内，不得再加**）、cached 命中 **9,171,974**。

## 7. A-1 至 A-22 索引

完整正文见 `amendments.md`（条目与 `drafts/amendments_draft.md` 逐字一致）。“影响分析”指是否改变进入分析的数据、任务身份、模型可用格或估计量定义，或是否要求重跑。

| 编号 | 一句话 | 时点 | 影响分析 |
|---|---|---|---|
| A-1 | M2 放行门槛固定为每模型 12/12。 | 预实验前 | 否（只改放行判定） |
| A-2 | 6 个 pilot 任务取自正式 300 之外的保留任务，并证明零交集。 | 预实验前 | 否（pilot 不进分析） |
| A-3 | GPT-6.2-Sol 取最低可用档 `reasoning_effort=low`，按实测思考 token 重算预算。 | 预实验前 | 否（请求参数） |
| A-4 | T3 用户请求改写为 T1 的计数型句式。 | 预实验前 | 是（T3 提示文本） |
| A-5 | A-4 模板写入生成器，重生成 204 条用例，G5 复检 15/15。 | 预实验前 | 是（T3 用例） |
| A-6 | Anthropic 接口按当前 Messages API 落地；Claude 无 JSON mode，M1 记 unsupported 且不发请求。 | 预实验前 | 是（Claude M1 整格缺失） |
| A-7 | Claude M2 的 T1 schema 去掉 `uniqueItems`（同 DEV-3），离线校验器仍查重。 | 预实验前 | 否（请求体） |
| A-8 | Volcano 四模型由阿里云主机直连官方 Ark 端点；附录取回列修复。 | 预实验前 | 否（传输与派生列） |
| A-9 | Anthropic 批次的 `custom_id` 改为哈希，`job_id` 仍是主键。 | 预实验前 | 否（批次标识） |
| A-10 | Volcano 以并发 16 运行，仅受 Coding Plan 三窗口限速。 | 正式跑前 | 否（调度） |
| A-11 | 正式作业集由 `formal_prepare.py` 确定性生成；B 档按固定种子抽 50 任务/族。 | 正式跑前 | 是（job 集与 B 档任务身份） |
| A-12 | Volcano 改流式读作业文件并迁至腾讯云主机；并发后降至 8。 | 正式跑前，部分在跑中 | 否（传输与主机） |
| A-13 | `merge_runs.py` 修复相对 `--runs-root` 下的 manifest 路径序列化。 | 跑中（合并之后） | 否（合并内容逐字不变） |
| A-14 | 295 条早期正式记录的只读取证：294+1 非重复，全片 0 重复 `job_id`。 | 跑中 | 否（只读审计） |
| A-15 | Volcano 尾块拆为第二进程，`merge_runs.py` 增 `--extra-runs-root`。 | 跑中 | 否（调度与合并记账） |
| A-16 | `release_report.py` 可在无 `json_repair` 下复现，Sol 正式 token 每次现算。 | 跑后、H2 前 | 否（仅报告） |
| A-17 | H2 按 DEV-5 contingency 跑 18 格 / 99.722%，不改冻结协议。 | 跑后、H2 前 | 是（格数与区间水平） |
| A-18 | 完整性检查不再以空正文为门槛，改为披露。 | 跑后、H2 前 | 否（门槛与披露） |
| A-19 | 打分 CSV 增加 `task_id` 与 `rule` 列。 | 跑后、H2 前 | 否（分数值不变） |
| A-20 | 分析层误读 M2，改为按协议的 M0/correction 取行并重跑。 | 看到 H2 结果后 | 是（重跑，格集合改变） |
| A-21 | 按 `analysis.unit` 在任务内平均重复并重导出 CSV。 | 看到 H2 结果后 | 是（重跑，显著格 4 → 6） |
| A-22 | 探索性计划留给实现的六处口径；E3 补入 B 档。 | 看到探索性结果后 | 是（E1–E3 范围与报送口径） |

## 8. 局限（Limitations）披露清单

| 项 | 事实 | 建议表述 | 来源 |
|---|---|---|---|
| 空回复 | 7 条空正文：5 条无 tool_calls（全为 Kimi K3.1 Pro、`finish_reason=stop`），2 条带 tool_calls（Doubao） | 按冻结 `analysis.missing` 的 “no content exclusions”，空回复不排除、由打分器记为失败，不是完整性失败；列出 5 个 Kimi `job_id` 与涉及格 | `integrity_report.json` |
| Sol 思考 token | 正式均值 **0.121667**（1,200 条中 5 条非零，合计 146）；pilot 为 0 | 报“正式实测均值 0.122、5/1200 非零、pilot 为 0”，不设阈值、不插补 | `integrity_report.json` |
| Opus 思考 token | 正式均值 **12.0825**（1,200 条中 519 条非零，合计 14,499）；pilot 放行表均值 13.833（n=24） | 明确“思考无法关闭”，按实测记录并据此重算预算，注明 pilot 与正式口径不同 | `integrity_report.json` / `release_report.json` |
| GLM 思考 token | 均值 **13.454**（10,800 条全部非零，合计 145,303） | 说明 GLM 侧思考无法关闭，其 output 已含 thinking | `integrity_report.json` |
| 思考 token 口径 | GPT/Claude/GLM 的 reasoning 均含在 output 内（本文件已按此汇总） | 报 token 时不得把 reasoning 与 output 相加 | `responses.jsonl` `usage_*` |
| **Claude M0 接受率低** | M0/correction、R0e、任务内平均后：Haiku **0.0567**、Sonnet **0.1967**，其余模型 0.964–1.000 | 说明这两个模型的 M0 端点被 schema 解析失败主导，未被接受的输出按冻结规则记为失败而非排除，分母仍为全部任务；因此这两个模型在 M0 下的 Δ 很大程度上反映两种策略下输出可解析 JSON 的比例之差，而非答案本身的对错，零宽/窄区间应读作“无差异且无方差”而非精确零效应；这也是 E1/E3 里 Haiku、Sonnet 规则极差最大的原因 | `score_rows.csv`（见 `formal/SCORE_ROWS.md`） |
| **A-20 事后修正** | 首版分析层按 `(model, family, rule)` 聚合，缺 mode/condition 键，M2 行按 CSV 顺序覆盖 M0，等于分析了 M2 | 如实披露为分析实现缺陷，修正后重跑；修复前后 H2 都是 0 强翻转，但显著格集合改变（修复前 Haiku|T2、Kimi|T2、Doubao|T1、Doubao|T2） | `amendments.md` A-20、`analysis_pre_fix.json` |
| **A-21 事后修正** | 首版只用 repeat 0，与 `analysis.unit`（任务内平均）不符；修正后显著格 4 → 6 | 如实披露该口径错误与重跑，注明修正后结论方向不变、显著格增加 | `amendments.md` A-21 |
| **A-22 第⑤条时序** | E2“第一名”的并列集合口径是**看到首轮执行结果之后**才改的（首版按列表顺序断并列）；两种口径下正文 18 格结论一致，附录变化数 1 → 3 | 若正文引用“第一名是否随规则改变”，写“1 处唯一换位、另 2 处并列伸缩”，并注明该口径为结果后修订 | `amendments.md` A-22 |
| Claude M1 不可用 | Anthropic 无 JSON mode，三模型 M1 全部 `structural_missing`、不发请求；境外调用 25,200 → 21,600 | 说明 Haiku/Sonnet 只有 M0、M2 两模式（7,200 而非 10,800），属设计内“按模型支持”而非数据缺失 | A-6 / A-11 |
| 预授权前 294 条 | 09:19:43–09:20:05Z 在腾讯云主机发出 294 条 Volcano 请求，已隔离、从未合并、从未分析，消耗 294 次窗口额度 | 如实披露为操作偏差，与正式 shard 分离；正式 shard 从空开始 | A-12 |
| 295 条早期记录 | 09:28:41–09:29:01Z 的 295 条在授权开跑后 1m42s–3m08s，属正式 shard；全片 0 重复 `job_id` | 说明“294+1”曾误述为重复，实为 294 条隔离记录 + 1 条仅在隔离 `http_attempts` 的 429，不构成重复 | A-14 |
| 尾块种子重复 | tail shard 前 30,000 行是主分片逐字复制，合并后 `superseded_records = {volcano: 30000}` | 说明这是拆分记账，不是重复计费或重复响应；合并按“额外根先读、同 `job_id` 后写覆盖”得到原行 | A-15 / `responses_merge.json` |
| 零宽区间 | H2 的 GLM|T3、Kimi|T1，以及 B 档 5 格为 [0, 0] | 说明该格两策略结果完全一致、无 discordant 任务，bootstrap 退化，不能解读为“精确零效应” | `analysis.json` |
| H2 格数差异 | 冻结协议顶层写 21 格 / 99.762%，实际用 contingency 的 18 格 / 99.722% | 说明 21 为笔误、经作者 2026-12-13T14:08Z 确认；协议文件未改，分析同时保留 frozen 与 effective 两值 | A-17 / `analysis.json` |
| 探索性分析性质 | E1–E3 与 B 档均为事后定义、95%、未校正 | 明确标注“探索性、不作假设检验结论”，不与 H2 混排在同一证据层级 | `exploratory_plan.md` / `exploratory.json` |
| 大文件未入库 | `formal/responses.jsonl` 140.7 MB、`formal/jobs.jsonl` 193 MB、`formal/score_rows.csv` 114.4 MB | 说明原始响应在 `runs_formal/`、`runs_formal_tail/`（已入库），合并文件可按 `RESPONSES_MERGE.md` 重建，打分 CSV 可按 `SCORE_ROWS.md` 重建 | `RESPONSES_MERGE.md` / `SCORE_ROWS.md` |
| 传输异构 | Anthropic/OpenAI 走 Batch，Volcano 走直连流式 | 说明三者接口不同但请求内容、任务与判定规则一致，批次与直连的时延差异不影响分析 | A-6/A-8/A-10/A-12 |
| 别名返回 | 如 `claude-haiku-5-5`、`deepseek-v4-1-flash` 等返回名与请求名不同 | 已用允许集合逐条校验通过，报告中注明别名映射 | `integrity_report.json` `returned_model_check` |

## 9. 可直接引用的一句话结论

- 主终点：18 个 A 档格、99.722% Bonferroni 区间下，H2 的强翻转假设**未获支持**（0 个强翻转；6 格 binding 更好，12 格无差异，无 boundary 更好）。
- 次要终点：唯一可计算的 `any_judgement_change` 为 **0 格变化**；其余 7 项因冻结协议无可执行定义而**未计算**。
- 【探索性】B 档：9 格中 2 格 binding 更好、7 格无差异；R1e 下 Opus|T2 由 `no_difference` 变为 `boundary_better`，是唯一判定变化，仅作披露。
- 【探索性】E1–E3：规则敏感性几乎全部来自 M0 的解析失败（M2 下八条规则同值、极差恒为 0）；排名在 T1/T2 稳定（9/18 格 tau = 1.000），T3 的 M0 格最低（tau 0.267）；第一名在正文 18 格无变化，附录 1 处唯一换位、2 处并列伸缩。
- 完整性：64,800/64,800 全对齐，0 缺失、0 重复、0 截断、0 usage 缺失，`overall_pass = true`。
