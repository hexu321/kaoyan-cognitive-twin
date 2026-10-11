---
name: skill-math-past-paper-cognitive-evaluator
description: 对考研数学真题执行严格状态机式认知评测：安全题面 → 同一 Luna High Locator 两轮筛 Canvas → 证据约束盲测 → 自动冻结 baseline → 冻结后全量缺口审计 → 程序写回与复验。
---

# 数学真题认知镜像评测 V2

## 核心原则

每题只允许一条闭环：

> 安全题面 → Locator Turn A → 精确 Base 候选召回 → 同一 Locator Turn B → selection checkpoint → Mind Tester 盲测 → 程序冻结 baseline → 解锁官方路线 → Full Gap Auditor → finalize + Phase 8 → status

**AI 只负责数学理解与判断；状态、输入包、哈希、污染判定、Markdown/YAML 写入和验证全部交给程序。**

详细 JSON schema、provenance、incident 与 writeback 契约必须同时遵守：

`E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-math-past-paper-cognitive-evaluator\references\v2-contracts.md`

---

# 1. 子 Agent 硬约束

执行本 Skill 的主模型必须使用**自身提供的原生子 Agent 能力**。

所有认知 Agent 只允许：

- model：`gpt-6-luna`
- reasoning effort：`high`

禁止：

- DevSpace `agents run`；
- DevSpace subagent Skill；
- DevSpace CLI Agent；
- Main Agent 自己替代答题；
- Sol / Pro / 其他 Luna effort；
- 自动模型路由或任何替代模型。

DevSpace 只允许 Main Agent 用于：

- 本地文件和状态读取；
- Python 脚本执行；
- Base / Canvas / Markdown 的确定性实读；
- 程序化写回与验证。

子 Agent 本身：

- 不使用 DevSpace；
- 不自行打开本地文件；
- 不修改本地文件；
- 只接收 Main Agent 明确提供的输入包。

当前宿主若没有可用的**原生 Luna High 子 Agent**，必须停在对应认知阶段；不得降级。

三个独立角色：

1. **Canvas Locator**：一个全新 Luna High；Turn A 与 Turn B 必须 continue **同一 agent_id**。
2. **Mind Tester**：另一个全新 Luna High。
3. **Full Gap Auditor**：baseline 冻结后再创建的第三个全新 Luna High。

---

# 2. 状态机：先看 next_action，只做允许动作

每次开始、恢复、单题完成后都先运行：

```bash
python evaluation_status.py "<年份目录或单题Markdown绝对路径>"
```

严格按 `next_action`：

| next_action | 唯一允许的主流程动作 |
|---|---|
| `locator_and_selection` | 安全题面 → Locator Turn A → Python Canvas Base adapter 确定性召回 → 同一 Locator Turn B → `save_selection.py` |
| `build_mind_test_payload` | `build_agent_payload.py --mode mind-test` → 全新 Mind Tester → `freeze_baseline_from_outputs.py` |
| `freeze_baseline` | 仅兼容旧状态；正常 V2 不手工进入此动作 |
| `build_gap_audit_payload` | `build_agent_payload.py --mode gap-audit` → 全新 Full Gap Auditor → `finalize_question.py` |
| `finalize_question` | 仅兼容已保存 Gap 状态；正常 V2 的 Gap Auditor 输出后立即 finalize |
| `next_question` | 再跑 status，进入下一题 |
| `generate_year_report` | 运行 `evaluation_status.py "<年份目录>" --report` |
| `stop_process_issue` | 禁止正常向后推进；先按 incident 契约处理 |

不要手工翻 `manifest.json` / `cognitive-evaluation.json` 猜恢复点。

存在 `pending_evaluation` 时，status 优先把它作为当前执行状态；年度报告仍只使用已冻结 evaluation。

---

# 3. 执行前必须读取的规则

遵守工作区 `AGENTS.md`。

按实际操作读取：

- `E:\Flix Windows\.windsurf\skills\obsidian-markdown\SKILL.md`
- 修改 Obsidian 内容时：
  `E:\Flix Windows\.windsurf\skills\obsidian-user-editing-habits\SKILL.md`
- 读取 Canvas 时：
  `E:\Flix Windows\.windsurf\skills\canvas-reader\SKILL.md`
- Canvas 候选检索：
  `E:\Flix Windows\.windsurf\skills\math-canvas-knowledge-indexer\SKILL.md`

固定 Python：

`C:\Users\19834\AppData\Local\Programs\Python\Python312\python.exe`

本 Skill scripts：

`E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-math-past-paper-cognitive-evaluator\scripts`

---

