# Reference Index — kaoyan-cognitive-twin

本目录只保存 `kaoyan-cognitive-twin` 的长期参考设计。按职责分为四类，避免把系统原理、执行流程、使用方式和状态结构混在一起。

## 1. 系统架构与原则

### `system-design.md`
负责回答：

- 这套认知镜像系统为什么存在；
- Canvas、真题、AI、用户分别扮演什么角色；
- held-out 真题测试集的边界；
- 知识覆盖、触发覆盖、操作覆盖等层次；
- contamination / baseline / current coverage 等系统级原则；
- AI 与用户双向成长的总体设计。

当讨论“系统整体怎么设计、为什么这样设计、哪些原则不能破坏”时，优先读取本文件。

---

## 2. 评测与处理流程

### `evaluation-loop.md`
负责回答：

- 单道题怎么进入系统；
- AI 如何在 Canvas 边界内模拟用户解题；
- covered / uncertain / blocked 如何判断；
- 用户验证后如何形成 TP / TG / FN / FP；
- 如何诊断知识缺口与 AI 误判；
- 如何在保留 baseline 的前提下重新评测。

这是**单题认知评测主流程**。

### `process-1-preprocessing-audit.md`
负责回答：

- 真题 PDF + 官方解析 PDF 的第一层预处理应该做什么；
- 哪些现有 Skill 可以部分复用；
- 哪些现有流程会提前泄露知识信息，不能直接使用；
- held-out 真题预处理目前缺少哪些工程合同；
- 为什么需要中性命名、稳定 question_id、年度 manifest、整卷验收和断点恢复。

这是**流程 1：真题资料预处理**的工程审计与设计依据。

以后新增流程 2、流程 3 等工程文档时，也归入这一类。

---

## 3. 实际使用与训练方式

### `usage-modes.md`
负责回答：

- 这套系统实际怎么用于“一张一张做真题卷”；
- AI 模拟结果如何转化为卷前行动；
- 如何生成打乱后的 Canvas 激活清单；
- 为什么不暴露“题目 → Canvas”映射；
- 卷前激活、整卷训练、卷后校准怎么衔接；
- Canvas 属性如何参与复习优先级；
- 如何逐步从辅助训练过渡到冷启动整卷。

当讨论“这套系统对用户到底怎么用、有什么训练价值和副作用”时，读取本文件。

---

## 4. 状态、数据与持久化

### `state-schema.md`
负责回答：

- 每道真题需要保存哪些稳定身份；
- classification / contamination / evaluation / verification 等记录怎么组织；
- baseline 与 current 状态如何并存；
- TP / TG / FN / FP 如何持久化；
- Canvas / locator / solver / scoring 等版本如何记录；
- 后续数据库、JSON、索引或报告应该保存什么字段。

当要真正落地 manifest、状态文件、索引、数据库或自动化时，读取本文件。

---

## 阅读路由

- 讨论**系统为什么这样设计** → `system-design.md`
- 讨论**单题怎么评测** → `evaluation-loop.md`
- 讨论**真题 PDF 怎么进入系统** → `process-1-preprocessing-audit.md`
- 讨论**你实际怎么使用这套系统训练** → `usage-modes.md`
- 讨论**数据怎么保存、怎么版本化** → `state-schema.md`

## 后续文件归类约定

以后新增参考文件时，先判断它主要回答的是哪类问题：

1. **架构原则**：为什么、边界、总体模型；
2. **处理流程**：某一阶段具体怎么执行；
3. **使用方式**：用户实际怎么训练、怎么操作；
4. **状态数据**：结果如何持久化、版本化、统计。

如果一个新文件同时跨多类，优先按“它最终指导什么动作”归类，不重复复制同一内容。
