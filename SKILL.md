---
name: literature-knowledge-graph
description: "从科研论文（一篇或多篇）构建可复核、带证据、可查询的文献知识图谱。触发条件：用户要求围绕论文抽取实体与关系、构建知识图谱、做实体对齐/别名归一、绑定证据（source_id/paragraph_id/原文短引）、图谱查询、增量更新，或要求'把论文转成带证据的节点与边'。适用于科研阅读、文献对比、证据溯源与知识结构化。"
---

# 文献知识图谱构建（带证据绑定）

本 Skill 将一批论文转化为**可复核、可查询、可增量更新**的文献知识图谱。两条铁律贯穿始终：

1. **每个实体节点、每条关系边，都必须回到原文证据**：独立论文 `source_id` + 组织方 JATS `paragraph_id` + 逐字原文短引 `quote`。三者缺一，不得写入图。
2. **完整性有硬基线**：每篇论文、每类实体、每条查询都要做到位，不允许只交零散节点或空查询。

## 适用条件

- 输入为 1 篇或 N 篇科研论文（结构化 JSON/Markdown/纯文本段落；可能含 JATS XML 供核对）。
- 目标是把论文组织为**实体—关系—证据**三层结构，并回答真实查询。
- 需要跨篇对齐与增量更新（新论文加入时保留既有节点与编号）。

不适用：需要图像像素、补充附件或底层实验数据才能回答的数值推断题；本 Skill 不推测缺失数值。

## 运行时输入契约（先读，再动手）

评测容器运行时，原始输入在：

- `/input/case.json` —— 案例元信息与输出契约（`output_contract` 字段清单）。
- `/input/task.md` —— 本案例的任务说明、材料路径、输入约束与评分证据范围。

材料按 `case.json`/`task.md` 给出的实际路径读取，常见为：

- `corpus-manifest.json` —— 各篇 DOI、作者、来源哈希与许可证；根 `DOI/title/authors` 只属于第一篇（primary），**不得套到第二篇**。
- `material.json` —— 各篇正文段落的汇总索引（段落 ID 与来源映射）。
- `primary-material.json` —— 原论文（`source_id` 记为 `primary`）。
- `secondary-material.json` —— 新增论文（`source_id` 记为 `secondary`）。
- `secondary-publisher.xml`（如提供）—— 供核对行内公式/上下标线性化，不是独立证据来源。

**工作目录** `/app/work`；**最终结果与可编辑产物**写入 `/app/output`。

## 运行时输出契约

每个案例在 `/app/output/` 交付：

1. `result.json` —— 含 `case_id` 与 `task.md`/`case.json` 中 **`output_contract` 声明的全部字段**；外加本 Skill 标准字段。**先读合同，逐字段对齐，缺一不可。**
2. `graph.json` —— 规范图谱（节点、边、对齐、查询、增量记录、不确定性）。
3. `graph.graphml` 与 `graph.png` —— 可读图谱导出与真实渲染预览。
4. 其他 `output_contract` 要求的可编辑产物，附真实渲染的 PDF/PNG 预览。

`result.json` 标准字段（满足 `output_contract` 前提下至少包含）：

```json
{
  "case_id": "从 case.json 读取",
  "status": "success | partial | failed | indeterminate",
  "input": {"materials": ["...实际路径..."], "manifest": "corpus-manifest.json 摘要"},
  "graph": "graph.json",
  "summary": {"node_count": 0, "edge_count": 0, "query_count": 0, "alignment_count": 0},
  "queries": ["至少 3 条实际执行的查询及其结果与证据"],
  "evidence_and_boundary": {"sources": [], "unreported": [], "conflicts": [], "indeterminate": []},
  "change_records": ["新增 / 合并 / 冲突关系的处置记录"],
  "artifacts": {"graph_json": "graph.json", "graphml": "graph.graphml", "preview": "graph.png"},
  "uncertainty": []
}
```

