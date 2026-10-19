---
name: skill-circuit-past-paper-preprocessor
description: 按原卷题号逐题转录福州大学811考研电路历年真题 PDF 与对应解析 PDF；每题必须完成原图核验、题干、按解析路线整理的解答、Obsidian Markdown、机械校验和 manifest 断点状态，整年验收后才进入下一年。只做真题预处理，不分类、不匹配 Canvas。
argument-hint: <起始年份或按顺序给出的年份列表>
---

# 考研电路真题逐题预处理

## 目标与硬边界

将“每年真题 PDF + 同年解析 PDF”转换为按官方题号排列的独立 Obsidian 笔记，保留来源图、原题文本、按解析路线组织的解答和可恢复的逐题验收状态。

**当前题的 Markdown 写入、原图核验、结构校验、manifest 更新未全部成功，绝不处理下一题；当前年份全部验收且报告完成之前，绝不进入下一年份。**

本 Skill 只负责第一阶段预处理，不做：
- 章节/知识点分类、题型方法标签、难度或考察方向判断；
- Canvas 定位、双链到 Canvas、熟练度预测、认知模拟；
- 对现有“电路考研真题题目分类”中的笔记进行覆盖、迁移或回写；
- 根据题面语义给文件起描述性名字，或引用旧分类答案代替原始 PDF 核验。

## 执行工具硬约束：只使用 Codex 原生工具

本 Skill 设计为**在用户 Windows 本地 Codex 会话内直接执行**。

- **必须使用 Codex 自带的原生工具**完成本地目录检查、读取、写入/修改、运行 Python 脚本、打开并目视检查 PNG 图片、验证结果；以当前 Codex 会话实际可用的文件工具、补丁工具、终端工具及图片查看能力为准。
- **禁止调用 DevSpace、@DevSpace、DevSpace MCP、DevSpace shell/read/write/edit、DevSpace 子 Agent 或以 DevSpace 为中转执行任何环节**。即使 DevSpace 已连接或看起来更方便也不得使用。
- 使用 Codex 的原生终端在本机执行已有渲染脚本和校验脚本；依据 Codex 当前使用的 shell 选择正确的调用语法。不要把运行脚本解释为调用 DevSpace。
- PDF 转成 PNG 后，必须**通过 Codex 原生图片查看能力逐张目视确认当前题及其解析**；不能把 PDF 文字层、文件名、OCR、旧分类笔记或脚本输出当作已目视核验。不得声称未实际打开的图已经检查过。
- 若当前 Codex 会话不能访问 `E:\Flix Windows`、缺少原生图片查看能力或不能执行必需的本机命令，应在当前题停止并如实报告缺失能力；**不得回退到 DevSpace、跳题或伪造验证结果**。
- 工作区中的一般工具偏好不覆盖此项用户指定的 Codex-only 限制；本 Skill 的文件、目录和执行边界仍须遵守 `AGENTS.md` 的其他规定。

## 执行前必须阅读

1. `E:\Flix Windows\AGENTS.md`
2. `E:\Flix Windows\.windsurf\skills\obsidian-markdown\SKILL.md`
3. `E:\Flix Windows\.windsurf\skills\obsidian-user-editing-habits\SKILL.md`
4. **【摘要自】** `E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-math-past-paper-preprocessor\SKILL.md` 的 Step 0–4（借用渲染、逐题闭环、状态恢复、年度报告原则；**本文件的电路路径、名称、标签和电路专业核验优先，不得直接运行数学版的输出步骤**）。

使用现有渲染脚本，不创建第二套渲染器：

`E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-math-past-paper-preprocessor\scripts\render_pair_pdf_pages.py`

验证程序位于本 Skill：

`E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-circuit-past-paper-preprocessor\scripts\validate_transcription.py`

**注意**：原始 PDF 始终只读。既有分类资料可用于了解目录历史，但不得用作逐题转录的权威证据。

## 固定目录（不得改写到数学库）

源 PDF 目录（只读）：