# 4. Step 1：生成安全题面

baseline 冻结前，Main Agent 不读取当前题完整 Markdown。

只运行：

```bash
python extract_question_view.py "<当前题.md>" > "<safe-view.json>"
```

安全题面只允许：

- `## 题目`；
- 当前题题面中的图片引用；
- 题目对象、条件、目标、显式结构。

禁止：

- `## 解答`；
- `## 官方解析`；
- 答案备注；
- 官方路线；
- 事后已知的方法名称。

---

# 5. Step 2：Locator Turn A

创建全新原生 **Luna High Canvas Locator L1**。

只把 `safe-view.json` 与其中当前题题图交给 L1。

L1 输出纯 JSON：

- `query`
- `expands[]`：2～6 个
- `structure_focus[]`

先验证：

```bash
python validate_agent_output.py ^
  --kind retrieval-signals ^
  --input "<retrieval-signals.json>"
```

检索信号只能来自安全题面。

---

# 6. Step 3：确定性 Canvas 召回

认知评测不得由 Main Agent 手工调用 ranker，也不得自行选择 Base / view / engine。

统一运行本 Skill 自己的固定入口：

```bash
python run_canvas_retrieval.py "<当前题.md>" ^
  --retrieval-signals "<retrieval-signals.json>" ^
  --output "<rank-result.json>"
```

该 wrapper 内部固定复用用户现有程序：

`E:\Flix Windows\.windsurf\skills\math-canvas-knowledge-indexer\scripts\rank_canvas_candidates.py`

并固定：

- Base：`【考研】复习：今日复习.base`
- view：`普通canvas`
- membership adapter：`python_canvas_base_adapter_v1`
- ranker 参数：`--base-engine python`
- 默认 `--top 5 --verify-final 3`；题目关联专用过滤固定 `--min-canvas-colons 2`，仅允许文件名至少包含两个中文全角冒号 `：` 的 Canvas 进入排序与选择；其他流程复用同一个 ranker，不另建检索器。

这里的 Python **不是 Obsidian native 失败后的 fallback**，而是当前 Canvas 知识池的正式 Base 适配层：它确定性读取 `.base` 的 filters，并把这些规则应用到 `.canvas` JSON，包括 `metadata.frontmatter` 中的 `next_review / tags / review_count` 等属性。

这是当前知识池的必要语义，因为实测 Obsidian 原生 `base:query` 对该 Canvas 视图返回 0 条，即使移除 `next_review` 条件也仍为 0；而 Python Canvas adapter 能按同一 Base 规则稳定解析实际 Canvas 集。

硬规则：

- 不允许 Main Agent 改用其他 Base、view 或成员资格算法；
- 不允许把 Python adapter 描述成“临时 fallback”；
- `run_canvas_retrieval.py` 必须在 rank result 中写入 Base 文件 SHA-256、Base view、adapter id、ranker SHA-256、base matcher SHA-256 和 retrieval-signals SHA-256；
- Python Canvas adapter 返回 0 个成员时，本题停止，不得自动扩大到全库搜索；
- 排名只决定先读谁，不决定最终 selected Canvas。
- selection 校验和 finalize 写回均必须重复检查 Canvas 文件名的双冒号约束；只清理 `题目来源` 中不合规的 Canvas 引用，不删除讲义、PDF 等非 Canvas 来源。历史状态中若 selected Canvas 不满足规则，必须停止写回并重新选择，不得悄悄改写证据。

---

# 7. Step 4：程序构造 Turn B 输入 + continue 同一 Locator

不要由 Main Agent 手工拼候选证据包。

先把检索程序 JSON 保存为 `rank-result.json`，然后运行：

```bash
python build_locator_payload.py "<当前题.md>" ^
  --safe-view "<safe-view.json>" ^
  --retrieval-signals "<retrieval-signals.json>" ^
  --rank-result "<rank-result.json>" ^
  --output "<locator-turn-b-payload.json>"
```

程序会：

- 拒绝不是 `run_canvas_retrieval.py` 生成、或 adapter id / Base hash / view / retrieval-signals hash 不匹配的 rank result；
- 拒绝 Python Canvas Base adapter 0 候选；
- 对每个最终候选真实调用 Canvas Reader；
- 把安全题面、检索信号、候选元数据和真实 Canvas 内容封成唯一 Turn B 输入包。

判断标准只有：

> 题目信号 → Canvas 已有规则/流程 → 本题实际需要的认知动作

然后把 `locator-turn-b-payload.json` **原样 continue 给同一个 Locator L1**。

禁止：

