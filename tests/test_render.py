import json
import tempfile
import unittest
from pathlib import Path

from captions import read_srt
from director import render
from media import FF, run, digest
from timeline import validate


class RenderContract(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "素材.mp4"
        run(FF + ["-f", "lavfi", "-i", "color=black:s=320x240:r=5",
                  "-t", "32", str(self.source)])
        self.timeline = {"version": 1, "parent": None, "clips": [
            dict(id=str(i), source=digest(self.source), start=s, end=s + 10000,
                 position=i * 10000, locked=False, subtitle="字幕", reason="测试")
            for i, s in enumerate([0, 12000, 22000])
        ]}

    def test_multiple_cues_cross_cut_and_burn(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            srt = out / "测试.srt"
            srt.write_text(
                "1\n00:00:06,000 --> 00:00:14,000\n跨切点字幕\n\n2\n00:00:16,000 --> 00:00:18,000\n第二条字幕\n",
                encoding="utf8",
            )
            render(out, self.source, self.timeline, sidecar=srt)
            self.assertEqual(
                [(c["start"], c["end"]) for c in read_srt(out / "v1.srt")],
                [(6000, 10000), (10000, 12000), (14000, 16000)],
            )
            empty = out / "empty"
            empty.mkdir()
            blank = empty / "none.srt"
            blank.write_text("", encoding="utf8")
            render(
                empty, self.source, self.timeline, cache=out / "cache", sidecar=blank
            )
            hits = json.loads((empty / "v1.render.json").read_text())
            self.assertEqual(
                [entry["hit"] for entry in hits], [False, False, True]
            )

            def frame(path, sec):
                return run(
                    FF
                    + [
                        "-ss",
                        str(sec),
                        "-i",
                        str(path),
                        "-frames:v",
                        "1",
                        "-f",
                        "rawvideo",
                        "-pix_fmt",
                        "rgb24",
                        "-",
                    ]
                )

            self.assertEqual(frame(out / "v1.mp4", 3), frame(empty / "v1.mp4", 3))
            self.assertNotEqual(frame(out / "v1.mp4", 8), frame(empty / "v1.mp4", 8))

    def test_unknown_field(self):
        self.timeline["clips"][0]["extra"] = True
        with self.assertRaises(ValueError):
            validate(self.timeline, 60000)

    def test_wrong_source(self):
        self.timeline["clips"][0]["source"] = "0" * 64
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                render(Path(tmp), self.source, self.timeline)