`E:\Flix Windows\资料库\A4专题研究\考研电路：结构\27年资料\电路考研真题\真题pdf`

转录输出目录：

`E:\Flix Windows\资料库\A4专题研究\考研电路：结构\27年资料\电路考研真题\真题转录`

每年一个子目录，布局为：

~~~text
真题转录/
  2007/
    【电路真题】2007第1题.md
    【电路真题】2007第2题.md
    assets/
      Prob_2007_Page_1.png
      Sol_2007_Page_1.png
    manifest.json
    处理报告.md                   # 仅整年完成后生成
    .work/pages/render_manifest.json  # 渲染临时页目录，可在完全验收后清理
  2008/
    ...
~~~

- **不**把源 PDF 复制到数学版 `PDF资料`，也不移动/改名/修改源 PDF。
- **不**在 `真题转录` 下按电路章节、题型或解法创建分类目录。
- 原有 `电路考研真题题目分类` 及其中的草稿、assets、分类文件全部保持不动。

## 输入、年份选择与顺序

对每一年 `YYYY`，源 PDF **精确匹配**：
- `真题pdf\YYYY年真题.pdf`
- `真题pdf\YYYY年解析.pdf`

目前目录有 2007–2025 年的成对 PDF。名称含“待定年份”的 PDF 不满足年份与解析配对，**不自动进入本流程**。

输入至少须明确一个年份或一个有序年份列表。处理规则：

1. 只给一个年份：只处理这一年，不自动跨年。
2. 给出 `<年份1> → <年份2> → ...`：按**用户明确给出的顺序**逐年推进，不自动重排、不插入年份。
3. 明确要求“从 YYYY 开始按年份连续处理”：才按源目录中有完整真题/解析配对的年份顺序向后推进。
4. 每次运行先核对每个年份的两份 PDF 路径和身份；任一缺失、同年混配、重复冲突或顺序不明，则在该年份开始前停止并报告。
5. 每年开始前检查当年 `manifest.json`：`complete` 且复验通过才可视为已完成；`in_progress/blocked` 必须从首个未验证题恢复，不得跳年。

**准备动作允许渲染整份 PDF 的全部页；但不得先批量读完全卷、批量列出题干/解析或先生成多题草稿。**

## Step 0：初始化该年的 PDF 与状态

1. **核实输入**：找到指定 `YYYY年真题.pdf`、`YYYY年解析.pdf`，确认同一年；记录两份文件 SHA-256、页数。源文件的名称、SHA-256、页数写入当年 `manifest.json`。已有 manifest 的源哈希如与当前 PDF 不一致，停止，不静默重建已有已验证题。
2. **恢复优先**：已存在 manifest 时先检查字段与已验证文件的状态；只从第一道未验证题继续，不重复覆盖 `verified` 文件。前题标记为 `verified` 但文件缺失或不合格时，视为恢复冲突并停止修复，不得跳过。
3. **全页渲染（仅准备）**：调用借用的渲染脚本，输出至 `真题转录\YYYY\.work\pages`，其中 `render_manifest.json` 是渲染索引，**不是**年度状态 `manifest.json`。已有有效页图且来源哈希未变化时优先复用，不重复渲染。
4. **实际视觉核验**：以渲染 PNG 原生图片为唯一最终核对依据；通过 **Codex 原生图片查看工具**直接打开当前题涉及的真题页图和解析页图并逐项目视检查。文字层可辅助定位，OCR 不得充当题干或解析的最终依据。
5. **初始化 manifest**：若不存在，在该年目录新建 `manifest.json`，`status: in_progress`，`last_completed_question: 0`，`questions: []`，并保留来源字段。不得因为渲染全部页就把题目状态记为完成。

渲染命令（在 **Codex 自带终端工具**中使用本机 Python 解释器；以下为 Git Bash 调用形式，若 Codex 当前 shell 为 PowerShell 7，则在命令前加调用运算符 `&`）：