- 创建第二个 Locator 代替 Turn B；
- Main Agent 自己做最终 selection；
- Main Agent 手工删改 Turn B payload。

L1 输出：

- `candidate_canvases`
- `selected_canvases`
- `rejected_canvases`

selected + rejected 必须完整覆盖 candidates。

---

# 8. Step 5：验证并保存 selection checkpoint

先验证 selection：

```bash
python validate_agent_output.py ^
  --kind selection ^
  --input "<selection.json>" ^
  --retrieval-signals "<retrieval-signals.json>"
```

Locator 运行元数据必须来自实际原生子 Agent 调用结果，并记录：

- agent_id；
- Turn A agent_id；
- Turn B agent_id；
- model；
- effort；
- Turn A 的 safe-view 输入 SHA-256；
- Turn A 输出 `retrieval-signals.json` SHA-256；
- Turn B 的 `locator-turn-b-payload.json` 输入 SHA-256；
- Turn B 输出 `selection.json` SHA-256；
- native_subagent=true；
- devspace_agent=false；
- answer_exposure_before_freeze=false。

首次 baseline：

```bash
python save_selection.py "<当前题.md>" ^
  --safe-view "<safe-view.json>" ^
  --retrieval-signals "<retrieval-signals.json>" ^
  --selection-json "<selection.json>" ^
  --locator-turn-b-payload "<locator-turn-b-payload.json>" ^
  --locator-meta "<locator-meta.json>"
```

已有 baseline 的重新测量：

```bash
python save_selection.py "<当前题.md>" ^
  --safe-view "<safe-view.json>" ^
  --retrieval-signals "<retrieval-signals.json>" ^
  --selection-json "<selection.json>" ^
  --locator-turn-b-payload "<locator-turn-b-payload.json>" ^
  --locator-meta "<locator-meta.json>" ^
  --current
```

程序验证 Turn A / Turn B 是同一 agent_id 后，写入 `pending_evaluation`。

---

# 9. Step 6：程序生成 Mind Tester 输入

```bash
python build_agent_payload.py "<当前题.md>" ^
  --mode mind-test ^
  --selection-json "<selection.json>" ^
  --output "<mind-test-payload.json>"
```

程序自动：

- 重新提取安全题面；
- 重新真实读取 selected Canvas；
- 不加入 rejected Canvas；
- 不加入解答和官方解析；
- 写入安全视图 provenance。

---

# 10. Step 7～8：全新 Mind Tester → 程序自动冻结 baseline

创建另一个**全新原生 Luna High Mind Tester**。

只把 `mind-test-payload.json` 原样交给它。

Mind Tester 必须输出：

- `prediction`：covered / uncertain / blocked；
- `confidence`：low / medium / high，仅辅助记录；具体语义见 `references/v2-contracts.md`，不得参与状态转移；
- `reasoning_path_summary`；
- `critical_steps[]`；
- `first_blocked_step`；
- `missing_rule_candidate`。

每个关键非机械步骤必须有 Canvas 证据：

- `explicit`
- `derivable`
- `missing`

**只有 selected Canvas 中存在可审计证据，才能判 explicit / derivable。**

`missing` 出现时不能判 covered。

验证：

```bash
python validate_agent_output.py ^
  --kind mind-test ^
  --input "<mind-test-output.json>" ^
  --selection "<selection.json>"
```

然后禁止 Main Agent 手工拼 baseline，直接：

```bash
python freeze_baseline_from_outputs.py "<当前题.md>" ^
  --selection-json "<selection.json>" ^
  --mind-test-output "<mind-test-output.json>" ^
  --mind-test-payload "<mind-test-payload.json>" ^
  --mind-tester-meta "<mind-tester-meta.json>"
```

如果已知 baseline 冻结前发生污染，额外：

```bash
--contamination-evidence "<contamination-evidence.json>"
```

程序自动：

- 校验 selection checkpoint；
- 校验 Mind Tester schema；
- 校验原生 Luna High 元数据；
- 校验 payload SHA-256；
- 组装 baseline record；
- 写 provenance；
- 决定 `clean / suspected / contaminated`；
- 非 clean 时自动创建 process incident；
- 原子冻结首次 baseline 或 current evaluation；
- 清除对应 `pending_evaluation`。

正常 V2 **不要使用 `freeze_baseline.py` 手工 record 接口**；它只保留历史兼容。

---

# 11. Step 9：baseline 后解锁官方路线

只有 baseline 已冻结，才运行：

```bash
python build_agent_payload.py "<当前题.md>" ^
  --mode gap-audit ^
  --output "<gap-audit-payload.json>"
```

current evaluation：

