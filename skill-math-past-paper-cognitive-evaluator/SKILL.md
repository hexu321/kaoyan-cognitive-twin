---
name: skill-math-past-paper-cognitive-evaluator
description: 对第一阶段生成的考研数学真题逐题执行“题面隔离 → Canvas 候选检索与适用性筛选 → 仅基于精确筛选 Canvas 的认知模拟 → 冻结 baseline → 官方解析交叉验证”，并写回最终 Canvas 归属与预测状态。用于 kaoyan-cognitive-twin 第二阶段；不得在 baseline 冻结前读取题目解答或官方解析。
---

# 数学真题认知镜像评测

## 目标

本 Skill 是 `kaoyan-cognitive-twin` 的第二阶段。

它不是普通解题器，也不是单纯的 Canvas 搜索器，而是两个相互隔离的“脑子”组成的逐题评测流程：

1. **第一脑：Canvas Locator**
   - 用当前题的完整安全题面寻找候选 Canvas；
   - 候选按匹配度排序；
   - 必须逐个真实读取候选 Canvas；
   - 再判断候选是否真的能服务于当前题；
   - 最终只输出精确的 `selected_canvases`。

2. **第二脑：Mind Tester**
   - 只接收当前安全题面和第一脑最终筛选出的 `selected_canvases`；
   - 以这些 Canvas 的真实内容作为用户知识边界；
   - 在看不到解答的情况下模拟用户解题；
   - 得出 `covered / uncertain / blocked`；
   - 冻结 baseline 后，才允许打开官方解析做交叉验证。

核心原则：

> **候选 Canvas 的检索排名只决定“先检查谁”，不能决定“最终使用谁”。**

> **第二脑绝不能看到第一脑淘汰掉的 Canvas，更不能看到官方解析后再倒推“用户应该会”。**

---

## 执行前

遵守工作区 `AGENTS.md`，并完整读取：

- `E:\Flix Windows\.windsurf\skills\obsidian-markdown\SKILL.md`
- `E:\Flix Windows\.windsurf\skills\obsidian-user-editing-habits\SKILL.md`
- 涉及 Canvas 时读取 `E:\Flix Windows\.windsurf\skills\canvas-reader\SKILL.md`

本 Skill 已融合以下现有流程的关键机制，但执行时**不要整段调用原 Skill**：

- `math-canvas-knowledge-indexer`
  - Base 收敛；
  - Canvas 候选排序；
  - 候选必须真实穿透读取后再裁定。
- `canvas-mind-gap-tester`
  - Canvas = 用户当前知识边界；
  - 仅在 Canvas 知识边界内模拟；
  - 第一个非平凡知识缺口立即停止；
  - baseline 冻结后再与官方解析交叉验证。

---

# 输入

输入一个第一阶段已完成的年份目录，例如：

`E:\Flix Windows\资料库\A4专题研究\B12考研数学题目\2027年真题\年份题目\2024`

该目录应包含：

- 第一阶段生成的单题 Markdown；
- `manifest.json`；
- `assets\`。

第二阶段状态文件固定为：

`<年份目录>\cognitive-evaluation.json`

按第一阶段 manifest 的官方题号顺序逐题处理。

---

# 强制闭环

> **当前题的 Canvas 筛选、blind simulation、baseline 冻结、解析交叉验证、写回与验证全部完成后，才能进入下一题。**

禁止：

- 先扫完整张卷再批量匹配 Canvas；
- 先把所有题的候选 Canvas 全找出来；
- 一次把候选 Canvas 全喂给第二脑；
- baseline 未冻结就读取 `## 解答` 或 `## 官方解析`；
- 当前题失败后跳到下一题。

---

# Phase 0：生成安全题面

对当前题只调用：

`scripts/extract_question_view.py`

示例：

```bash
"C:\Users\19834\AppData\Local\Programs\Python\Python312\python.exe" "E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-math-past-paper-cognitive-evaluator\scripts\extract_question_view.py" "<当前题.md>"
```

程序只允许输出：

- 当前 Markdown 文件名 / 标题；
- `## 题目` 的完整内容；
- `### 题干`；
- 选择项 / 小问；
- 题目区图片嵌入列表。

程序不得输出：

- `## 解答`
- `## 官方解析`
- `## 备注`