~~~bash
"C:\Users\19834\AppData\Local\Programs\Python\Python312\python.exe" "E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-math-past-paper-preprocessor\scripts\render_pair_pdf_pages.py" --problem-pdf "<真题pdf目录>\YYYY年真题.pdf" --solution-pdf "<真题pdf目录>\YYYY年解析.pdf" --out "<真题转录目录>\YYYY\.work\pages"
~~~

推荐结构（`manifest.json`）的必需字段：

- `year`（整数）、`problem_pdf`、`solution_pdf`（源绝对路径）；
- `source_sha256`（对象：`problem`、`solution` 各对应 64 位 SHA-256）；
- `problem_page_count`、`solution_page_count`（正整数）；
- `status`：`pending / in_progress / blocked / complete`；
- `last_completed_question`：从第 1 题开始连续成功验证的最后题号；
- `official_question_count`：核验整卷末尾时填写，未知时留空/不设；
- `questions`（数组）：每题包含 `question_number`、`question_type`（**原卷栏目字面题型**，若无栏目则记 `未标明`）、`problem_pages`、`solution_pages`、`question_file`、`status`、`notes`，成功时记录 `verified_at`；
- 题目状态：`verified / ambiguous / official_solution_missing`。失败时年度 `status: blocked` 并写明该题问题。

以上每题状态必须在**本题写入并通过核验后立刻更新**，而不是整年后批量补写。文件写入失败不得提前将题目设为 verified。

## Step 1：当前题 Qn 的唯一合法闭环

严格遵循：

**确认原卷题号及起止边界 → 目视完整题干及电路图 → 只定位本题解析 → 判断可靠配对 → 组织解答 → 复制本题页图 → 写本题 MD → 重新读取并核对 → 运行机械校验 → 更新 manifest → 才允许 Q(n+1)**

### 1.1 确认题号与边界

- 原题页中确认**官方题号**、原卷栏目/分值（有则记录）、起始页、结束页、跨页及所有小问。
- 电路年份试卷不强制套用数学版的“选择/填空/解答”三类。保留原卷题型文字；若原卷无题型栏目，`question_type: 未标明`，不据知识内容猜测。
- 同一题号下的（1）（2）等小问始终属于**一个 Markdown**，包括共享电路图、不同开关状态、分时刻/分工况求解。
- 官方题号出现重复、重置或无法判定时，停止并报告，不自行重编号或覆盖现有文件。

### 1.2 转写当前题原文与电路图

只读取该题真题 PDF 对应页，记录完整原始题干、所有变量/参数/单位、公式、选项（有则保留）、小问和附带说明。

电路图保留原页高清 PNG 嵌入作为**必需证据**，文字描述不得代替或伪造图。特别逐项目视核对：

- 独立电压源/电流源极性与箭头；受控源形状、方向、控制量及下标；
- 电阻、电容、电感、耦合系数/同名端、接地与各节点/支路连接关系；
- 电流、电压参考方向与符号，开关位置、切换时刻、初始条件；
- 相量点号、有效值与峰值、频率/角频率、相序、波形与坐标单位；
- 多子图的图号和题干对图的对应关系。

若某个模糊符号或节点无法从原图可靠辨认，必须标记 `ambiguous` 并停止本年，不得“合理猜测”补齐电路。

### 1.3 只查当前题的对应解析

官方题号优先，其次栏目+题号，再用题干参数、所求量、图形、结论交叉校验；只有在没有缺题/插题且题量吻合时才能使用位置顺序作辅助证据。

- 不得简单假设真题第 N 页对应解析第 N 页；跨页解析读到该题明确结束，遇下一题解析起点即停止。
- 如无对应解析、解析内容混题不可可靠拆分、受控源方向不符或答案明显不对应，当前题写为 `official_solution_missing` 或 `ambiguous`，将年度标为 `blocked`，不得跳题。
- 原卷是题干权威来源，解析 PDF 是解题路线权威来源；两者相互矛盾时只记录证据并阻断，不能擅自更改源题。

### 1.4 以解析为路线生成标准解答

