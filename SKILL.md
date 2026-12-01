---
name: literature-knowledge-graph
description: "从科研论文（一篇或多篇）构建可复核、带证据、可查询的文献知识图谱，主打跨篇实体对齐。触发条件：围绕论文抽取实体与关系、构建知识图谱、别名归一/实体对齐、绑定证据（source_id/paragraph_id/原文短引）、图谱查询或增量更新。适用于科研阅读、文献对比与知识结构化。"
---

# 文献知识图谱构建（带证据、主打跨篇实体对齐）

把论文转化为**可复核、可查询**的知识图谱。一条铁律贯穿始终：

> **每个实体节点、每条关系边，都必须回到原文**：独立论文 `source_id` + 组织方 JATS `paragraph_id` + 逐字原文 `quote`。三者缺一，不得写入图。

## 运行时输入

- `/input/case.json`：案例元信息 + `output_contract` 字段清单。
- `/input/task.md`：任务说明、材料路径、输入约束。
- 材料（按实际路径读取）：`corpus-manifest.json`（各篇 DOI/作者/许可证；根元数据只属 primary）、`material.json`（段落索引）、`primary-material.json`（source_id=`primary`）、`secondary-material.json`（source_id=`secondary`），可选 `secondary-publisher.xml`（供核对，非独立证据源）。
- 工作目录 `/app/work`；最终结果写入 `/app/output`。

## 运行时输出

1. `result.json`：含 `case_id` + `output_contract` 声明的**全部字段** + 状态/证据边界/不确定性/变更记录。
2. `graph.json`：节点、边、对齐、查询、增量记录、不确定性。
3. `graph.graphml` 与 `graph.png`：可读图谱导出（真实渲染预览）。

状态诚实：`success` 全部完成 / `partial` 部分完成并写明边界 / `failed` 写明原因与可人工接管位置 / `indeterminate` 写明为何无法判断。**不编造缺失的软件状态或科学数据。**

## 实体与关系（只抽原文真实出现的）

实体类型：`researcher`（研究者/团队）、`material`（材料/化合物/样品/数据集/模型实例）、`method`（方法/工具/流程）、`task`（任务/问题）、`metric`（指标）、`conclusion`（结论）、`condition`（条件）。

**抽得准**：每个实体必须真实出现在原文，`quote` 逐字保留，`label` 用原文表述；禁止用常识补概念；`author_voice` 区分 `self`（作者自述）与 `other`（转述他人）。**宁缺毋滥，不为凑数虚构。**

关系类型与方向：`uses`（使用）、`compares`（比较）、`outperforms`（优于，须带 `conditions`）、`supports`（支持）、`contradicts`（矛盾）、`measures`（度量）、`applies_to`（适用于）、`part_of`（组成）、`same_as`（跨篇对齐指向 canonical 节点）。

**连得对**：类型、方向、条件必须与原文一致；共现、综述转述、推测**不得**写成直接证据边（只能记入 `uncertainty`）。

证据强度：`direct`（原文直陈）、`inferred`（可复核推导，如缩写展开）、`weak`（共现/转述/背景，只进 `uncertainty` 不建边）。

完整性目标：每篇尽量 **≥15 个实质节点、≥8 条关系边**，六类实体（researcher/material/method/task/metric/conclusion）全覆盖；宁缺毋滥，不足则如实说明，不虚构。

## 工作流（证据先行两遍法：先抽逐字证据，再建图）

先读 `/input/case.json` 与 `/input/task.md`，确认材料路径与 `output_contract` 字段。

**第一遍：只抽证据片段（spans）**。逐篇、逐段读原文，把能支撑"谁、是什么、做了什么、得出什么"的句子**逐字摘录**，形成证据清单（`quote` + `source_id` + `paragraph_id`）。`quote` 必须与源文本逐字一致（可截取片段，不得改写），`paragraph_id` 用 JATS 段落 ID。**尽量覆盖两篇的全部段落，不集中在开头几段。** 示例：

```text
span_001 | primary   | p1.2 | "We fine-tune GPT-4 on the MedQA benchmark."
span_002 | primary   | p1.3 | "GPT-4 achieves 90.2% accuracy."
span_003 | secondary | p2.5 | "Llama-3-70B outperforms GPT-4 on our test set."
```

**第二遍：只从证据片段推导实体与关系**。每个节点/边必须引用至少一个 span；没有 span 支撑的对象不写入，且不得出现没有 `quote` 的条目。

