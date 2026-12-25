"""Build a portable ClipDirector replay, or run the same page on localhost.

Only files referenced by the current index/session are served. Demo data is
read-only. A new edit starts a private workspace under runs/workbench.
"""

import argparse
import array
import asyncio
import functools
import hashlib
import json
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from captions import read_srt

HERE = Path(__file__).resolve().parent
MAX_BYTES = 256 * 1024 * 1024
TEMPLATE = HERE / "docs" / "clipdirector.template.html"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def asset(folder, rel):
    name = Path(rel)
    file = (folder / name).resolve()
    if (
        name.is_absolute()
        or not file.is_relative_to(folder.resolve())
        or file.suffix.lower() not in {".mp4", ".jpg", ".jpeg", ".png", ".srt"}
        or not file.is_file()
    ):
        raise ValueError(f"素材不存在或路径无效 {rel}")
    return file


@functools.lru_cache(maxsize=12)
def waveform(path, mtime):
    """Preview peaks from actual mono PCM. Audio is optional."""
    try:
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-ac",
                "1",
                "-af",
                "aresample=8000:async=1:first_pts=0:min_hard_comp=0.001,asetnsamples=n=512:p=0,asetpts=N/SR/TB",
                "-f",
                "s16le",
                "pipe:1",
            ],
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    pcm = array.array("h", raw)
    width = max(1, len(pcm) // 850)
    peaks = [max(map(abs, pcm[i : i + width])) for i in range(0, len(pcm), width)]
    scale = max(peaks, default=0) or 1
    return [round(100 * x / scale) for x in peaks]


def snapshot(source, folder, job="demo", token="", visuals=True):
    index = read(folder / "index.json")
    session = (
        read(folder / "session.json")
        if (folder / "session.json").exists()
        else {"version": 0, "history": []}
    )
    files = {"original.mp4": source}
    names = [s["frame"] for s in index["segments"]]
    names += [h[k] for h in session["history"] for k in ("mp4", "srt")]
    for name in names:
        files[name] = asset(folder, name)
    data = {
        "name": source.name,
        "index": index,
        "session": session,
        "job": job,
        "token": token,
        "prefix": f"/media/{job}/" if token else "./",
    }
    if visuals:
        data["subtitles"] = {
            h["srt"]: read_srt(files[h["srt"]]) for h in session["history"]
        }
        data["waveforms"] = {
            k: waveform(f, f.stat().st_mtime_ns)
            for k, f in files.items()
            if f.suffix.lower() == ".mp4"
        }
    return data, files


def page(data):
    # Keep transcripts and user instructions as JSON, never executable HTML.
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace(
        "<", r"\u003c"
    )
    return TEMPLATE.read_text(encoding="utf-8").replace("__CLIP_DATA__", payload)


def verify(source, folder):
    expected = read(folder / "index.json")["sha256"]
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError("当前视频与索引的 SHA-256 不一致，请选择对应的素材和目录。")


def build(source, folder):
    verify(source, folder)
    data, _ = snapshot(source, folder)
    original = folder / "original.mp4"
    if not original.exists():
        shutil.copyfile(source, original)
    else:
        verify(original, folder)
    output = folder / "index.html"
    output.write_text(page(data), encoding="utf-8")
    return output


def package(folder, output):
    """Include the media and audit trail, excluding caches and unrelated files."""
    data, files = snapshot(folder / "original.mp4", folder, visuals=False)
    names = set(files) | {
        "index.html",
        "index.json",
        "session.json",
        "source.srt",
        "diff.json",
        "audit.json",
        "workbench.jpg",
    }
    for h in data["session"]["history"]:
        parent = Path(h["mp4"]).parent
        for name in (
            "timeline.json",
            "asr.srt",
            "audit.json",
            "frames.json",
            "tools.json",
            "render.json",
            "diff.json",
        ):
            names.add((parent / name).as_posix())
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        for name in sorted(names):
            f = (folder / name).resolve()
            if f.is_file() and f.is_relative_to(folder.resolve()):
                archive.write(f, name)


def run_studio(action, source, folder, *args):
    cmd = [
        sys.executable,
        "-X",
        "utf8",
        str(HERE / "studio.py"),
        action,
        str(source),
        str(folder),
        *args,
    ]
    result = subprocess.run(
        cmd, capture_output=True, cwd=HERE, timeout=1800, check=False
    )
    if result.returncode:
        error = result.stderr.decode("utf8", "replace").strip().splitlines()
        raise ValueError(error[-1][:500] if error else "请检查素材或指令")


def check_upload(file):
    with file.open("rb") as stream:
        if stream.read(12)[4:8] != b"ftyp":
            raise ValueError("请选择带有 ftyp 文件头的 MP4 视频")
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-f",
            "mov",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "json",
            str(file),
        ],
        capture_output=True,
        timeout=20,
        check=False,
    )
    if probe.returncode:
        raise ValueError("无法读取视频，请确认 MP4 文件内容完整。")
    info = json.loads(probe.stdout)
    if (
        not info.get("streams")
        or not 40 <= float(info.get("format", {}).get("duration", 0)) <= 600
    ):
        raise ValueError("两轮剪辑需 40 秒至 10 分钟的中文讲解 MP4 视频")


