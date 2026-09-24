---
name: skill-math-past-paper-cognitive-evaluator
description: 对第一阶段生成的考研数学真题逐题执行“Canvas 定位筛选 → 隔离盲测 → baseline 冻结 → 全量知识缺口审计 → 自动写回与复验”的认知评测；确定性的状态、输入包、Markdown/YAML 写入和报告统一由脚本处理。
---

# 数学真题认知镜像评测

## 目标

每题只跑一条闭环：

> 程序读恢复点 → 第一脑筛 Canvas → 程序生成 Mind Tester 输入 → Luna high 盲测 → 冻结 baseline → 程序生成 Gap Auditor 输入 → Luna high 找全缺口 → 程序统一落盘/复验 → 下一题

**模型只做需要理解与判断的工作；能确定性完成的文件操作全部交给脚本。**

两个脑子的权限：

- **第一脑：Canvas Locator**
  - baseline 冻结前必须使用一个**全新独立**的 Codex 子 Agent，`fork_turns=none`、`model=gpt-6-luna`、`reasoning_effort=high`；
  - 题目来源只允许是 `extract_question_view.py` 生成的安全题面和其中列出的当前题题图；**不得读取当前题完整 Markdown、`## 解答`、`## 官方解析`、备注中的答案信息或官方路线**；
  - 候选 Canvas 的召回、实读与筛选只依据安全题面中的对象、条件、目标、结构和可见题图；
  - 子 Agent 不直接使用 DevSpace；Main Agent 只负责执行安全题面提取、Base 查询、Canvas Reader 实读并把结果回传给 Locator，不得在 baseline 冻结前读取答案区；
  - 输出真正用于本题的 `selected_canvases`。
- **第二脑：Mind Tester / Full Gap Auditor**
  - 两个阶段分别使用**全新独立**的 Codex 子 Agent，`fork_turns=none`、`model=gpt-6-luna`、`reasoning_effort=high`；
  - 子 Agent **不使用 DevSpace，不修改本地文件**；
  - Mind Tester 只看程序生成的安全题面 + 最终 selected Canvas；
  - Full Gap Auditor 仅在 baseline 冻结后再看官方路线，必须把整道题所有知识缺口找全。

---

## 执行前

遵守工作区 `AGENTS.md`。按实际任务读取：

- `E:\Flix Windows\.windsurf\skills\obsidian-markdown\SKILL.md`
- 修改 Obsidian 内容时读取 `E:\Flix Windows\.windsurf\skills\obsidian-user-editing-habits\SKILL.md`
- 读取 Canvas 时读取 `E:\Flix Windows\.windsurf\skills\canvas-reader\SKILL.md`

Python：

`C:\Users\19834\AppData\Local\Programs\Python\Python312\python.exe`

本 Skill 的脚本目录：

`E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-math-past-paper-cognitive-evaluator\scripts`

---

# 0. 先让程序判断恢复点

不要手工翻 `manifest.json` 和 `cognitive-evaluation.json` 判断做到哪里。

```bash
python evaluation_status.py "<年份目录或单题Markdown绝对路径>"
```

重点看：

- `current`
- `next_question`
- `next_action`

同一题存在 `current_evaluations` 时，恢复点和年度报告使用最新已冻结的 current evaluation；首次 baseline 保留为历史记录，不覆盖。

按 `next_action` 从未完成阶段继续；已经冻结或完成的阶段不要重跑。

常见动作：

- `locator_and_selection`
- `build_mind_test_payload`
- `freeze_baseline`
- `build_gap_audit_payload`
- `finalize_question`
- `generate_year_report`

---

# 1. 第一脑：定位并筛选 Canvas

baseline 冻结前，不读取当前题完整 Markdown。先运行安全题面程序：

```bash
python extract_question_view.py "<当前题.md>" > "<question-safe-view.json>"
```

将该 JSON 和其中已定位的当前题题图交给一个**全新 Luna high Canvas Locator**。Locator 只能根据安全题面生成检索信号；不得接触 `## 解答`、`## 官方解析` 或任何官方路线。

再取得 Base Canvas 池：

```bash
python "E:\Flix Windows\.windsurf\skills\base-content-matcher\scripts\query_base.py" ^
  --base "E:\Flix Windows\资料库\A4专题研究\B12考研数学\00_index\【考研】复习：今日复习.base" ^
  --view "普通canvas" --engine python --include-path
```

只结合安全题面的题目对象、已知条件、要求目标、显式结构和当前题题图召回候选。**不得使用官方路线、答案中的关键变形、答案特有术语或事后已知的方法名称来检索。**

Base TSV 元数据记录规则：

- Base 导出中的行序只记录为 `base_position_1based`，它只是导出位置，不是相关度排名；
- TSV 中的 `review_count` 单独记录为 `review_count`；
- 不得把行序写成 `base_rank_1based` / `relevance_rank`；
- 不得把 `review_count` 写成 `score`；只有检索引擎确实返回独立相关度分数时，才允许记录明确来源的 score。