1. 从 spans 抽实体（type/label/quote/paragraph_id/source_id/author_voice）。
2. 从 spans 抽关系（type/quote/conditions），类型/方向/条件与原文一致。
3. **实体对齐（跨篇与篇内，主打）**：按下方规则 merge 或 must_not_merge，均写非空 `basis`。
4. **至少 5 条查询（实际执行）**：用 `scripts/kg.py query` 执行，每条填满 `result_nodes / result_edges / evidence / undetermined`，结果 ID 真实存在。
5. **强制逐字校验**：`python3 scripts/kg.py validate graph.json --sources <材料>`；任一 quote 未逐字出现 → 改回原文片段或删除该条目，直到通过。
6. **导出与交付**：`python3 scripts/kg.py export graph.json --out /app/output` 生成 GraphML+PNG；写 `result.json`（对齐 `output_contract` 全部字段 + `case_id`）。

## 实体对齐（主打：对得齐）

归一按证据强弱逐级判定：

1. **原文等价声明**（"X（即 Y）"/"also known as"/缩写定义）→ `merge`，direct。
2. **缩写展开**（"全称（缩写）"首次定义）→ `merge` + 缩写写入 `aliases`。
3. **上下文强一致**（样品编号、模型实例 ID、指标数值一致）→ `merge`，inferred。
4. **仅同名/同通用术语**（两篇都用 "BERT"、"accuracy" 但无 1–3 级证据）→ **不合并**，`must_not_merge`。
5. **同名冲突**（同名指向不同对象）→ 必须 `must_not_merge` + 差异依据。

硬规则：`merge` 与 `must_not_merge` 的 `basis` 必须非空且能回到证据三件套；`same_as` 边必须对应 `merge` 记录；不强迫每个别名都合并；不同论文的条件/样本/数值**不得**合成一个结论；同篇多种文件格式不算跨篇证据；相同方法/材料术语不代表相同物理样品、模型实例、数据集或实验条件。

## Schema（graph.json）

```json
{
  "case_id": "...",
  "papers": [{"source_id": "primary", "doi": "...", "title": "...", "authors": [], "license": "..."}],
  "nodes": [
    {"id": "n0001", "label": "规范名", "type": "method", "source_id": "primary",
     "paragraph_id": "JATS段落ID", "quote": "逐字短引", "author_voice": "self|other",
     "evidence_strength": "direct|inferred|weak", "aliases": [], "attributes": {},
     "merged_from": [], "merge_basis": "", "conflicts": []}
  ],
  "edges": [
    {"id": "e0001", "source": "n0001", "target": "n0002", "type": "uses",
     "source_id": "primary", "paragraph_id": "JATS段落ID", "quote": "逐字短引",
     "conditions": "", "evidence_strength": "direct|inferred", "confidence": "high|medium|low"}
  ],
  "alignments": [
    {"kind": "merge|must_not_merge", "ids": ["n0001","n0010"], "basis": "依据", "source_ids": ["primary","secondary"]}
  ],
  "queries": [
    {"id": "q1", "query": "...", "type": "...", "result_nodes": [], "result_edges": [], "evidence": [], "undetermined": []}
  ],
  "change_records": [{"kind": "add|merge|conflict", "detail": "...", "source_id": "secondary"}],
  "uncertainty": [{"item": "...", "kind": "co-occurrence|paraphrase|unreported|conflict|same_name", "source_ids": [], "paragraph_ids": [], "reason": "..."}],
  "status": "success|partial|failed|indeterminate"
}
```

`paragraph_id` 是组织方 JATS 段落 ID，**不是 PDF 页码**。

## 从原文到图谱（few-shot 示意，非正式案例）

下面的映射方式照做即可；ID、句子与内容均为示意。

原句（示意）：
- primary `p1.2`：`"We fine-tune GPT-4 on the MedQA benchmark."`
- secondary `p2.5`：`"Llama-3-70B outperforms GPT-4 on our test set."`

第一遍逐字摘录 span：

```text
s1 | primary   | p1.2 | "We fine-tune GPT-4 on the MedQA benchmark."
s2 | secondary | p2.5 | "Llama-3-70B outperforms GPT-4 on our test set."
```

第二遍由 span 推导（`quote` 直接取 span 内的原文短引，逐字）：