如果安全视图包含 `![[...]]` 题图，必须按照 `obsidian-markdown` 的图片定位规则使用 `locate_obsidian_image.py` 精确定位，并用 DevSpace 实际读取图片。不得只根据图片文件名猜内容。

**第一脑和第二脑都只能接收这个安全题面，不得直接读取完整题目 Markdown。**

---

# Phase 1：第一脑 —— Canvas 候选检索

## 1.1 检索输入必须使用完整题面

Canvas 搜索不能只输入 AI 预判的单个“知识点名称”。

必须把以下信息联合成一个检索 dossier：

- 当前题文件标题，例如 `【数学真题】2024选择题：第1题`；
- `## 题目` 全文；
- `### 题干` 全文；
- 选择项 / 全部小问；
- 题图实际视觉信息；
- 题目中的公式、数学对象、目标、约束与结构信号。

AI 可以从 dossier 中抽取内部搜索词，但不得把一个早期知识点猜测当成 Ground Truth。

## 1.2 从 Base 获取 Canvas 池

使用现有确定性程序：

```bash
"C:\Users\19834\AppData\Local\Programs\Python\Python312\python.exe" -X utf8 "E:\Flix Windows\.windsurf\skills\base-content-matcher\scripts\query_base.py" --base "E:\Flix Windows\资料库\A4专题研究\B12考研数学\00_index\【考研】复习：今日复习.base" --view "普通canvas" --engine python --include-path
```

从 Base 返回的 Canvas 池中，结合当前完整题面进行语义匹配并形成候选排序。

候选排序可以使用：

- 题面对象匹配；
- 目标匹配；
- 结构特征匹配；
- 公式/表达式匹配；
- Canvas 名称语义；
- Base 中已有属性。

输出内部候选列表：

`candidate_canvases[]`

每项至少包含：

- Canvas 路径；
- 检索分数 / 排序；
- 命中的题面信号；
- 为什么值得进一步读取。

**检索分数只用于决定读取顺序。高分不等于最终选中。**

---

# Phase 2：第一脑 —— 候选 Canvas 适用性筛选

## 2.1 逐个真实读取候选

对候选 Canvas 按排序逐个执行：

```bash
"C:\Users\19834\AppData\Local\Programs\Python\Python312\python.exe" "E:\Flix Windows\.windsurf\skills\canvas-reader\scripts\read_canvas_original_text.py" --canvas "<候选Canvas绝对路径>" --workspace-root "E:\Flix Windows\资料库"
```

必须以脚本真实提取的 Canvas 节点、引用原文和图片内容作为判断依据。

严禁：

- 只看 Canvas 文件名；
- 只看 Base 中的标题；
- 因为候选得分最高就直接接受；
- 凭模型记忆猜 Canvas 内容。

## 2.2 对每个候选做“能否实际服务本题”的裁定

读取完候选后，必须回答：

1. 当前题面到底触发了 Canvas 中哪条规则 / 判断 / 流程？
2. 该 Canvas 能为当前题提供哪一个实际认知动作？
3. 这个动作是主流程、辅助规则，还是仅仅主题相似？
4. 如果拿掉该 Canvas，本题的认知路径是否少了一个真实需要的步骤？

只有能回答出具体“题面信号 → Canvas 内容 → 本题实际动作”的候选才能进入 `selected_canvases`。

仅主题相似、名称相似、同章节但本题用不到的 Canvas 必须进入 `rejected_canvases`。

每个淘汰项必须保留简短原因，例如：

- 名称相似但 Canvas 实际讲另一分支；
- Canvas 内容属于同章节但当前题没有对应触发；
- 内容与本题重复但不是解题所需；
- 候选只提供背景概念，当前认知路径不需要调用。

## 2.3 不足时继续扩展候选

如果当前已读候选没有形成可信的 `selected_canvases`，或者明显缺少当前题某个结构分支：

- 回到完整安全题面；
- 更换 / 降维检索词；
- 扩大候选范围；
- 再逐个读取与筛选。

不得为了凑 Canvas 而接受弱相关候选。

第一脑最终输出：

- `selected_canvases[]`
- `rejected_canvases[]`
- 每个 selected Canvas 的使用理由；
- 可选角色：
  - `primary`：决定主路线；
  - `supporting`：提供局部规则 / 判断 / 操作。