状态诚实：`success` 全部完成；`partial` 部分完成并写明边界；`failed` 写明原因与可人工接管位置；`indeterminate` 写明为何无法判断。**不编造缺失的软件状态或科学数据。**

## 完整性基线（硬性要求，交付前必须达标）

- **节点数**：每篇论文至少 **15 个实质节点**；两篇合计至少 **30 个**。
- **边数**：每篇论文至少 **8 条关系边**；两篇合计至少 **16 条**。
- **实体类型覆盖**：六类实体 `researcher / material / method / task / metric / conclusion` **每类都要尝试**，原文出现就必须有节点；确实不存在则写依据，不得静默跳过。`condition` 作为补充类型，出现即抽。
- **关系类型覆盖**：`uses / compares / outperforms / supports / contradicts / measures / applies_to / part_of / same_as` 中，凡原文有证据支持的都要建边，不挑类型。
- **证据字段**：每个实质节点/边含 `source_id + paragraph_id + quote`，`quote` 为逐字原文。
- **查询**：至少 **5 条**实际执行的查询，每条填满 `result_nodes / result_edges / evidence / undetermined` 四字段；`evidence` 每条证据带 `source_id + paragraph_id + quote`。
- **对齐记录**：跨篇同对象有 `merge`+`merge_basis`；不同对象/冲突有 `must_not_merge`。
- **增量记录**：secondary 的新增/合并/冲突写入 `change_records`。
- **不确定性记录**：`uncertainty` 必须结构化且**非空**——只要存在 `weak` 证据、共现、转述、未报告或源内冲突，就要有对应条目，写明 kind 与依据。

用 `coverage` 命令机械核对基线：

```bash
python3 scripts/kg.py coverage graph.json
```

`nodes_below_baseline / edges_below_baseline / missing_required_node_types` 必须全部为 `false`/空，否则补齐再继续。

## 严谨性规则（rigor，硬性要求）

1. **强论断必须带条件**：`outperforms / supports / contradicts` 三类边必须写 `conditions`，`outperforms` 还须 `quote` 含明确比较表述（优于/超过/更高/更好/优于等）或数值对比；否则不建边，记入 `uncertainty`。
2. **same_as 必须对齐记录**：每条 `same_as` 边必须对应 `alignments` 中一条 `kind=merge` 记录（ids 含两端），且该记录写 `basis`。
3. **weak 必须进 uncertainty**：`evidence_strength=weak` 的节点必须能在 `uncertainty` 中找到对应说明；否则要么升为 `inferred/direct`（需补证），要么删除。
4. **查询结果可回溯**：每条查询的 `result_nodes/result_edges` 必须引用图谱中真实存在的节点/边 ID；不得写不存在的 ID 冒充命中。
5. **结构化不确定性**：`uncertainty` 每条写成 `{"item", "kind", "source_ids", "paragraph_ids", "reason"}`，kind ∈ `co-occurrence | paraphrase | unreported | conflict | same_name`。
6. **数值带单位**：`attributes` 中写入数值时，若原文给出单位必须一并写；不推断缺失单位。

`kg.py validate` 会机械拦截上述违规（`outperforms` 无条件、`same_as` 无对齐记录、查询结果 ID 不存在等），修复到 `OK` 才能继续。

## 实体类型（只抽取论文中真实出现的对象）

| type | 含义 |
|-|-|
| `researcher` | 研究者/作者/团队 |
| `material` | 材料/化合物/样品/数据集/模型实例 |
| `method` | 方法/技术/流程/软件工具 |
| `task` | 任务/研究问题 |
| `metric` | 指标/度量 |
| `conclusion` | 结论/论断 |
| `condition` | 实验/适用条件 |

**抽得准的三条铁律**：
1. 每个实体必须来自原文，`quote` 逐字保留；禁止用模型常识补概念。
2. `author_voice` 区分 `self`（作者自述/本文结果）与 `other`（转述他人）；`other` 节点不升级为本文结论。
3. 数值/单位只有原文写明才写入 `attributes`；不推断图像、附件或线性化公式之外的缺失数值。