```json
{"id":"n0001","label":"GPT-4","type":"material","source_id":"primary","paragraph_id":"p1.2","quote":"GPT-4","author_voice":"self","evidence_strength":"direct"}
{"id":"n0002","label":"MedQA","type":"material","source_id":"primary","paragraph_id":"p1.2","quote":"MedQA benchmark","author_voice":"self","evidence_strength":"direct"}
{"id":"n0003","label":"fine-tune GPT-4","type":"method","source_id":"primary","paragraph_id":"p1.2","quote":"fine-tune GPT-4","author_voice":"self","evidence_strength":"direct"}
{"id":"n0004","label":"Llama-3-70B","type":"material","source_id":"secondary","paragraph_id":"p2.5","quote":"Llama-3-70B","author_voice":"self","evidence_strength":"direct"}
{"id":"n0005","label":"GPT-4","type":"material","source_id":"secondary","paragraph_id":"p2.5","quote":"GPT-4","author_voice":"self","evidence_strength":"direct"}
```

关系（方向 + 逐字 quote + 条件；`outperforms` 必须带 `conditions`）：

```json
{"id":"e0001","source":"n0003","target":"n0001","type":"uses","source_id":"primary","paragraph_id":"p1.2","quote":"fine-tune GPT-4","evidence_strength":"direct"}
{"id":"e0002","source":"n0004","target":"n0005","type":"outperforms","source_id":"secondary","paragraph_id":"p2.5","quote":"outperforms GPT-4 on our test set","conditions":"on our test set","evidence_strength":"direct"}
```

跨篇对齐（n0001 与 n0005 同名 GPT-4，名称一致可合并）：

```json
{"kind":"merge","ids":["n0001","n0005"],"basis":"两篇均指 GPT-4 模型，名称一致","source_ids":["primary","secondary"]}
```

n0005 并入 n0001（`n0001.merged_from=["n0005"]`）。若原文显示两篇的 "GPT-4" 是不同版本/配置且无同指证据，则改 `must_not_merge`。

查询（结果 ID 必须真实存在于图）：

```json
{"id":"q1","query":"哪些模型在 MedQA 上被微调或被比较？","result_nodes":["n0001","n0003","n0004"],"result_edges":["e0001","e0002"],"evidence":[{"source_id":"primary","paragraph_id":"p1.2","quote":"We fine-tune GPT-4 on the MedQA benchmark."}],"undetermined":[]}
```

注意 `author_voice`：句子是"本文作者自己的结果/陈述"→ `self`；是"转述他人（如 'Smith et al. report…'）"→ `other`，此时 `evidence_strength` 降为 `inferred/weak`，且不据其建立 `outperforms/supports/contradicts` 直接证据边。

## 配套脚本（scripts/kg.py，仅 Python 标准库）

- `python3 scripts/kg.py validate graph.json --sources <材料文件或目录>` —— 结构与逐字 quote 校验，失败逐条修复。
- `python3 scripts/kg.py coverage graph.json` —— 覆盖度核对（预算允许时做）。
- `python3 scripts/kg.py query graph.json <neighbors|relations|evidence|lookup> <参数>` —— 实际执行查询并回填。
- `python3 scripts/kg.py export graph.json --out /app/output` —— 生成 GraphML+PNG。

脚本定位顺序：先按 SKILL.md 所在目录相对路径 `scripts/kg.py`，再试 `/skills/weekly-skill/scripts/kg.py`、`/app/submission/scripts/kg.py`。

## 异常处理

| 情况 | 处置 |
|-|-|
| 材料缺失 / 路径无效 | 不猜路径；记 `status`+`uncertainty`，完成可完成部分 |
| 正文无法解析 | 用 `material.json` 与 JATS XML 兜底；仍不可读标 `failed`+可接管位置 |
| 实体同名冲突 | 不合并，写 `must_not_merge`+依据 |
| 关系证据冲突（两篇相反结论） | 分别保留独立边+来源，不合成一个结论；记 `uncertainty` |
| 查询无结果 | 如实返回空集并说明，不编造命中 |
| 无法判断 | 写 `indeterminate`，不写成事实 |

## 自查清单（写 result.json 前）

- [ ] 读了 `case.json` 与 `task.md`，`output_contract` 字段全部落入 `result.json`
- [ ] 每个实质节点/边有 `source_id`+`paragraph_id`+`quote`，quote 通过 `validate --sources` 逐字校验
- [ ] 实体只来自原文，无常识补全；`author_voice` 区分 self/other
- [ ] 关系类型/方向/条件与原文一致，无共现/转述冒充直接证据
- [ ] 对齐：`merge`/`must_not_merge` 的 `basis` 非空，不强迫合并，不同对象不错误合并
- [ ] 至少 5 条查询，每条填满四字段，证据带三件套，结果 ID 真实存在
- [ ] secondary 增量写入 `change_records`；导出 GraphML+PNG；状态诚实
