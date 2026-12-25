"""Fast contract checks. Real video and browser checks use the separate demo output."""

import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

import workbench

try:
    from fastapi.testclient import TestClient
except ImportError:
    TestClient = None


class ReplayTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "in.mp4"
        self.source.write_bytes(b"contract fixture")
        self.out = self.root / "demo"
        self.out.mkdir()
        (self.out / "frames").mkdir()
        (self.out / "frames/one.jpg").write_bytes(b"image")
        self.index = {
            "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest(),
            "segments": [
                {
                    "id": "any",
                    "frame": "frames/one.jpg",
                    "asr": "</script>",
                    "visual": "界面",
                }
            ],
        }
        (self.out / "index.json").write_text(json.dumps(self.index), encoding="utf8")
        mock = patch.object(workbench, "waveform", return_value=[])
        mock.start()
        self.addCleanup(mock.stop)

    def test_safe_replay(self):
        html = workbench.build(self.source, self.out).read_text(encoding="utf8")
        self.assertNotIn("__CLIP_DATA__", html)
        self.assertEqual(html.count("</script>"), 1)
        self.assertIn(r"\u003c/script>", html)
        self.assertEqual(
            (self.out / "original.mp4").read_bytes(), self.source.read_bytes()
        )
        with self.assertRaises(ValueError):
            workbench.asset(self.out, "../in.mp4")
        (self.out / "scratch.txt").write_text("debug")
        archive = self.root / "replay.zip"
        workbench.package(self.out, archive)
        with ZipFile(archive) as z:
            self.assertEqual(
                set(z.namelist()),
                {"index.html", "index.json", "original.mp4", "frames/one.jpg"},
            )
            self.assertEqual(z.read("original.mp4"), self.source.read_bytes())
        with self.assertRaises(FileExistsError):
            workbench.package(self.out, archive)

    def test_mismatched_media(self):
        self.source.write_bytes(b"different media")
        with self.assertRaises(ValueError):
            workbench.build(self.source, self.out)


@unittest.skipUnless(TestClient, "install requirements.txt")
class ServiceTest(unittest.TestCase):
    setUp = ReplayTest.setUp

    def test_edit_guard(self):
        app = workbench.create_app(
            self.source, self.out, workdir=self.root / "projects"
        )
        origin = "http://127.0.0.1:8765"
        with TestClient(app, base_url=origin) as client:
            html = client.get("/").text
            data, _ = json.JSONDecoder().raw_decode(html.split("const DATA=")[1])
            headers = {"Origin": origin, "X-Clip-Token": data["token"]}
            self.assertEqual(client.get("/media/demo/index.json").status_code, 404)
            self.assertEqual(client.get("/media/demo/frames/one.jpg").content, b"image")
            self.assertEqual(client.post("/api/new/demo").status_code, 403)
            self.assertEqual(
                client.post("/api/edit/demo", headers=headers).status_code, 400
            )
            self.assertEqual(
                client.post(
                    "/api/upload/demo", headers=headers, content=b"invalid mp4"
                ).status_code,
                422,
            )
            project = client.post("/api/new/demo", headers=headers).json()
            self.assertEqual(project["session"]["version"], 0)
            self.assertNotEqual(project["job"], "demo")
            self.assertEqual(
                client.post(
                    "/api/edit/" + project["job"], headers=headers, json={"version": 1}
                ).status_code,
                422,
            )
            self.assertFalse((self.out / "session.json").exists())