## 关系本体（只建有证据支持的关系）

| type | 语义与方向 |
|-|-|
| `uses` | 使用/采用 |
| `compares` | 比较/对比 |
| `outperforms` | 优于/超过（须有原文比较条件与结论） |
| `supports` | 支持/验证 |
| `contradicts` | 矛盾/反驳（须原文明确） |
| `measures` | 度量/评估 |
| `applies_to` | 适用于 |
| `part_of` | 组成/属于 |
| `same_as` | 同一对象（跨篇对齐合并时指向 canonical 节点） |

**连得对**：类型、方向、条件必须与原文一致。共现、综述转述、推测**不得**写成 `uses/outperforms/supports/contradicts` 直接证据边；只能到共现/转述强度的，记入 `uncertainty` 不建边。`outperforms` 必须带条件。

## 证据先行工作流（quote-first，防臆造）

**两遍法，先抽证据、后建图**：

**第一遍：只抽证据片段（spans）**。逐段读原文，把能支撑"谁、是什么、做了什么、得出什么"的句子**逐字摘录**下来，形成证据清单：

```text
span_001 | primary   | p1.2 | "We fine-tune GPT-4 on the MedQA benchmark."
span_002 | primary   | p1.3 | "GPT-4 achieves 90.2% accuracy."
span_003 | secondary | p2.5 | "Llama-3-70B outperforms GPT-4 on our test set."
```

`paragraph_id` 必须用材料里的 JATS 段落 ID，`quote` 必须与源文本逐字一致（可截取片段，但不得改写）。

**第二遍：只从证据片段推导实体与关系**。每个节点/边都必须引用至少一个 span；没有 span 支撑的对象**不写入**。这一步禁止产生任何没有 `quote` 的条目。

**机械校验 quote 是否逐字出现在源文本**（强制）：

```bash
python3 scripts/kg.py validate graph.json --sources <材料文件或目录>
```

任一 quote 校验失败 → 把该 quote 改成源文本中真实存在的逐字片段，或删除该节点/边。**通过这条校验，才能保证"从原文真实推导"。**

## 图谱 Schema（graph.json）

```json
{
  "case_id": "...",
  "papers": [{"source_id": "primary", "doi": "...", "title": "...", "authors": [], "license": "...", "manifest_ref": "corpus-manifest.json"}],
  "nodes": [
    {
      "id": "n0001",
      "label": "规范名",
      "type": "method",
      "source_id": "primary",
      "paragraph_id": "JATS 段落 ID",
      "quote": "原文短引（逐字）",
      "author_voice": "self | other",
      "evidence_strength": "direct | inferred | weak",
      "aliases": ["别名", "缩写"],
      "attributes": {"仅在原文写明时": "值"},
      "merged_from": ["被合并节点 id，可为空"],
      "merge_basis": "合并依据，可为空",
      "conflicts": ["不得合并的对象/冲突，可为空"]
    }
  ],
  "edges": [
    {
      "id": "e0001",
      "source": "n0001",
      "target": "n0002",
      "type": "uses",
      "source_id": "primary",
      "paragraph_id": "JATS 段落 ID",
      "quote": "原文短引",
      "conditions": "适用条件，可为空",
      "evidence_strength": "direct | inferred",
      "confidence": "high | medium | low"
    }
  ],
  "alignments": [
    {"kind": "merge | must_not_merge", "ids": ["n001","n010"], "basis": "依据", "source_ids": ["primary","secondary"]}
  ],
  "queries": [{"id": "q1", "query": "...", "type": "...", "result_nodes": [], "result_edges": [], "evidence": [], "undetermined": []}],
  "change_records": [{"kind": "add | merge | conflict", "detail": "...", "source_id": "secondary"}],
  "uncertainty": [{"item": "...", "reason": "共现/转述/缺失/冲突"}],
  "status": "success | partial | failed | indeterminate"
}
```

