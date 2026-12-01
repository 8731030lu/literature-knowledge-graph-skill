# literature-knowledge-graph — 使用与方法说明

本目录是「文献知识图谱构建」赛题的 Skill 提交物。Skill 本体为 `SKILL.md`；本文件补充版本、依赖、路径、来源、适用与限制，供人或 Agent 独立使用与复核。

## 目录结构

```
.
├── SKILL.md                       # Skill 本体（前端 YAML: name/description + 完整工作流）
├── schema/graph.schema.json       # 图谱 JSON Schema（节点/边/证据/查询）
├── scripts/kg.py                  # 校验(含逐字引文校验)/覆盖度/归一/查询/导出
├── templates/query_templates.json # 查询模板（≥3 类，含命令）
└── README.md                      # 本文件
```

## 版本与依赖

- `kg.py` 仅依赖 **Python 3 标准库**；PNG 渲染在 `matplotlib` 可用时启用，不可用时降级为 GraphML + JSON，不报错。
- 无第三方包、无联网需求、无个人文件依赖；所有路径相对 `SKILL.md` 所在目录。
- 来源：本次赛题按题面（阅读15｜文献知识图谱构建）与 Harbor Runtime contract 编写。

## 调用步骤

1. **读输入**：`/input/case.json` + `/input/task.md`，确认材料路径与 `output_contract`。
2. **建图**：按 `SKILL.md` 的「证据先行两遍法」，先逐段抽逐字证据片段，再只从片段推导实体/关系，写入 `/app/work/graph.json`。
3. **逐字引文校验（强制）**：
   ```bash
   python3 scripts/kg.py validate graph.json --sources <材料文件或目录>
   ```
   任一 quote 未逐字出现在源文本即报错，必须修正或删除该条目。
4. **覆盖度核对（强制，完整性基线）**：
   ```bash
   python3 scripts/kg.py coverage graph.json
   ```
   `below_baseline` 与 `missing_required_node_types` 必须为空。
5. **查询**（至少 3 条，每条填满 result_nodes/result_edges/evidence/undetermined）：
   ```bash
   python3 scripts/kg.py query graph.json neighbors <node_id>
   python3 scripts/kg.py query graph.json relations <type>
   python3 scripts/kg.py query graph.json evidence <node_id>
   python3 scripts/kg.py query graph.json lookup <substring>
   ```
6. **导出**：
   ```bash
   python3 scripts/kg.py export graph.json --out /app/output
   ```
7. **写结果**：`/app/output/result.json`（含 `case_id` + `output_contract` 全部字段），附 `graph.json`/`graph.graphml`/`graph.png`。

## 输入输出

- 输入：`corpus-manifest.json`、`material.json`、`primary-material.json`、`secondary-material.json`（可含 `secondary-publisher.xml`）。
- 输出：`result.json` + `graph.json` + `graph.graphml` + `graph.png`。

## 关键方法

- **证据绑定**：每个实质节点/边强制 `source_id` + `paragraph_id`（JATS 段落 ID，非 PDF 页码）+ `quote`（逐字）。
- **证据先行**：先抽逐字证据片段，再只从片段推导实体/边，杜绝常识补全与臆造。
- **逐字校验**：`kg.py validate --sources` 机械核对 quote 出现在源文本中。
- **完整性基线**：每篇 ≥10 节点、≥5 边（软目标，宁缺毋滥不虚构）；六类实体全覆盖；≥3 条查询且字段填满。
- **严谨性**：强论断（outperforms/supports/contradicts）带条件；same_as 有对齐记录；weak 进 uncertainty；查询结果 ID 真实存在。
- **证据强度**：`direct / inferred / weak`；`weak`（共现/转述）不建直接证据边。
- **实体对齐（唯一主打方向）**：`merge` 需非空 `merge_basis`，`must_not_merge` 记录不同对象/同名冲突且 `basis` 非空；归一按"等价声明→缩写展开→上下文强一致→同名不合并→同名冲突"逐级判定，不强迫合并、不同条件/样本/数值不合成一个结论。
- **增量更新**：secondary 为新论文，保留 primary 编号，新增/合并/冲突写 `change_records`。

## 限制

- 不推测正文未提供的数值；不推断图像像素、补充附件或底层实验数据。
- 不提供正式案例答案或白板；本目录不含预生成答案。
- `author_voice=other` 的转述节点不升级为本文结论。

## 失败处理与自查

- 材料缺失/无法解析：如实写 `status` 与 `uncertainty`，不猜路径、不编造。
- 校验/覆盖度失败：按 `kg.py` 输出逐条修复。
- 交付前对照 `SKILL.md` 末尾「自查清单」逐项核对。