def create_app(source, folder, port=8765, workdir=HERE / "runs" / "workbench"):
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.responses import FileResponse, HTMLResponse
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    source, folder = source.resolve(), folder.resolve()
    verify(source, folder)
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    token = secrets.token_urlsafe(32)
    projects = {"demo": (source, folder)}
    worker = asyncio.Lock()

    def lookup(job):
        if job not in projects:
            raise HTTPException(404, "会话不存在或服务已重启，请回到示例页")
        return projects[job]

    @app.get("/")
    @app.get("/project/{job}")
    def render(job: str = "demo"):
        return HTMLResponse(
            page(snapshot(*lookup(job), job, token)[0]),
            headers={
                "Cache-Control": "no-store",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
            },
        )

    @app.get("/media/{job}/{name:path}")
    def media(job: str, name: str):
        files = snapshot(*lookup(job), job, token, visuals=False)[1]
        if name not in files:
            raise HTTPException(404)
        return FileResponse(files[name], headers={"Cache-Control": "no-store"})

    @app.post("/api/{action}/{job}")
    async def handle(action: str, job: str, request: Request):
        if not secrets.compare_digest(request.headers.get("x-clip-token", ""), token):
            raise HTTPException(403, "请刷新工作台")
        if request.headers.get("origin") not in {
            f"http://{h}:{port}" for h in ("127.0.0.1", "localhost")
        }:
            raise HTTPException(403, "仅允许同源本机请求")
        src, out = lookup(job)
        if action == "search":
            from studio import find_segments

            q = (await request.json()).get("query", "")[:256]
            return find_segments(read(out / "index.json"), q, mode="fusion")
        if worker.locked():
            raise HTTPException(409, "本机正在处理其他任务，请稍后重试")
        async with worker:
            try:
                if action in ("new", "upload"):
                    job = uuid4().hex
                    dest = workdir / job
                    dest.mkdir(parents=True)
                    if action == "new":
                        shutil.copyfile(out / "index.json", dest / "index.json")
                        for s in read(out / "index.json")["segments"]:
                            f = asset(out, s["frame"])
                            path = dest / f.relative_to(out.resolve())
                            path.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copyfile(f, path)
                    else:
                        src = dest / "input.mp4"
                        total = 0
                        try:
                            with src.open("wb") as f:
                                async for chunk in request.stream():
                                    total += len(chunk)
                                    if total > MAX_BYTES:
                                        raise ValueError("视频大小超过 256 MiB")
                                    f.write(chunk)
                            await asyncio.to_thread(check_upload, src)
                        except Exception:
                            src.unlink(missing_ok=True)
                            raise
                        await asyncio.to_thread(run_studio, "index", src, dest)
                    out = dest
                elif job != "demo" and action in ("edit", "undo"):
                    args = []
                    body = await request.json()
                    current = snapshot(src, out, visuals=False)[0]["session"]["version"]
                    if body.get("version") != current:
                        raise ValueError("会话已更新，请刷新后操作")
                    if action == "edit":
                        text = body.get("instruction", "").strip()
                        if not 1 <= len(text) <= 500 or current >= 2:
                            raise ValueError(
                                "请输入两轮模板支持的剪辑请求，每轮最多 500 字"
                            )
                        args = [text]
                    elif current != 2:
                        raise ValueError("只能撤销第二轮编辑")
                    await asyncio.to_thread(run_studio, action, src, out, *args)
                else:
                    raise HTTPException(400, "示例只支持回放，请新建剪辑")
                data = snapshot(src, out, job, token)[0]
                projects[job] = (src, out)
                return data
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                raise HTTPException(422, str(exc)) from exc

    return app


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["build", "serve"])
    p.add_argument("source", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--zip", type=Path, help="build 时另存回放压缩包，请使用新文件名")
    args = p.parse_args()
    if args.command == "build":
        print(build(args.source, args.folder))
        if args.zip:
            package(args.folder, args.zip)
            print(args.zip)
    else:
        import uvicorn

        # Chromium cancels range requests while seeking. A selector loop handles
        # those disconnects cleanly on Windows. Model processes run in a worker.
        uvicorn.run(
            create_app(args.source, args.folder, args.port),
            host="127.0.0.1",
            port=args.port,
            loop="asyncio:SelectorEventLoop",
        )