`source_id` 与 `paragraph_id` 是**组织方 JATS 段落 ID，不是 PDF 页码**；本包无 PDF 页码，禁止把自建 "第 1 页" 称作原 PDF 页码。

## 证据强度分级

- `direct`：原文直接陈述（作者自述本文对象/结论）。
- `inferred`：由原文清晰推导（如缩写展开、方法归属），可复核。
- `weak`：仅共现、他人转述或背景，**不能**据此建立直接证据边，只能作为候选记入 `uncertainty`。

## 工作流（按序执行）

### 第 1 步：识别输入与问题边界
读 `/input/case.json` 与 `/input/task.md`。确认材料路径、`output_contract` 字段、任务要求、证据范围。材料缺失或路径无效：不猜路径，记入 `status` 与 `uncertainty`，继续完成可完成部分。

### 第 2 步：载入材料并建立来源清单
读 `corpus-manifest.json` 与 `material.json`，为每篇建立 `source_id`。**根 DOI/title/authors 只归属 primary**；secondary 用自身元数据（无则只标 `source_id: secondary`）。确认每段 `paragraph_id` 与来源的对应。

### 第 3 步：第一遍——逐段抽取证据片段（quote-first）
逐篇、逐段读原文，按"证据先行"把支撑性句子逐字摘录为 span 清单（quote + source_id + paragraph_id）。**先不写实体/关系**。确保 spans 覆盖两篇论文，且尽量覆盖多个段落（不集中在开头几段）。

### 第 4 步：第二遍——只从 spans 推导实体
从 spans 抽取真实出现的实体，按 Schema 写 `nodes`；每条节点引用对应 span 的 `quote`/`paragraph_id`/`source_id`。对照**完整性基线**补足六类实体；某类确实不存在则记 `uncertainty`。

### 第 5 步：只从 spans 推导关系
在已抽取实体间，依据原文建立关系边，写 `quote`/`conditions`/`evidence_strength`。共现/转述/推测不建边，记入 `uncertainty`。`outperforms` 必须带条件。对照基线补足关系类型。

### 第 6 步：实体对齐（跨篇与篇内）
1. 机械归一（大小写、空白、全称↔缩写），别名写入 `aliases`。
2. 只有证据表明是同一物理样品/模型实例/数据集/任务实例才合并（`merge` + `merge_basis`）。
3. 禁止强迫合并；相同通用术语不代表相同实例；不同论文的条件/样本/数值不能合成一个结论——记 `must_not_merge`。
4. 同篇多格式之间对齐不算跨篇证据。

### 第 7 步：来源绑定 + 机械校验（硬门禁）
1. 逐条核对 `source_id` + `paragraph_id` + `quote` 三件套。
2. 执行：
   ```bash
   python3 scripts/kg.py validate graph.json --sources <材料文件或目录>
   ```
   修复所有 quote-not-found 与结构错误，直到 `OK`。
3. 执行 `coverage` 核对完整性基线，`below_baseline`/`missing_required_node_types` 必须为空。

### 第 8 步：图谱查询（至少 5 条，实际执行）
至少执行 5 条真实查询，每条填满 `result_nodes/result_edges/evidence/undetermined`，且结果 ID 必须真实存在于图谱中。查询类型建议：实体邻域、关系类型检索、证据溯源、跨篇同对象、方法↔指标、关系路径。用脚本执行并回填：

```bash
python3 scripts/kg.py query graph.json neighbors <node_id>
python3 scripts/kg.py query graph.json relations <type>
python3 scripts/kg.py query graph.json evidence <node_id>
```

### 第 9 步：增量更新（secondary 视为新增论文）
保留 primary 既有节点与编号；secondary 建新节点；跨篇同对象才合并；新增/合并/冲突写入 `change_records`（`add|merge|conflict`）。

### 第 10 步：导出与交付
```bash
python3 scripts/kg.py export graph.json --out /app/output
```
产出 `graph.graphml` 与 `graph.png`。随后写 `result.json`（对齐 `output_contract` 全部字段 + `case_id`），把 `graph.json`/`graph.graphml`/`graph.png` 一并放入 `/app/output`。