```bash
--current-evaluation-id "<evaluation_id>"
```

需要官方扫描图视觉检查时，只追加当前题安全裁切：

```bash
--analysis-image "<当前题裁切图绝对路径>"
```

答案内容唯一门禁是：

`extract_solution_view.py`

`build_agent_payload.py` 不允许绕过它直接读取答案区。

---

# 12. Step 10：全新 Full Gap Auditor

创建第三个**全新原生 Luna High Full Gap Auditor**。

只把 `gap-audit-payload.json` 原样交给它。

它不重新预测 baseline，而是沿官方路线从第一步审计到最后一步：

> 每一个关键非机械步骤，selected Canvas 是否已经提供足够的知识、触发条件、边界、方法选择和连接关系？

发现第一个缺口后必须继续，直到整条路线结束。

输出：

```json
{
  "gap_count": 0,
  "knowledge_gaps": []
}
```

每个 gap 必须包含：

- `gap_id`
- `route_step`
- `gap_type`
- `missing_knowledge`
- `why_current_canvas_is_insufficient`
- `recommended_canvas`
- `recommended_addition`

无法确定补哪张 Canvas：

```json
"recommended_canvas": "unresolved"
```

数学变量、函数、等式、不等式、导数、绝对值、指数、对数等全部使用 Obsidian LaTeX：

- 正确：`$f(x)f'(x)>0$`
- 正确：`$F(x)=f^2(x)$`
- 正确：`$|f(1)|>|f(-1)|$`

验证：

```bash
python validate_agent_output.py ^
  --kind gap-audit ^
  --input "<gap-output.json>"
```

即使 baseline 是 covered，也必须完整审计。

---

# 13. Step 11：唯一 finalize 写回

正常 V2 必须提供 Auditor 的真实 payload 和元数据：

```bash
python finalize_question.py "<当前题.md>" ^
  --gap-json "<gap-output.json>" ^
  --gap-payload "<gap-audit-payload.json>" ^
  --auditor-meta "<full-gap-auditor-meta.json>"
```

current evaluation：

```bash
--current-evaluation-id "<evaluation_id>"
```

程序统一完成：

- 当前题知识缺口正文；
- 总 `数学2027年知识点补充.md` checklist 双链；
- selected Canvas → frontmatter `题目来源`；
- rejected Canvas 移除；
- 若 selected 与 rejected 中存在同名 Canvas，frontmatter 使用相对 Vault 根目录的路径双链，避免 basename 碰撞造成错验或错误链接；
- 唯一 prediction 标签；
- gap/state 更新；
- provenance 更新；
- Phase 8；
- 失败回滚。

如果这是一个 clean current evaluation，并且存在要求 `clean_current_finalize` 的污染 incident，只有在 Gap Audit + finalize + Phase 8 全通过后程序才自动解决 incident。

---

# 14. Step 12：重新 status

```bash
python evaluation_status.py "<年份目录或当前题.md>"
```

不要人工决定下一题。

整年真正完成且没有 unresolved incident 后：

```bash
python evaluation_status.py "<年份目录>" --report
```

---

# 15. stop_process_issue

当 `next_action=stop_process_issue`：

1. 查看 status 返回的 `unresolved_process_incidents`；
2. 不得正常跳到下一题或生成年度报告；
3. 普通流程问题用 `process_incident.py` 处理；
4. contamination incident 若 `resolution_condition=clean_current_finalize`，必须重新进行一次全新的 clean current evaluation；
5. 不得直接编辑状态文件把 incident 标成 resolved。

---

# 16. 成功标准

一次有效评测必须同时满足：

- 固定的 Python Canvas Base adapter 按 `.base` 规则决定候选成员资格，并记录 Base / adapter / ranker provenance；
- Locator 两轮是同一个 Luna High agent_id；
- Mind Tester 是独立的新 Luna High；
- 每个关键步骤都有 selected Canvas 证据或明确 missing；
- baseline 由程序从真实输出自动组装；
- provenance 能回溯安全题面、selection、payload、Agent ID、model、effort 和 SHA-256；
- contamination 由程序判定，不能手工洗白；
- Full Gap Auditor 是 baseline 后的新 Luna High；
- finalize 验证题面/解答/官方解析未被改写；
- unresolved incident 会真正阻塞流程。

> **AI 只判断；程序决定什么输入有效、什么状态可进入下一步。**

---

## 暂不升级

`references/future-upgrades.md` 中的：

- `necessary_gaps`
- `optional_enrichment`

继续保持 future upgrade。

在真实批量数据证明 Gap Auditor 存在系统性过度扩展之前，不把这两类引入主流程。