候选必须用：

```bash
python "E:\Flix Windows\.windsurf\skills\canvas-reader\scripts\read_canvas_original_text.py" ^
  --workspace-root "E:\Flix Windows\资料库" ^
  --canvas "<候选Canvas>" --full-canvas
```

真实读取后再裁定。

判断标准只有一个：

> **题目信号 → Canvas 规则/流程 → 本题实际需要的认知动作**

成立才进入 `selected_canvases`。同章节、标题相似、背景相关但本题不用的进入 `rejected_canvases`。

Locator 在候选真实读取后完成语义筛选。第一脑结果保存为一个临时 selection JSON，至少包含：

```json
{
  "candidate_canvases": [],
  "rejected_canvases": [],
  "selected_canvases": []
}
```

检索分数只决定先读谁，不决定最终选谁。

---

# 2. 程序生成 Mind Tester 输入

不要手工拼安全题面和 Canvas 内容。

```bash
python build_agent_payload.py "<当前题.md>" ^
  --mode mind-test ^
  --selection-json "<selection.json>" ^
  --output "<mind-test-payload.json>"
```

程序自动完成：

- 从 `## 题目` 提取安全题面；
- 只从安全题面取得题图引用；
- 重新真实读取全部 selected Canvas；
- 生成不含解答、官方解析和 rejected Canvas 的干净输入包。

把生成的 payload **原样交给全新 Luna high 子 Agent**。

Mind Tester 只负责预测：

- `covered`
- `uncertain`
- `blocked`

关键非机械步骤必须能回到 selected Canvas。

若遇到第一个必要知识缺口，盲测在该处停止并记录 `first_blocked_step`；这里只停止“独立解题预测”，不是停止之后的全量缺口审计。

---

# 3. 冻结 baseline

主 Agent 把第一脑结果和 Mind Tester 输出组成 baseline record，然后调用：

```bash
python freeze_baseline.py ^
  --state "<年份目录>\cognitive-evaluation.json" ^
  --record "<baseline-record.json>"
```

首次 baseline 冻结后不覆盖。

若 baseline 冻结前 Main Agent、Locator 或其上游上下文已经接触 `## 解答` / `## 官方解析`：

- 当前记录不得宣称 clean，至少标记为 `suspected`，并保留真实污染证据；
- 已冻结记录不得删除或洗白；
- 如需得到新的干净测量，必须在**新鲜上下文**中重新开始该题：全新 Luna high Locator 只看安全题面，全新 Luna high Mind Tester 只看程序生成的安全题面 + 最终 selected Canvas；
- 新测量使用 `--current` 追加，不覆盖首次记录；完成 current Gap Audit、finalize 和验证后，才可解决对应 incident。

若明确做 current 重测：

```bash
python freeze_baseline.py --current ...
```

保留首次 baseline。

---

# 4. 程序生成 Full Gap Auditor 输入

baseline 冻结后，不要手工重新拼官方解析和 selected Canvas。

```bash
python build_agent_payload.py "<当前题.md>" ^
  --mode gap-audit ^
  --output "<gap-audit-payload.json>"
```

如果官方扫描图确实需要视觉检查，只把**当前题安全裁切图**追加进去：

```bash
--analysis-image "<当前题裁切图绝对路径>"
```

可重复使用 `--analysis-image`。

程序自动：

- 检查 baseline 已冻结；
- 从状态读取 selected Canvas；
- 重新真实读取 selected Canvas；
- 加入安全题面；
- 加入当前题文本解答与官方解析；
- 不自动把整页官方扫描图交给子 Agent。

current evaluation 使用：

```bash
--current-evaluation-id "<evaluation_id>"
```

---

# 5. Luna high Full Gap Auditor：必须找全缺口

把 gap-audit payload 原样交给另一个全新 Luna high 子 Agent。

它不是重新预测 baseline，而是沿官方路线从第一步检查到最后一步：

> 每一个关键非机械步骤，selected Canvas 是否已经提供足够的知识、触发条件、适用边界、方法选择和连接关系？

**发现第一个缺口后必须继续，直到整条官方路线检查结束。**

输出必须是纯 JSON：

```json
{
  "gap_count": 0,
  "knowledge_gaps": []
}
```

每个 gap 至少包含：

- `gap_id`
- `route_step`
- `gap_type`
- `missing_knowledge`
- `why_current_canvas_is_insufficient`
- `recommended_canvas`
- `recommended_addition`

其中 `route_step / missing_knowledge / why_current_canvas_is_insufficient / recommended_addition` 里的数学内容必须直接使用 Obsidian LaTeX 公式格式：