---

# Phase 3：污染检查

在把 selected Canvas 交给第二脑前检查：

- Canvas 是否直接收录当前真题原题；
- 是否包含当前真题的完整官方解答；
- 是否存在高度特制、只能靠记住该题才能得到的答案路径。

状态：

- `clean`
- `suspected`
- `contaminated`

若 contaminated：

- 仍可继续做当前版本模拟和记录；
- 但 `clean_baseline_possible=false`；
- 不得把“记住当前真题答案”计入干净 baseline 覆盖率。

污染判断不改变第一脑的适用性筛选：一个 Canvas 可以“适用但污染”。

---

# Phase 4：第二脑 —— Canvas 边界内盲测

## 4.1 第二脑允许看到的输入

第二脑只允许接收：

1. Phase 0 的安全题面；
2. 第一脑最终 `selected_canvases` 的路径；
3. 通过 `read_canvas_original_text.py` 再次真实读取出的 selected Canvas 内容。

第二脑**不得接收**：

- `rejected_canvases`；
- 第一脑曾经看过但淘汰的 Canvas 内容；
- `## 解答`；
- `## 官方解析`；
- 官方答案；
- 旧题库中当前真题的历史解答。

## 4.2 用户知识边界

把 selected Canvas 的真实提取内容合并为：

`user_knowledge_boundary`

非平凡的数学决策必须能够回溯到该边界。

允许 AI 执行已经被 Canvas 正确触发后的普通代数、算术和机械计算；但如果下一步需要新的：

- 定理；
- 结构识别；
- 触发规则；
- 选型判断；
- 方法切换；
- 边界条件；
- 跨知识连接；

而 selected Canvas 没有提供，则不得依靠模型自身知识补过去。

## 4.3 模拟原则

模拟时始终按真实做题顺序推进：

> 当前目标 → 当前题面触发 → 调用 Canvas 规则 → 得到下一步 → 再判断下一动作。

每个关键非平凡步骤都必须能回答：

> **“为什么此刻会想到这一步？”**

并能指出来自哪一个 selected Canvas 的哪类内容。

禁止事后根据答案逆向拼路线。

## 4.4 三种预测

### covered

只有当：

- 题面能够触发正确知识；
- 关键方法选择有 Canvas 支撑；
- 必要步骤能连续推进；
- 多 Canvas 需要组合时，组合过程也可以自然发生；
- 剩余仅是机械执行；

才可判定 `covered`。

### uncertain

典型情况：

- selected Canvas 的知识基本存在，但题面触发写得不够明确；
- 两条路线都可能，无法确认用户会自然选择哪条；
- 多 Canvas 都正确，但它们之间的组合依赖较多 AI 自由推理；
- 某一步不是明确缺失，却无法确认属于用户真实已有的可执行知识。

### blocked

一旦出现第一个必须使用、但 selected Canvas 中不存在的非平凡规则或连接，立即停止。

必须记录：

- 当前正在求什么；
- 已经推进到哪里；
- 首次卡点；
- 缺少的规则 / 触发 / 连接；
- 为什么现有 selected Canvas 无法合法继续。

禁止在 blocked 后继续硬解。

---

# Phase 5：冻结 baseline

blind simulation 结束后，先生成当前题的 baseline record。

至少包含：

- `question_id`
- `question_file`
- `candidate_canvases`
- `rejected_canvases`
- `selected_canvases`
- `contamination_status`
- `clean_baseline_possible`
- `prediction`: `covered / uncertain / blocked`
- `confidence`
- `reasoning_path_summary`
- `first_blocked_step`
- `missing_rule_candidate`

使用：

`scripts/freeze_baseline.py`

把记录写入 `cognitive-evaluation.json`。

只有脚本成功写入：

`baseline_frozen: true`

后，才允许进入下一阶段。

baseline 一经冻结不得被官方解析结果覆盖或改写。后续重测必须新增 current evaluation，而不是修改首次 baseline。

---

# Phase 6：冻结后才开放官方解析

只有当前题 baseline 已冻结，才允许调用：

`scripts/extract_solution_view.py`

示例：

```bash
"C:\Users\19834\AppData\Local\Programs\Python\Python312\python.exe" "E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-math-past-paper-cognitive-evaluator\scripts\extract_solution_view.py" "<当前题.md>" --state "<年份目录>\cognitive-evaluation.json" --question-id "<question_id>"
```

