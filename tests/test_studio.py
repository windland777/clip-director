"""Contract tests for the local planner. No remote requests or model downloads."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from captions import read_srt
from media import digest, save
from studio_index import find_segments, write_captions
from studio_render import (
    build_timeline,
    candidates,
    check_frames,
    lock_segment,
    proofread,
    replace_clip,
    undo_edit,
    view,
)
from studio_tools import Studio, role_evidence, role_queries


def make_data():
    segments = [
        {"id": sid, "start": i * 10, "end": i * 10 + 10, "visual": visual, "asr": asr}
        for i, (sid, visual, asr) in enumerate(
            [
                ("a", "图表", "检索示例"),
                ("x", "训练日志", "进行检索"),
                ("d", "网络错误", "查看日志"),
                ("q", "操作过程", "开始演示"),
            ]
        )
    ]
    return {"segments": segments, "duration": 40, "sha256": "f" * 64}


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.data = make_data()
        self.parent = build_timeline(self.data, ["q", "a", "x"])

    def test_modality_boundary(self):
        self.assertEqual(find_segments(self.data, "网络错误")[0]["id"], "d")
        self.assertTrue(all(not s["score"] for s in find_segments(self.data, "网络错误", "asr")))
        self.assertEqual(find_segments(self.data, "查看日志", "asr")[0]["id"], "d")
        with self.assertRaises(ValueError):
            find_segments(self.data, "错误", "labels")

    def test_exclude_short_windows_and_duplicates(self):
        self.data["segments"][-1]["end"] = 39.9
        self.assertNotIn("q", candidates(self.data))
        for ids in [["a", "a", "x"], ["q", "a", "x"], ["a", "x"], ["a", "x", "other"]]:
            with self.assertRaises(ValueError):
                build_timeline(self.data, ids)

    def test_build_does_not_assume_source_order(self):
        self.assertEqual([c["start"] for c in self.parent["clips"]], [30000, 0, 10000])
        self.assertEqual([c["at"] for c in view(self.data, self.parent)], [0, 10, 20])

    def test_lock_and_revert(self):
        locked = lock_segment(self.parent, [0, 2])
        new = replace_clip(self.data, locked, "d")
        self.assertEqual([c["id"] for c in view(self.data, new)], ["q", "d", "x"])
        self.assertEqual(undo_edit(self.data, new, self.parent), self.parent)
        self.assertFalse(self.parent["clips"][0]["locked"])
        new["clips"][2]["subtitle"] = "篡改"
        with self.assertRaises(ValueError):
            undo_edit(self.data, new, self.parent)

    def test_reject_invalid_replacement(self):
        locked = lock_segment(self.parent, [0, 2])
        for sid in ["q", "a", "unknown"]:
            with self.assertRaises(ValueError):
                replace_clip(self.data, locked, sid)
        with self.assertRaises(ValueError):
            replace_clip(self.data, lock_segment(locked, [1]), "d")

    def test_frame_guard(self):
        a = ["X"] * 750
        b = deepcopy(a)
        b[250:500] = ["Y"] * 250
        self.assertEqual(check_frames(a, b)["changed_frames"], 250)
        for i in [249, 500]:
            changed = b.copy()
            changed[i] = "modified"
            with self.assertRaises(ValueError):
                check_frames(a, changed)

    def test_seconds_to_srt(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.srt"
            write_captions(path, [{"start": 10.234, "end": 15.998, "text": "操作"}])
            self.assertEqual(read_srt(path), [{"start": 10234, "end": 15998, "text": "操作"}])

    def test_review_keeps_asr_and_times(self):
        raw = [{"start": 1200, "end": 5600, "text": "样列"}]
        review = {"sha256": "hash", "replace": {"样列": "样例"}}
        self.assertEqual(
            proofread(raw, review, "hash"), [{"start": 1200, "end": 5600, "text": "样例"}]
        )
        self.assertEqual(raw[0]["text"], "样列")
        with self.assertRaises(ValueError):
            proofread(raw, review, "other")

    def test_role_hints_follow_content_not_id(self):
        hits = [
            {"id": s["id"], "speech": s["asr"], "screen": s["visual"]}
            for s in self.data["segments"]
        ]
        instruction = "开头网络错误，中间开始演示，结尾训练日志"
        self.assertEqual(role_queries(instruction, True), {"middle": "开始演示"})
        evidence = role_evidence(instruction, hits, False)
        self.assertEqual([v["options"][0]["id"] for v in evidence.values()], ["d", "q", "x"])
        hits[1]["screen"], hits[2]["screen"] = hits[2]["screen"], hits[1]["screen"]
        self.assertEqual(
            role_evidence(instruction, list(reversed(hits)), False)["opening"]["options"][0]["id"],
            "x",
        )


class RegistryTests(unittest.IsolatedAsyncioTestCase):
    async def test_wrong_topic_does_not_silently_substitute(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "input.mp4"
            source.write_bytes(b"unit")
            data = make_data()
            data["sha256"] = digest(source)
            save(root / "index.json", data)
            studio = Studio(source, root)
            hits = await studio.call("find_segments", query="网络错误")
            studio.evidence = role_evidence("结尾网络错误", hits, False)
            args = '{"opening":"a","middle":"x","ending":"q"}'
            output, _ = await studio.proposals.execute("build_timeline", args)
            self.assertFalse(json.loads(output)["ok"])
            self.assertIsNone(studio.timeline)
            self.assertFalse(studio.accepted)
            output, _ = await studio.proposals.execute("build_timeline", args.replace('"q"', '"d"'))
            self.assertTrue(json.loads(output)["ok"])

    async def test_reject_silent_or_wrong_duration_before_inference(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "input.mp4"
            source.write_bytes(b"unit")
            data = make_data()
            data.update(sha256=digest(source), transcript=[])
            save(root / "index.json", data)
            studio = Studio(source, root)
            with self.assertRaisesRegex(ValueError, "语音"):
                await studio.edit("剪成30秒")
            studio.data["transcript"] = [{"text": "讲解", "start": 0, "end": 1}]
            with self.assertRaisesRegex(ValueError, "30 秒"):
                await studio.edit("剪成45秒")

    async def test_typed_tool_dispatch(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "input.mp4"
            source.write_bytes(b"unit")
            data = make_data()
            data["sha256"] = digest(source)
            save(root / "index.json", data)
            studio = Studio(source, root)
            self.assertEqual([*studio.proposals.tools], ["build_timeline"])
            hits = await studio.call("find_segments", query="操作")
            self.assertEqual(hits[0]["id"], "q")
            for name, args in [
                ("export_video", "{}"),
                ("build_timeline", '{"opening":"a","middle":"x","ending":"q","path":"out"}'),
                ("build_timeline", '{"opening":"a","middle":"x","ending":"x"}'),
            ]:
                output, _ = await studio.proposals.execute(name, args)
                self.assertFalse(json.loads(output)["ok"])
                self.assertFalse(studio.accepted)
            args = '{"opening":"x","middle":"d","ending":"q"}'
            output, _ = await studio.proposals.execute("build_timeline", args)
            self.assertTrue(json.loads(output)["ok"])
            self.assertTrue(studio.accepted)
            self.assertEqual((await studio.call("validate_timeline"))[1]["id"], "d")
            source.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                Studio(source, root)


if __name__ == "__main__":
    unittest.main()
