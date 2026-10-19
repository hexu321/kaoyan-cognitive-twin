---
name: kaoyan-cognitive-twin
description: Use the user's recent-20-year kaoyan past papers as a held-out evaluation set to simulate the user's own solution process from verified Canvas knowledge, detect candidate knowledge gaps, compare AI predictions with the user's actual performance, diagnose mispredictions, and iteratively improve both the Canvas knowledge system and the AI cognitive model.
---

# Kaoyan Cognitive Twin

## Purpose

This skill builds and evaluates a **cognitive twin** of the user's exam-solving system.

The goal is not to let AI solve past papers with its unrestricted mathematical knowledge. The goal is to answer a narrower and more useful question:

> **If the AI were only allowed to know what the user's Canvas currently contains, and had to reason in the user's normal solution order, which recent real exam questions would it be able to solve, where would it become uncertain, and where would it get stuck?**

The result is used to expose candidate knowledge gaps, push only uncertain/gap questions to the user for real testing, and then learn from agreement or disagreement between the AI prediction and the user's actual performance.

## Core Model

Treat the system as four separate layers:

1. **Canvas = external knowledge brain**
   - Stores concepts, formulas, trigger conditions, decision rules, solution branches, method boundaries, Aha notes, and reusable reasoning flows.
   - "Canvas contains it" means **the knowledge system has coverage**, not automatically "the user can execute it under exam conditions."

2. **Recent 20 years of official past papers = held-out evaluation set**
   - Only these papers contribute to the formal **past-paper coverage score**.
   - Practice books, lecture examples, 880 questions, mock questions, and ordinary exercises may improve the Canvas, but must not directly increase the formal past-paper coverage score.

3. **AI = cognitive proxy / external brain simulator**
   - It must solve each test question using only the verified Canvas knowledge boundary plus the user's prescribed reasoning process.
   - It must not silently use unrestricted model knowledge when judging coverage.

4. **User = final ground truth**
   - AI predictions are hypotheses.
   - The user's actual attempt decides whether a predicted gap is real, whether the AI underestimated the user, or whether the AI overestimated operational mastery.

## Required Existing Skills

Use the existing project skills instead of rebuilding their logic:

- obsidian-markdown: resolve Obsidian files, blocks, Canvas targets, embeds, and images.
- canvas-reader: read Canvas structure and penetrate text/file nodes into real source content.
- math-problem-organizer: split/classify/normalize problem files and metadata.
- math-problem-knowledge-locator: map problem features to knowledge resources and candidate anchors.
- math-problem-knowledge-embedder: write precise problem-to-knowledge links when linking is requested.
- extract-solution-path: simulate the user's target-gap-driven reasoning order.
- canvas-mind-gap-tester: reuse the idea of Canvas-bounded simulation, but this skill adds held-out past-paper evaluation, user verification, misprediction diagnosis, versioning, and self-calibration.

When editing Obsidian content, also obey obsidian-user-editing-habits.

## Non-Negotiable Evaluation Rules

1. **No answer leakage during first-pass coverage testing.**
   - Do not read the official solution before the Canvas-bounded attempt is complete.
   - Do not use solution text, existing solved copies of the same past-paper question, or memorized answer paths as evidence of knowledge coverage.

2. **Knowledge must be traceable.**
   - Every nontrivial method choice should be attributable to a verified Canvas node/block/knowledge item.
   - "The model knows this" is not an acceptable source during coverage evaluation.

3. **Reasoning must follow the user's normal order.**
   - Use the extract-solution-path law:
     - identify the real target,
     - expose the direct target carrier,
     - push until a genuine unknown/input gap blocks progress,
     - only then solve that gap,
     - substitute back and continue.
   - Do not reverse-engineer the official solution.

4. **Stop at the first unsupported cognitive step.**
   - A gap is not merely "final answer wrong."
   - Record the first place where the current Canvas knowledge no longer justifies the next natural step.

5. **Do not equate stored knowledge with executable mastery.**
   - Distinguish:
     - concept present,
     - method present,
     - trigger/recognition present,
     - operational chain executable.

6. **Preserve first-attempt history.**
   - Never overwrite the original AI prediction or original user result after the system evolves.

## Evaluation State

For each past-paper question, the cognitive twin should eventually maintain at least:

- source year / paper / question number
- normalized topic and question type
- candidate Canvas anchors
- Canvas version / evaluation snapshot
- contamination status
- first AI prediction: covered / uncertain / blocked
- first blocked step, if any
- knowledge evidence actually used
- user verification status
- user actual outcome
- comparison class
- diagnosis
- improvement action
- current re-evaluation status

See references/state-schema.md when defining or persisting this data.

## Main Workflow

### Phase A — Build the held-out past-paper set

1. Split the selected recent-20-year papers into one-question files.
2. Preserve source identity: year, paper, question number, original source.
3. Apply the controlled tag/topic library already used in the project.
4. Keep formal coverage scoring restricted to this held-out past-paper set.

### Phase B — Classify and locate knowledge before solving

For each question:

1. Read the **question only**.
2. Extract observable structure, target, constraints, and likely topic.
3. Locate one or more candidate Canvas knowledge anchors.
4. Keep uncertainty when classification is ambiguous; do not force a single anchor prematurely.

### Phase C — Run contamination guard

Before simulation, check whether the current Canvas/knowledge sources contain:

- the exact same past-paper question,
- a near-verbatim duplicate,
- a direct solved copy,
- a node that merely memorizes this question's answer path.

