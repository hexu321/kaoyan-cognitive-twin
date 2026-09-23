# State Schema — 持久化数据建议

本文件只定义“应保存什么”。具体使用 Markdown、YAML、Base、JSON、SQLite 或其他结构，后续实现阶段再根据 Obsidian 与自动化需求选择。

## 1. Question Identity

每一道正式真题必须有稳定身份：

- question_id
- year
- paper
- question_number
- subject
- question_type
- source_file
- problem_file

不要只用文件名作为唯一身份，避免以后改名导致历史断裂。

## 2. Classification Snapshot

第一次分类结果保存：

- topic_labels
- structural_features
- candidate_canvases
- candidate_anchors
- classification_confidence

后续分类器升级可以重新计算，但不能擦除第一次结果。

## 3. Contamination Record

至少保存：

- contamination_status
  - clean
  - suspected
  - contaminated
- contamination_reason
- excluded_sources
- clean_evaluation_possible

## 4. Evaluation Record

每次 AI 模拟生成独立记录：

- evaluation_id
- question_id
- evaluation_type
  - baseline
  - current
- timestamp
- canvas_snapshot
- solver_version
- locator_version
- prediction
  - covered
  - uncertain
  - blocked
- confidence
- used_knowledge
- reasoning_path_summary
- first_blocked_step
- missing_rule_candidate
- notes

## 5. User Verification Record

用户真实作答后保存：

- user_attempt_id
- question_id
- timestamp
- attempt_without_help
- user_result
  - solved
  - partially_solved
  - blocked
- user_reported_block
- actual_method
- time_used（可选）
- notes

用户实际结果是认知模型校准的最终 Ground Truth。

## 6. Comparison Class

把 AI 与用户进行对比：

- TP
  - AI covered，用户 solved

- TG
  - AI uncertain / blocked，用户 blocked
  - True Gap

- FN
  - AI uncertain / blocked，用户 solved
  - False Negative

- FP
  - AI covered，用户 blocked
  - False Positive

对于 partially_solved 可以单独保留，不要强行二值化。

## 7. Diagnosis Taxonomy

建议诊断类型：

### Knowledge-side

- concept_gap
- trigger_gap
- decision_gap
- procedure_gap
- boundary_gap
- composition_gap
- retrieval_gap

### AI-model-side

- locator_failure
- classification_failure
- implicit_knowledge_not_recognized
- composition_failure
- solver_rigidity
- confidence_calibration_failure
- contamination_error

一个误判可有多个原因，但应区分主因与次因。

## 8. Improvement Record

每次迭代记录：

- improvement_id
- question_id
- diagnosis
- target
  - canvas
  - locator
  - solver
  - classification
  - scoring
  - contamination_guard
- change_summary
- changed_files
- new_knowledge_links
- requires_retest

## 9. Coverage Metrics

至少保留：

### Baseline Past-Paper Coverage

只看 clean baseline 真题。

特点：
- 首次冻结；
- 不因后续学习回写；
- 用于描述第一次遇到各题时的真实系统能力。

### Current Past-Paper Coverage

使用最新 Canvas / solver / locator 重新评估。

特点：
- 可随学习变化；
- 描述当前能力。

### Calibration Metrics

以后可以统计：

- AI covered 的命中率；
- blocked / uncertain 的真实缺口率；
- False Negative 比例；
- False Positive 比例；
- 不同知识章节的误判类型分布。

这些数据的目的不是做花哨仪表盘，而是判断：

> AI 对用户的认知模型是否真的越来越准确。

## 10. 版本原则

只要会改变评测结果的核心组件，都建议有版本标识：

- Canvas snapshot / knowledge version
- locator version
- solver version
- scoring version
- contamination guard version

这样未来看到某次误判时，才知道“当时系统是什么样”。

## 11. 写回题目文件时的边界

后续真正实现时，不建议一开始把所有状态都塞进 2700+ 个历史题目 Markdown。

优先考虑：
- 独立索引 / 状态库；
- 只把稳定且对学习有直接价值的关系写回题目；
- 例如：
  - 真题身份；
  - 精确知识双链；
  - 当前验证状态；
  - 用户确认后的关键缺口。

避免为了自动化把题目文件变成难以阅读的机器日志。