- 保留解析原方法、先后顺序和结论；可补充必要的 KCL/KVL、参考方向、复数运算、单位、初值、功率符号及中间化简，不得用 AI 更喜欢的解法替换它。
- 若解析明确给出多个方法，分别列出；若只有一个方法，不硬加“方法二”。
- 出现数值与符号矛盾时，必须复算并在 `## 备注` 仅注明“原解析与复核结果不一致”的具体资料冲突，不私自改写成另一套答案继续验收；无法判明时阻断。
- 数学公式用单美元 `$...$`，步骤以逻辑连续的有序列表组织，公式尽量同行；保留工程单位与参考方向结果的物理含义。
- 只整理题目与解析，不制作题型知识点总结、学习建议或方法触发卡。

### 1.5 当前题页图与 Markdown 落盘

只复制当前题实际使用的渲染页图到 `真题转录\YYYY\assets`：

- 真题页：`Prob_YYYY_Page_P.png`
- 解析页：`Sol_YYYY_Page_P.png`

同一源页可被不同题目共享；已存在同名页图时核对内容相同后复用，内容不同则停止，绝不覆盖。

文件名**固定机械生成**：

`【电路真题】YYYY第N题.md`

例如 `【电路真题】2007第1题.md`。**不能**把知识点、方法、难度、题目简述写进文件名。

### 1.6 当前题必须验证后再推进

写入后**重新读取**该题 Markdown，并核对：官方题号与文件名、两个且仅两个 tags、原图引用确实存在、原题全部小问和各图标注无误、解析路线完整、官方解析图页序正确、题目来源 PDF 页码正确、备注没有学习分类，以及不存在提前跳过的题目。

再执行本 Skill 的只读机械校验：

~~~bash
"C:\Users\19834\AppData\Local\Programs\Python\Python312\python.exe" "E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-circuit-past-paper-preprocessor\scripts\validate_transcription.py" --year YYYY --question N
~~~

**脚本只能验证机械结构、来源引用、文件是否存在和 SHA-256；脚本通过不等于视觉/公式语义正确。** 必须先由模型对当前题做原图逐项核验，再以脚本通过作为写入 `verified` 的第二道门。

成功后：立即更新本题 `status: verified`、`verified_at`、页码信息、`last_completed_question`，保留前题记录且不可覆盖其他题目。更新后的 manifest 再次读取确认为一致，才能开始下一题。

失败后：保留已写资料供恢复，记录当前题及原因，`status: blocked`，禁止继续后续题和年份。

## Step 2：统一 Obsidian Markdown 骨架

以下 `YYYY/N/P` 用该题实际年份、题号和**真实 PDF 页码**替换；PDF 内部页码一律以第一页为第 1 页。

~~~markdown
---
题目类型: 电路
mistake_type::
tags:
  - YYYY真题
  - 电路
难度:
考察方向:
题目来源:
  - "[[A4专题研究/考研电路：结构/27年资料/电路考研真题/真题pdf/YYYY年真题.pdf#page=P|YYYY年真题.pdf，第P页]]"
  - "[[A4专题研究/考研电路：结构/27年资料/电路考研真题/真题pdf/YYYY年解析.pdf#page=P|YYYY年解析.pdf，第P页]]"
解题时间:
stata_count:
err_count:
review_count:
last_review:
next_review:
date_creation: YYYY-MM-DD
---

## 题目

![[assets/Prob_YYYY_Page_P.png]]

### 题干

- [根据原卷逐字逐公式转写；小问和条件不可遗漏，原图依旧保留]

## 解答

### 解题过程

1. [按本题官方解析的第一步，必要时补充推导]
2. [后续步骤，保留方向、量纲、符号、计算]
3. [直到完整结论]
- [最终结果，注明必要的参考方向和单位]

## 官方解析

![[assets/Sol_YYYY_Page_P.png]]

## 备注

- 真题 PDF 第 P 页；解析 PDF 第 P 页。
- [仅记录跨页、来源、配对与模糊/冲突等资料层信息]
~~~

固定属性说明：

