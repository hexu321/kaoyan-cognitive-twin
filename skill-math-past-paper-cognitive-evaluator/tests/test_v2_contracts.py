from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import _workflow_common as common  # noqa: E402
import build_locator_payload  # noqa: E402
import evaluation_status  # noqa: E402
import process_incident  # noqa: E402


def canvas(path: str) -> dict[str, str]:
    return {"path": path}


class V2ContractTest(unittest.TestCase):
    def test_selection_must_partition_all_candidates(self) -> None:
        payload = {
            "candidate_canvases": [canvas("A.canvas"), canvas("B.canvas")],
            "selected_canvases": [canvas("A.canvas")],
            "rejected_canvases": [],
        }
        with self.assertRaisesRegex(ValueError, "完整覆盖|二分裁定"):
            common.validate_selection_payload(payload)

    def test_selection_rejects_canvas_with_only_one_fullwidth_colon(self) -> None:
        valid = canvas("【数学】联系：极限：单调有界.canvas")
        invalid = canvas("【数学】联系：极限.canvas")
        payload = {
            "candidate_canvases": [valid, invalid],
            "selected_canvases": [valid, invalid],
            "rejected_canvases": [],
        }
        with self.assertRaisesRegex(ValueError, "至少包含两个中文全角冒号"):
            common.validate_selection_payload(payload)

    def test_source_writeback_preserves_noncanvas_links_and_removes_invalid(self) -> None:
        valid = canvas("C:/vault/【考研数学】联系：函数极限：单调有界.canvas")
        old = (
            '题目来源:\n'
            '  - "[[讲义资源.md]]"\n'
            '  - "[[【考研数学】联系：函数极限.canvas]]"\n'
            '  - "[[课程.pdf#page=2|课程，第二页]]"\n'
            '  - "[[原有：方法：归纳.canvas]]"\n'
            'tags:\n  - 错题'
        )
        result = common.sync_frontmatter(old, [valid], [], "covered", Path("C:/vault"))
        self.assertNotIn("[[【考研数学】联系：函数极限.canvas]]", result)
        self.assertIn('  - "[[讲义资源.md]]"', result)
        self.assertIn('  - "[[课程.pdf#page=2|课程，第二页]]"', result)
        self.assertIn('  - "[[原有：方法：归纳.canvas]]"', result)
        self.assertIn('  - "[[【考研数学】联系：函数极限：单调有界.canvas]]"', result)
        self.assertEqual(result.count("预测熟练"), 1)

    def test_writeback_never_adds_invalid_selected_canvas(self) -> None:
        with self.assertRaisesRegex(ValueError, "至少包含两个中文全角冒号"):
            common.sync_frontmatter(
                '题目来源:\n  - "[[讲义资源.md]]"',
                [canvas("【数学】联系：极限.canvas")], [], "covered", Path("."),
            )

    def test_writeback_refuses_unsafe_mixed_source_line(self) -> None:
        with self.assertRaisesRegex(ValueError, "混合链接"):
            common.sync_frontmatter(
                '题目来源:\n  - "[[讲义资源.md]], [[【数学】联系：极限.canvas]]"',
                [], [], "covered", Path("."),
            )

    def test_mind_test_missing_cannot_be_covered(self) -> None:
        payload = {
            "prediction": "covered",
            "confidence": "high",
            "reasoning_path_summary": "test",
            "critical_steps": [
                {
                    "step": "need rule",
                    "coverage": "missing",
                    "supporting_canvas": None,
                    "supporting_evidence": "",
                }
            ],
            "first_blocked_step": None,
            "missing_rule_candidate": "rule",
        }
        with self.assertRaisesRegex(ValueError, "不能为 covered|必须为 blocked"):
            common.validate_mind_test_payload(payload, [canvas("A.canvas")])

    def test_mind_test_evidence_must_point_to_selected_canvas(self) -> None:
        payload = {
            "prediction": "covered",
            "confidence": "medium",
            "reasoning_path_summary": "test",
            "critical_steps": [
                {
                    "step": "apply rule",
                    "coverage": "explicit",
                    "supporting_canvas": "B.canvas",
                    "supporting_evidence": "rule text",
                }
            ],
            "first_blocked_step": None,
            "missing_rule_candidate": None,
        }
        with self.assertRaisesRegex(ValueError, "不在 selected_canvases"):
            common.validate_mind_test_payload(payload, [canvas("A.canvas")])

    def test_locator_two_turns_must_share_agent_id(self) -> None:
        metadata = {
            "role": "canvas_locator",
            "agent_id": "L1",
            "turn_a_agent_id": "L1",
            "turn_b_agent_id": "L2",
            "model": "gpt-6-luna",
            "reasoning_effort": "high",
            "native_subagent": True,
            "devspace_agent": False,
            "input_sha256": "abc",
            "answer_exposure_before_freeze": False,
        }
        with self.assertRaisesRegex(ValueError, "同一个原生子 Agent"):
            common.validate_agent_metadata(
                metadata,
                role="canvas_locator",
                input_sha256="abc",
                require_locator_continuity=True,
                prebaseline=True,
            )

    def test_locator_turn_b_hash_must_match_real_payload(self) -> None:
        metadata = {
            "role": "canvas_locator",
            "agent_id": "L1",
            "turn_a_agent_id": "L1",
            "turn_b_agent_id": "L1",
            "model": "gpt-6-luna",
            "reasoning_effort": "high",
            "native_subagent": True,
            "devspace_agent": False,
            "input_sha256": "safe",
            "turn_b_input_sha256": "wrong",
            "answer_exposure_before_freeze": False,
        }
        with self.assertRaisesRegex(ValueError, "turn_b_input_sha256"):
            common.validate_agent_metadata(
                metadata,
                role="canvas_locator",
                input_sha256="safe",
                require_locator_continuity=True,
                locator_turn_b_input_sha256="actual",
                prebaseline=True,
            )

    def test_agent_output_hash_must_match_actual_output(self) -> None:
        metadata = {
            "role": "mind_tester",
            "agent_id": "M1",
            "model": "gpt-6-luna",
            "reasoning_effort": "high",
            "native_subagent": True,
            "devspace_agent": False,
            "input_sha256": "input",
            "output_sha256": "wrong",
            "answer_exposure_before_freeze": False,
        }
        with self.assertRaisesRegex(ValueError, "output_sha256"):
            common.validate_agent_metadata(
                metadata,
                role="mind_tester",
                input_sha256="input",
                output_sha256="actual",
                prebaseline=True,
            )

    def test_rank_contract_requires_canonical_python_canvas_adapter(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            vault = Path(directory)
            base_file = vault / common.CANVAS_BASE_RELATIVE_PATH
            base_file.parent.mkdir(parents=True)
            base_file.write_text("filters: {}\n", encoding="utf-8")
            signals_path = vault / "retrieval-signals.json"
            signals_path.write_text(
                json.dumps(
                    {
                        "query": "函数单调性",
                        "expands": ["平方函数", "绝对值比较"],
                        "structure_focus": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            root = common.workspace_root()
            ranker = (
                root
                / ".windsurf"
                / "skills"
                / "math-canvas-knowledge-indexer"
                / "scripts"
                / "rank_canvas_candidates.py"
            )
            matcher = (
                root
                / ".windsurf"
                / "skills"
                / "base-content-matcher"
                / "scripts"
                / "query_base.py"
            )
            rank = {
                "base_engine": "python",
                "base_match_count": 1,
                "min_canvas_colons": common.MIN_CANVAS_COLONS,
                "retrieval_contract": {
                    "adapter_id": common.CANVAS_BASE_ADAPTER_ID,
                    "min_canvas_colons": common.MIN_CANVAS_COLONS,
                    "base_view": common.CANVAS_BASE_VIEW,
                    "retrieval_signals_sha256": common.sha256_file(signals_path),
                    "base_file": str(base_file.resolve()),
                    "base_file_sha256": common.sha256_file(base_file),
                    "ranker_sha256": common.sha256_file(ranker),
                    "base_matcher_sha256": common.sha256_file(matcher),
                },
            }
            contract = build_locator_payload.validate_rank_contract(
                rank,
                signals_path=signals_path,
                vault=vault,
            )
            self.assertEqual(contract["adapter_id"], common.CANVAS_BASE_ADAPTER_ID)

            bad = dict(rank)
            bad["base_engine"] = "obsidian"
            with self.assertRaisesRegex(ValueError, "Python Canvas Base adapter"):
                build_locator_payload.validate_rank_contract(
                    bad,
                    signals_path=signals_path,
                    vault=vault,
                )

    def test_gap_schema_requires_all_fields(self) -> None:
        payload = {
            "gap_count": 1,
            "knowledge_gaps": [
                {
                    "gap_id": "Q-G1",
                    "route_step": "使用 $f(x)$",
                    "gap_type": "trigger",
                    "missing_knowledge": "缺少 $f(x)$ 的判断",
                    "why_current_canvas_is_insufficient": "未给出 $f(x)$ 的规则",
                    "recommended_canvas": "unresolved",
                }
            ],
        }
        with self.assertRaisesRegex(ValueError, "recommended_addition"):
            common.validate_gap_payload(payload)

    def test_unresolved_incident_overrides_year_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            year_dir = Path(directory) / "2017"
            year_dir.mkdir()
            (year_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "year": 2017,
                        "questions": [
                            {
                                "question_number": 1,
                                "question_file": "q1.md",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (year_dir / "cognitive-evaluation.json").write_text(
                json.dumps(
                    {
                        "schema_version": 2,
                        "questions": {
                            "2017-Q1": {
                                "question_id": "2017-Q1",
                                "baseline_frozen": True,
                                "prediction": "covered",
                                "selected_canvases": [],
                                "gap_audit_complete": True,
                                "gap_count": 0,
                                "writeback_complete": True,
                                "phase8_verified": True,
                            }
                        },
                        "process_incidents": [
                            {
                                "incident_id": "i1",
                                "question_id": "2017-Q1",
                                "status": "stopped_process_issue",
                                "resolved_at": None,
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            status = evaluation_status.build_status(year_dir)
            self.assertEqual(status["next_action"], "stop_process_issue")
            self.assertTrue(status["questions_complete"])
            self.assertFalse(status["year_complete"])
            self.assertEqual(len(status["unresolved_process_incidents"]), 1)
            with self.assertRaisesRegex(RuntimeError, "禁止生成年度报告"):
                evaluation_status.render_report(year_dir)

    def test_clean_current_finalize_incident_cannot_be_manually_resolved(self) -> None:
        protected = {"resolution_condition": "clean_current_finalize"}
        ordinary = {"resolution_condition": "manual"}
        self.assertFalse(process_incident.manual_resolution_allowed(protected))
        self.assertTrue(process_incident.manual_resolution_allowed(ordinary))


if __name__ == "__main__":
    unittest.main()