## 配套资源（与 SKILL.md 同级）

- `scripts/kg.py` —— validate（含 quote 逐字校验）/ coverage / 归一 / 查询 / 导出（GraphML+PNG）。仅依赖 Python 标准库，PNG 可选 matplotlib。
- `schema/graph.schema.json` —— 图谱 JSON Schema。
- `templates/query_templates.json` —— 查询模板。
- `README.md` —— 使用与方法说明。

脚本定位顺序：先按 SKILL.md 所在目录相对路径 `scripts/kg.py` 查找；再试 `/skills/weekly-skill/scripts/kg.py`、`/app/submission/scripts/kg.py`；仍找不到则按内嵌 Schema 手工校验并如实记录。

## 异常与不确定性处理

| 情况 | 处置 |
|-|-|
| 材料缺失 / 路径无效 | 不猜路径；记 `status` 与 `uncertainty`，完成其余部分 |
| PDF/正文无法解析 | 用 `material.json` 与 JATS XML 兜底；仍不可读标 `failed` 并给可人工接管位置 |
| 实体同名冲突 | 不合并，写 `must_not_merge` 与依据 |
| 关系证据冲突（两篇相反结论） | 分别保留两条独立边并标来源，不合成一个结论；记 `uncertainty` |
| 查询无结果 | 如实返回空集并说明原因，不编造命中 |
| quote 校验失败 | 改回源文本逐字片段，或删除该条目；不得保留无法回源的 quote |
| 无法判断 | 明确写 `indeterminate`，不写成事实 |

## 最小调用示例（示意，非正式案例结果）

输入：某案例 `case.json` 指向 `primary-material.json` 与 `secondary-material.json`。

调用流程示意：

1. `python3 scripts/kg.py validate graph.json --sources primary-material.json secondary-material.json` → `OK: 24 nodes, 12 edges, all quotes verified`
2. `python3 scripts/kg.py coverage graph.json` → 各 source 无 `below_baseline`、无 `missing_required_node_types`
3. `python3 scripts/kg.py query graph.json neighbors n0003` → 返回邻域子图与证据
4. `python3 scripts/kg.py export graph.json --out /app/output` → 生成 `graph.graphml`、`graph.png`

示意输出（**仅为说明接口，非正式案例结果**）：

```json
{"status":"success","node_count":24,"edge_count":12,"queries":4,"artifacts":{"graphml":"graph.graphml","preview":"graph.png"}}
```

## 自查清单（硬门禁，全部通过才写 result.json）

- [ ] 读了 `case.json` 与 `task.md`，`output_contract` 字段全部落入 `result.json`。
- [ ] 每篇论文 ≥15 个实质节点、≥8 条边；六类实体（researcher/material/method/task/metric/conclusion）无静默缺失。
- [ ] 每个实质节点/边都有 `source_id` + `paragraph_id` + `quote`，且 `quote` 通过 `kg.py validate --sources` 逐字校验。
- [ ] 实体只来自原文，无常识补全；`author_voice` 区分 self/other。
- [ ] 关系类型/方向/条件与原文一致，无共现或转述冒充直接证据。
- [ ] `outperforms/supports/contradicts` 均带 `conditions`；`same_as` 有对应 `alignments.merge` 记录；`weak` 条目都在 `uncertainty` 有说明。
- [ ] 跨篇对齐有 `merge_basis`；不同对象有 `must_not_merge`；未强迫别名合并。
- [ ] 至少 5 条真实执行查询，每条填满 result_nodes/result_edges/evidence/undetermined，证据带三件套，结果 ID 真实存在。
- [ ] secondary 增量更新写入 `change_records`，primary 节点编号未变。
- [ ] 导出 GraphML + PNG 预览；`result.json` 状态诚实（含部分完成与不确定性）。
- [ ] 未报告、无法判断、源内冲突分别说明，不写成事实。