If contaminated, isolate the reusable abstract knowledge from question-specific answer leakage. If this cannot be done reliably, mark the evaluation as contaminated rather than counting it as clean coverage.

### Phase D — Canvas-bounded cognitive simulation

1. Read the relevant Canvas material using canvas-reader; this verified content is the allowed knowledge boundary.
2. Simulate the user's normal reasoning using extract-solution-path.
3. At each decision point ask:
   - What is the current target?
   - What relation can directly advance it?
   - What unknown/input blocks progress?
   - What Canvas rule justifies the next move?
4. Continue only while the next move is justified by the Canvas boundary.
5. Classify the result:
   - covered: the reasoning chain can be completed from allowed knowledge.
   - uncertain: plausible route exists but classification, trigger, or composition is not reliable enough.
   - blocked: the reasoning chain stops at a specific unsupported step.

### Phase E — Generate user verification queue

Do not push every past-paper question to the user.

Prioritize:
- blocked,
- uncertain,
- questions where contamination prevents clean evaluation,
- questions where the system's confidence is structurally weak.

The user's job is to attempt these without the system pre-teaching the missing point.

### Phase F — Compare AI prediction with user reality

After the user attempts a queued question, classify the result:

| AI prediction | User result | Interpretation |
|---|---|---|
| covered | can solve | prediction correct |
| uncertain/blocked | cannot solve | real knowledge/trigger gap |
| uncertain/blocked | can solve | AI false negative; cognitive model underestimates user |
| covered | cannot solve | AI false positive; stored knowledge is not operational mastery |

Then route to the appropriate diagnosis rather than blindly adding knowledge.

### Phase G — Diagnose and improve

If uncertain/blocked → user cannot solve:
- identify whether the missing layer is concept, trigger, branch condition, method boundary, or composition rule;
- after the user has genuinely attempted the question, supplement the minimal missing Canvas layer;
- link the question to the precise new or existing knowledge anchor.

If uncertain/blocked → user can solve:
- **do not automatically add a new knowledge point**;
- diagnose whether:
  - the locator missed an existing Canvas node,
  - the Canvas wording contains the knowledge but hides the trigger condition,
  - the solver's composition rules are too rigid,
  - the AI failed to combine already-known nodes.
- improve the cognitive model or make implicit knowledge explicit.

If covered → user cannot solve:
- treat this as an operational-coverage failure;
- inspect whether Canvas contains only a formula/result but lacks:
  - recognition trigger,
  - decision condition,
  - execution sequence,
  - boundary/exception,
  - retrieval cue.
- do not claim mastery merely because the note exists.

### Phase H — Re-evaluate without erasing history

After the Canvas or cognitive model changes:

- keep the original result frozen;
- run a new current evaluation;
- distinguish:
  - **first-pass past-paper coverage**: immutable historical baseline,
  - **current past-paper coverage**: present system capability.

This lets progress be measured honestly.

## Coverage Philosophy

Formal past-paper coverage should describe the capability of the current externalized solving system against the held-out recent-20-year real exam set.

Do not inflate coverage with:
- practice-book success,
- lecture-example success,
- questions whose exact solution leaked into Canvas,
- re-runs that overwrite the original first-attempt result.

A useful long-term system should show both:
- how strong the user's system was when each question was first encountered,
- how much the system has grown after targeted repairs.

## Sub-skills

- `skill-math-past-paper-preprocessor/SKILL.md`
  - Read and execute when performing the first-stage preprocessing of mathematics past-paper PDFs and official solution PDFs into year-based, one-question-at-a-time Obsidian question files.

- `skill-circuit-past-paper-preprocessor/SKILL.md`
  - Read and execute when preprocessing FuZhou University circuit past-paper PDFs and their answer PDFs from the dedicated `真题pdf` source directory into `真题转录/<year>`; enforce one-question-at-a-time verification and annual manifests without touching existing circuit classification notes or using mathematics naming/tags.

- `skill-math-past-paper-cognitive-evaluator/SKILL.md`
  - Read and execute for the second-stage cognitive evaluation: isolate the question from its solution, retrieve and verify candidate Canvas files, pass only the selected Canvas set into the blind mind-gap simulation, freeze the baseline, then cross-check with the official solution.

## Detailed References

先读 `references/README.md` 查看参考文档分类与阅读路由；再按任务读取对应文件。

Read these when the task requires the corresponding mode:

- references/system-design.md
  - Read when designing or reviewing the overall architecture, scoring philosophy, dataset boundaries, or contamination controls.

- references/evaluation-loop.md
  - Read when actually evaluating questions, producing the verification queue, comparing AI predictions with user results, or diagnosing mispredictions.

- references/process-1-preprocessing-audit.md
  - Read when designing or reviewing the first-layer past-paper PDF preprocessing pipeline, especially source/solution pairing, held-out neutrality, year-based organization, or preprocessing gaps.

- references/state-schema.md
  - Read when creating persistent files, metadata, reports, indexes, databases, or automation state for this system.

- references/usage-modes.md
  - Read when discussing how to use the system in real paper-by-paper training, pre-paper Canvas activation, review prioritization, training benefits, tradeoffs, or progression toward cold-start exam conditions.

## Success Criterion

The system succeeds when it increasingly answers, with evidence:

> **Which real past-paper questions are already supported by my current solving system, exactly where does my reasoning system fail on the others, and when the AI prediction disagrees with me, what does that disagreement teach us about either my Canvas or the AI's model of me?**

The desired long-term outcome is not a larger note collection. It is a more accurate, test-validated, self-correcting model of the user's actual exam-solving cognition.
