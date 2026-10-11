# V2 执行契约

> 本文件是 `skill-math-past-paper-cognitive-evaluator` 的强制细节契约。主 `SKILL.md` 负责状态机；这里负责 Agent 输出、provenance、污染与写回细节。

## 1. 原生子 Agent 契约

所有认知 Agent 只能是：

- model: `gpt-6-luna`
- reasoning effort: `high`
- `native_subagent=true`
- `devspace_agent=false`

禁止用 DevSpace Agent、Main Agent 自答、自动模型路由或其他模型替代。

运行元数据必须保存成 JSON，并至少包含：

```json
{
  "role": "mind_tester",
  "agent_id": "<真实原生子 Agent ID>",
  "model": "gpt-6-luna",
  "reasoning_effort": "high",
  "native_subagent": true,
  "devspace_agent": false,
  "input_sha256": "<实际输入文件 SHA-256>",
  "output_sha256": "<该 Agent 实际输出 JSON 的 SHA-256>",
  "answer_exposure_before_freeze": false
}
```

Locator 额外必须包含：

```json
{
  "role": "canvas_locator",
  "agent_id": "<L1>",
  "turn_a_agent_id": "<L1>",
  "turn_b_agent_id": "<L1>",
  "input_sha256": "<safe-view.json SHA-256>",
  "turn_a_output_sha256": "<retrieval-signals.json SHA-256>",
  "turn_b_input_sha256": "<locator-turn-b-payload.json SHA-256>",
  "turn_b_output_sha256": "<selection.json SHA-256>"
}
```

Turn A 与 Turn B ID 不一致，或任一输入/输出哈希与实际文件不一致时，程序拒绝保存 selection。Mind Tester 与 Full Gap Auditor 同样必须让 metadata 的 output SHA-256 与实际输出 JSON 完全一致。

## 2. Locator Turn A：retrieval-signals.json

只看安全题面，输出纯 JSON：

```json
{
  "query": "保留本题原始数学意图的核心查询",
  "expands": [
    "高价值数学语义扩展1",
    "高价值数学语义扩展2"
  ],
  "structure_focus": [
    "需要重点辨认的题型结构或触发条件"
  ]
}
```

约束：

- `query` 必须非空；
- `expands` 必须 2～6 个，不能重复；
- 只能来自安全题面；
- 禁止使用答案特有术语、官方路线或事后方法名。

用：

```bash
python validate_agent_output.py --kind retrieval-signals --input "<retrieval-signals.json>"
```

验证。

## 3. Locator Turn B：selection.json

Main Agent 不直接调用 ranker。必须先运行：

```bash
python run_canvas_retrieval.py "<当前题.md>" ^
  --retrieval-signals "<retrieval-signals.json>" ^
  --output "<rank-result.json>"
```

该脚本固定使用 `python_canvas_base_adapter_v1`，把 `【考研】复习：今日复习.base` 的规则确定性应用到 Canvas JSON（包括 `metadata.frontmatter`），并通过共用的 `math-canvas-knowledge-indexer/scripts/rank_canvas_candidates.py --min-canvas-colons 2` 在检索阶段排除文件名不足两个中文全角冒号 `：` 的 Canvas。然后再通过 `build_locator_payload.py` 真实读取候选并生成唯一的 `locator-turn-b-payload.json`，把这个 payload 原样 continue 给同一个 Locator。

输出：

```json
{
  "candidate_canvases": [
    {"path": "E:\\...\\a.canvas"}
  ],
  "rejected_canvases": [
    {"path": "E:\\...\\b.canvas"}
  ],
  "selected_canvases": [
    {"path": "E:\\...\\a.canvas"}
  ]
}
```

硬规则：

- selected 与 rejected 不得重叠；
- selected + rejected 必须完整覆盖 candidate；
- 非 candidate 不得进入 selected/rejected；
- candidate / selected / rejected 中所有 Canvas 文件名必须至少包含两个 `：`；保存 checkpoint、写回和 Phase 8 必须拒绝或清理违规链接，同时保留非 Canvas 来源；
- 排名只决定先读谁，不能替代 Locator 的最终语义裁定。

验证：

```bash
python validate_agent_output.py --kind selection ^
  --input "<selection.json>" ^
  --retrieval-signals "<retrieval-signals.json>"
```

## 4. Mind Tester 输出

Mind Tester 只能看 `mind-test-payload.json`。

输出纯 JSON：

```json
{
  "prediction": "covered",
  "confidence": "high",
  "reasoning_path_summary": "简短描述独立解题链",
  "critical_steps": [
    {
      "step": "关键非机械步骤",
      "coverage": "explicit",
      "supporting_canvas": "E:\\...\\a.canvas",
      "supporting_evidence": "selected Canvas 中能够支撑这一步的具体规则/流程"
    }
  ],
  "first_blocked_step": null,
  "missing_rule_candidate": null
}
```

`coverage` 只允许：

- `explicit`：Canvas 直接提供；
- `derivable`：Canvas 已提供足够规则，可直接组合推出；
- `missing`：Canvas 缺少完成这一步所需知识。

证据规则：