该程序必须检查对应题：

`baseline_frozen == true`

否则拒绝输出任何解答内容。

开放后读取：

- `## 解答`
- `## 官方解析`
- 官方解析中的图片嵌入。

若包含解析图片，按 Obsidian 图片规则定位并实际视觉读取。

---

# Phase 7：官方解析交叉验证

这一阶段借用 Canvas Mind Gap Tester 的“标准解析交叉比对”思想，但只做验证，不重新生成 baseline。

逐步检查：

- blind simulation 的路线与官方路线是否都合法；
- 官方解析中的关键非平凡步骤是否存在于 selected Canvas；
- blocked 的首次卡点是否确实是知识边界缺口；
- uncertain 是触发不明确、组合不稳定，还是第一脑漏选 Canvas；
- covered 是否存在 AI 偷用了 Canvas 外知识的情况。

交叉验证可以新增：

- `verification_notes`
- `official_route_key_steps`
- `gap_type_candidate`
- `locator_recheck_needed`

**不得改变已经冻结的 baseline prediction。**

如果交叉验证发现第一脑漏掉了真正需要的 Canvas：

- 记录为 locator / selection 问题；
- 不回头篡改首次 baseline；
- 后续以新的 current evaluation 重测。

---

# Phase 8：写回当前题

## 8.1 Canvas 归属

沿用现有数学题库习惯，把**最终 selected Canvas** 的普通 Obsidian 双链追加到 frontmatter 的 `题目来源`。

例如：

```yaml
题目来源:
  - "[[2024年数学真题.pdf#page=1|...]]"
  - "[[2024年数学真题解析.pdf#page=2|...]]"
  - "[[【考研数学】联系：一元积分计算：换元法.canvas]]"
```

只写 `selected_canvases`。

不得写入：

- rejected Canvas；
- 仅仅搜索到但没用上的 Canvas；
- 候选排名列表。

不得重复已有同一 Canvas 链接。

## 8.2 预测标签

保留第一阶段已有：

- `<年份>真题`
- `选择 / 填空 / 解答`

并新增且只新增一个预测标签：

- `预测熟练` ← covered
- `预测不确定` ← uncertain
- `预测不熟练` ← blocked

同一题不得同时存在两个预测标签。重测 current 时不要静默覆盖 baseline 状态文件；题目文件中的预测标签可以表示当前最新预测。

污染状态不写进 tags，保存在 `cognitive-evaluation.json`。

## 8.3 题目正文保持干净

不要把以下机器记录塞进题目正文：

- candidate scores；
- rejected Canvas；
- reasoning trace；
- first blocked step；
- contamination record；
- cross-verification log。

这些只保存在年度状态与报告。

---

# Phase 9：当前题验证

写回后立即重新读取当前题并检查：

- `题目来源` 只新增最终 selected Canvas；
- 没有误写 rejected Canvas；
- tags 保留年份 + 题型，并且只有一个预测状态；
- `## 题目 / ## 解答 / ## 官方解析` 内容未被第二阶段改写；
- `cognitive-evaluation.json` 中 baseline 已冻结；
- baseline 记录与题目文件 Canvas / 预测状态一致；
- 官方解析交叉验证没有覆盖 baseline。

全部通过后，才进入下一官方题号。

---

# 年度完成输出

整张卷全部完成后生成：

`<年份>年认知预测报告.md`

后台报告至少包括：

- 题目总数；
- covered / uncertain / blocked 数量；
- clean / suspected / contaminated 数量；
- 每题 selected Canvas；
- 每题 rejected Canvas 摘要；
- 每题首次卡点；
- 多 Canvas 组合风险；
- 需要 locator 重查的题；
- clean baseline 覆盖统计。

这份报告属于系统后台，不等于卷前直接向用户展示的 Canvas 行动清单。卷前激活清单由后续使用流程根据该报告再生成。

---

# 成功标准

第二阶段成功不是“给每题找到几个看起来相关的 Canvas”，而是：

> **先把候选找全，再逐个真实读取并筛掉伪相关 Canvas；然后让另一个认知模拟脑只拿最终筛选结果，在完全看不到答案的情况下判断用户现有知识系统能否自然解出当前题。**
