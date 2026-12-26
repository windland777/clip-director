"""Evaluation invariants, independent of the actual score and source footage."""
import tempfile
import unittest
from pathlib import Path

from clip_eval import REQUESTS, choose, digest, hit, save, score
from clip_silent import visual_only


class ClipEvaluationTest(unittest.TestCase):
    def setUp(self):
        self.data = {
            "segments": [
                {"id": str(i), "start": i * 10, "end": i * 10 + 10,
                 "asr": "模型训练" if i == 2 else "操作",
                 "visual": "模型训练" if i == 4 else "标题"}
                for i in range(6)
            ]
        }

    def test_fixed_ignores_content(self):
        first = [choose(self.data, "fixed", "训练", i, set())["id"] for i in range(6)]
        second = [choose(self.data, "fixed", "操作", i, set())["id"] for i in range(6)]
        self.assertEqual(first, second)
        self.assertEqual(len(set(first)), 6)
        self.assertEqual(first[:3], ["0", "3", "5"])

    def test_separate_raw_and_constrained(self):
        pick = choose(self.data, "fusion", "模型训练", 3, {"2", "0", "3"})
        self.assertEqual(pick["raw"], [20, 30])
        self.assertEqual(pick["selected"], [40, 50])
        self.assertNotIn(pick["id"], {"2", "0", "3"})
        self.assertEqual(choose(self.data, "asr", "模型训练", 3, {"2"})["score"], 0)

    def test_half_overlap_threshold(self):
        self.assertTrue(hit([10, 20], [10, 15]))
        self.assertFalse(hit([10, 20], [15, 25]))
        self.assertFalse(hit([0, 10], [10, 20]))

    def test_visual_only_does_not_change_frozen_asr(self):
        self.data["transcript"] = [{"text": "模型训练"}]
        masked = visual_only(self.data)
        self.assertNotIn("transcript", masked)
        self.assertTrue(all(not s["asr"] for s in masked["segments"]))
        self.assertEqual(self.data["segments"][2]["asr"], "模型训练")
        self.assertEqual(choose(masked, "fusion", "模型训练", 0, set())["id"], "4")

    def test_cannot_report_partial_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            save(root / "predictions.json", {"requests_sha256": digest(REQUESTS), "chains": []})
            with self.assertRaises(ValueError):
                score(root)
            self.assertFalse((root / "summary.json").exists())


if __name__ == "__main__":
    unittest.main()
