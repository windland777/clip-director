import tempfile
import unittest
from pathlib import Path

from captions import clip_cues
from director import render
from media import FF, digest, inspect_media, run
from timeline import replace, validate


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.t = {"version": 1, "parent": None, "clips": [
            dict(id=str(i), source="a"*64, start=a, end=a+n, position=p,
                 locked=i in (0,3), subtitle="说明", reason="测试")
            for i,(a,n,p) in enumerate([(0,8000,0),(8000,8000,8000),
                                         (24000,9000,16000),(50000,5000,25000)])
        ]}

    def test_empty(self):
        with self.assertRaises(ValueError):
            validate({"clips": []}, 60000)

    def test_duration(self):
        self.t["clips"][-1]["end"] -= 1
        with self.assertRaises(ValueError):
            validate(self.t, 60000)

    def test_locked(self):
        with self.assertRaises(ValueError):
            replace(self.t, 1, 0, 0, "test", 60000)

    def test_stale(self):
        with self.assertRaises(ValueError):
            replace(self.t, 0, 2, 0, "test", 60000)

    def test_repeat(self):
        v = replace(self.t, 1, 2, 36000, "报错分析", 60000)
        with self.assertRaises(ValueError):
            replace(v, 1, 2, 36000, "报错分析", 60000)
        self.assertEqual(self.t["clips"][2]["start"], 24000)

    def test_cue_cross_cut(self):
        self.assertEqual(
            clip_cues([dict(start=23000, end=25000, text="说明")], self.t["clips"][2]),
            [dict(start=16000, end=17000, text="说明")],
        )

    def test_no_audio_and_mixed_resolution_normalization(self):
        for size in ["320x240", "424x240"]:
            with self.subTest(size=size), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                src = root / "中文 路径.mp4"
                run(
                    FF
                    + [
                        "-f",
                        "lavfi",
                        "-i",
                        f"color=black:s={size}:r=5",
                        "-t",
                        "30",
                        str(src),
                    ]
                )
                c = dict(self.t["clips"][0], start=0, end=30000, source=digest(src))
                render(root, src, dict(version=1, parent=None, clips=[c]))
                info = inspect_media(root / "v1.mp4")
                self.assertEqual(
                    [s["codec_name"] for s in info["streams"]], ["h264", "aac"]
                )
                self.assertEqual(info["streams"][0]["width"], 1280)