- 数学变量、函数、等式、不等式、导数、绝对值、指数、对数等都写成 `$...$`；
- 例如写 `$f(x)f'(x)>0$`、`$F(x)=f^2(x)$`、`$|f(1)|>|f(-1)|$`；
- 不要把 `f(x)f'(x)>0`、`F(x)=f²(x)`、`|f(1)|>|f(-1)|` 作为普通文本输出。
- `finalize_question.py` 会拒绝明显仍含裸公式的 gap JSON，避免普通文本公式进入 Obsidian。

若无法确定应该补到哪张 Canvas：

```json
"recommended_canvas": "unresolved"
```

不要猜。

即使 baseline 是 `covered`，也必须完整审计；确认无缺口时输出 `gap_count: 0`。

---

# 6. 程序统一 finalize

**不要手工找《数学2027年知识点补充》、不要手工改 YAML、不要手工插嵌入，也不要手工做 Phase 8。**

直接：

```bash
python finalize_question.py "<当前题.md>" ^
  --gap-json "<Full Gap Auditor 输出.json>"
```

程序会从题目绝对路径自动推导：

- 年份目录；
- `manifest.json`；
- `cognitive-evaluation.json`；
- `question_id`；
- 总真题根目录；
- `数学2027年知识点补充.md`。

并自动完成：

1. 把 Full Gap Auditor 的完整 `knowledge_gaps[]` 正文写入当前题自己的：
   ```md
   ## 知识缺口
   ```
   若题目已经存在 `## 知识点补充`，则复用该标题，不额外创建重复标题；
2. 总文件 `数学2027年知识点补充.md` **不保存缺口正文，也不使用 `![[...]]` 嵌入**；它是“知识缺口待处理清单”，按年份分组，每题只保留一条 Obsidian checklist 双链：
   ```md
   # 数学2027年知识点补充

   ## 2017
   - [ ] [[【数学真题】2017选择题：第2题#知识缺口]]
   - [ ] [[【数学真题】2017选择题：第3题#知识缺口]]
   - [ ] [[【数学真题】2017选择题：第4题#知识缺口]]
   ```
   规则：
   - 双链只写笔记名，不带目录，不带 `.md`；
   - 默认新条目使用 `- [ ] [[题目名#知识缺口]]`；
   - 如果题目复用的是 `## 知识点补充`，则链接对应写成 `[[题目名#知识点补充]]`；
   - 用户手动勾选为 `- [x]` 后，后续重复 finalize 必须保留已完成状态，不得重置为 `- [ ]`；
   - 已存在条目重复 finalize 时保留原有清单位置；只有首次出现的新题才追加到对应年份清单末尾；
3. 兼容旧格式：若总文件里仍存在旧的 `## <question_id>` + 缺口正文、`![[题目#知识缺口]]` 嵌入或普通裸双链，当前题再次 finalize 时自动移除旧表示，并转换成标准 checklist 双链；
4. 同步 selected Canvas 到 frontmatter `题目来源`；
5. 移除误写入的 rejected Canvas；
6. 根据 prediction 自动维护唯一预测标签：
   - `covered` → `预测熟练`
   - `uncertain` → `预测不确定`
   - `blocked` → `预测不熟练`
7. 更新状态中的 `gap_count / knowledge_gaps / gap_audit_complete / writeback_complete`；
8. 自动执行 Phase 8：
   - `## 题目 / ## 解答 / ## 官方解析` 内容不变；
   - 当前题自己的知识缺口正文数量与 Auditor 输出一致；
   - 总知识点补充文件只包含当前题对应的 checklist 双链，不重复保存正文，也不使用 `![[...]]` 嵌入；
   - selected Canvas 已写入；
   - rejected Canvas 未写入；
   - 预测标签唯一且正确；
   - baseline 仍 frozen，prediction 未被改写。
9. 全部通过后标记 `phase8_verified=true`。

若 finalize 验证失败，脚本回滚本次涉及的题目、总知识点补充文件和状态文件。

current evaluation 使用：

```bash
--current-evaluation-id "<evaluation_id>"
```

---

# 7. 下一题与年度报告

每题 finalize 后再次运行：

```bash
python evaluation_status.py "<年份目录>"
```

程序会直接给出下一题和 `next_action`，不要人工重新判断。

整年完成后：

```bash
python evaluation_status.py "<年份目录>" --report
```

自动生成/刷新：

`<年份目录>\<年份>年认知预测报告.md`

报告从状态文件直接汇总：

- covered / uncertain / blocked；
- clean / suspected / contaminated；
- selected Canvas；
- first blocked step；
- 完整 `knowledge_gaps[]`；
- 每题闭环完成状态。

---

# 成功标准

> **程序负责准备输入、状态、文件写回和验证；第一脑负责把 Canvas 找准；Mind Tester 负责判断能不能独立做出；Full Gap Auditor 负责把整道题所有知识缺口完整找全。**