- `题目类型: 电路`，兼容已有电路题库；
- **tags 恰好两个**：`YYYY真题` 和 `电路`（两者均为身份标签，不是考点/题型分类）；禁止附加 `普通题`、`计算`、`难度4` 等标签；
- `mistake_type::`、难度、考察方向、解题时间和全部统计/复习属性均留空，不从旧题库继承历史数据；
- `date_creation` 记录实际创建日期；
- `题目来源` 链到本库实际 `真题pdf` 中的源文件及准确页码（跨页时每个用到的 PDF 页码都分别列出）；
- `## 题目` 下先嵌入全部必要真题页图，再写完整 `### 题干`；`## 官方解析` 下只放对应解析页原图（多页按页码顺序）；
- `## 备注` 不写学习建议、关联专题、Canvas 或题型方法标签。

## Step 3：断点恢复 / 顺序锁

每次重启，先检查本年 `manifest.json`、源 PDF 哈希、前面所有 `verified` 文件和 assets 是否仍然成立。第一道未 `verified` 的题即恢复位置。

- `verified` 文件缺失或有机械/目视不一致：停止，不能据旧状态跳过去；
- 当前题 `ambiguous` 或 `official_solution_missing`：保持本年 `blocked`，只能处理这一题的歧义，不能继续下一题；
- 已生成 MD 但尚未 `verified`：重新做**该题完整核验**后才允许标记，不能认为文件存在就是完成；
- 当前年 `complete` 但验收清单/报告缺失：不能跨年，先修复当前年验收；
- 任何年份的中断或失败不得改变用户指定的年份顺序。

## Step 4：整年验收及报告

只有当前年份**最后一道官方题**已经核验并更新为 `verified`，才能：

1. 目视确认从第 1 题到最后一题**官方题号完整连续**、没有漏题/重题，确定 `official_question_count`；
2. 运行全年度结构校验（`--check-year`）；确认每题 MD、assets、PDF 来源、源 SHA、manifest 条目和连续编号一致；
3. 生成 `真题转录\YYYY\处理报告.md`，至少包含年份、两册 PDF 与页数、题目总数和实际原卷栏目类型/题量、每题页码配对、全部 MD 的状态、异常、assets 完整性、源哈希不变性及是否存在漏题；
4. 把 manifest 年度 `status` 置为 `complete`，再次运行 `--check-year --require-complete` 并确认通过；
5. 只有至此才允许开始指定顺序中的下一年份。

~~~bash
"C:\Users\19834\AppData\Local\Programs\Python\Python312\python.exe" "E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-circuit-past-paper-preprocessor\scripts\validate_transcription.py" --year YYYY --check-year
~~~

**验证通过的范围要如实报告**：机器校验是必要条件，原卷与解析的语义、图形正确性仍须逐题目视确认。不能仅凭页图成功生成、旧分类文件存在或 manifest 写出就声称整年完成。

## 一行调用示例

~~~text
请严格执行下面的 Skill（执行前先阅读原文）：
E:\Flix Windows\.windsurf\skills\kaoyan-cognitive-twin\skill-circuit-past-paper-preprocessor\SKILL.md

输入：
- 年份顺序：2007 → 2008 → 2009
- 必须完全使用 Codex 自带的原生文件读写、终端、图片查看等工具；禁止调用 DevSpace 或相关 MCP，也禁止借 DevSpace 作为中转。
- 每年严格按原卷题号逐题处理，当前题原图与官方解析目视核对、Markdown 写入、机器校验和 manifest 更新成功后，才能进入下一题。
- 当前年份全部题目验收且处理报告完成后才能进入下一年份；中断后按 manifest 断点恢复。
- 仅输出到电路真题的“真题转录”目录；不得修改数学题库、原 PDF 或现有电路分类资料。
~~~

**成功标准：真题 PDF 与解析 PDF 的逐题原图核对、Markdown、来源、解答、机器校验和本题 manifest 状态形成可审计闭环；整年无缺题、无漏图、无未解决异常。**