- `explicit/derivable` 必须给出 selected Canvas 的精确 path 和具体 evidence；
- `missing` 出现时 prediction 必须为 `blocked`；
- `covered` 不允许任何 `missing`；
- `uncertain` 不允许伪装成“已经发现必要知识缺口”；真正缺口应判 `blocked`；
- `confidence` 只允许 `low/medium/high`，只作辅助记录，不参与状态转移，也不能覆盖证据规则；
- `high`：prediction 在当前 Canvas 证据下稳定，关键步骤证据链清晰；
- `medium`：prediction 基本稳定，但存在不改变结论的解释歧义；
- `low`：处于 covered / uncertain / blocked 的边界附近，仍必须严格服从 coverage 证据规则。

验证：

```bash
python validate_agent_output.py --kind mind-test ^
  --input "<mind-test-output.json>" ^
  --selection "<selection.json>"
```

## 5. Full Gap Auditor 输出

输出纯 JSON：

```json
{
  "gap_count": 1,
  "knowledge_gaps": [
    {
      "gap_id": "2017-Q2-G1",
      "route_step": "...",
      "gap_type": "...",
      "missing_knowledge": "...",
      "why_current_canvas_is_insufficient": "...",
      "recommended_canvas": "unresolved",
      "recommended_addition": "..."
    }
  ]
}
```

每个 gap 七个字段都必须存在；`gap_id` 不得重复；数学表达式按主 Skill 的 Obsidian LaTeX 规则书写。

验证：

```bash
python validate_agent_output.py --kind gap-audit --input "<gap-output.json>"
```

## 6. Provenance 与 contamination

`run_canvas_retrieval.py`、`save_selection.py` 与 `freeze_baseline_from_outputs.py` 自动记录：

- safe-view 文件与 SHA-256；
- retrieval signals 文件与 SHA-256；
- Canvas Base adapter id；
- Base 文件路径与 SHA-256；
- Base view；
- Base match count；
- rank-result 文件与 SHA-256；
- ranker SHA-256；
- base matcher SHA-256；
- selection 文件与 SHA-256；
- Locator Agent ID / model / effort；
- Locator 是否同一 Agent 完成两轮；
- Mind Tester payload/output SHA-256；
- Mind Tester Agent ID / model / effort。

只有同时满足以下条件才允许程序判为 `clean`：

1. Locator 元数据通过原生 Luna High 校验；
2. Locator Turn A/B 是同一个 agent_id；
3. Locator 明确 `answer_exposure_before_freeze=false`；
4. Mind Tester 元数据通过原生 Luna High 校验；
5. Mind Tester `input_sha256` 与实际 payload 完全一致；
6. Mind Tester 明确 `answer_exposure_before_freeze=false`；
7. 未提供污染证据。

若已知发生污染，创建：

```json
{
  "severity": "suspected",
  "evidence": [
    "具体污染事实"
  ]
}
```

并通过 `--contamination-evidence` 交给冻结脚本。程序自动创建 `process_incidents`。

不得由 Main Agent 手工把 suspected/contaminated 改成 clean。

## 7. Incident 生命周期

自动污染 incident：

- `status=stopped_process_issue`
- `resolution_condition=clean_current_finalize`

`evaluation_status.py` 遇到 unresolved incident 时，`next_action=stop_process_issue`，即使整年题目都已经完成，也不得绕过去生成年度报告。

污染 incident 的唯一自动解决路径：

1. 新建 clean current evaluation；
2. current baseline 冻结为 clean；
3. Full Gap Audit 完成；
4. finalize 成功；
5. Phase 8 验证成功。

`finalize_question.py` 在这五项同时成立后自动写入 `resolved_at` 和 `resolved_by_evaluation_id`。

其他 process issue 使用：

```bash
python process_incident.py "<题目.md>" create ...
python process_incident.py "<题目.md>" resolve ...
```

## 8. Writeback / Phase 8

`finalize_question.py` 是唯一正常写回入口。

它必须保证：

- `## 题目 / ## 解答 / ## 官方解析` 内容哈希不变；
- 当前题只保留一个 `## 知识缺口` 或复用已有 `## 知识点补充`；
- gap 数量与 Auditor JSON 一致；
- 总 `数学2027年知识点补充.md` 只保存 checklist 双链，不重复保存正文；
- 已手动勾选的 `- [x]` 状态保留；
- selected Canvas 写入 frontmatter `题目来源`；
- rejected Canvas 不得留在 `题目来源`；
- prediction 标签唯一；
- baseline 仍 frozen，prediction 不被 finalize 改写；
- 成功后 `writeback_complete=true`、`phase8_verified=true`；
- 任一验证失败时回滚题目文件、总知识点补充文件与状态文件。

V2 正常流程 finalize 必须同时提供：

```bash
python finalize_question.py "<当前题.md>" ^
  --gap-json "<gap-output.json>" ^
  --gap-payload "<gap-audit-payload.json>" ^
  --auditor-meta "<full-gap-auditor-meta.json>" ^
  [--current-evaluation-id "<id>"]
```

这样程序才能把 Full Gap Auditor 的真实输入哈希、Agent ID、模型与 effort 一起写入 provenance。
