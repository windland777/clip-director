"""Media I/O, file identity and speech intervals."""

import hashlib
import json
import re
import subprocess


FF = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]


def run(args):
    try:
        return subprocess.run(args, capture_output=True, check=True).stdout
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(exc.stderr.decode("utf8", errors="replace")[-1500:]) from exc


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def inspect_media(path):
    probe = json.loads(
        run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_format",
                "-show_streams",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    video = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise ValueError("输入缺少视频")
    probe["rotation"] = next(
        (d["rotation"] for d in video.get("side_data_list", []) if "rotation" in d),
        int(video.get("tags", {}).get("rotate", 0)),
    )
    return probe


def concat(parts, target):
    manifest = target.with_suffix(".concat")
    entries = [p.resolve().as_posix().replace("'", "'\\''") for p in parts]
    manifest.write_text(
        "".join(f"file '{name}'\n" for name in entries), encoding="utf8"
    )
    run(
        FF
        + ["-f", "concat", "-safe", "0", "-i", str(manifest), "-c", "copy", str(target)]
    )


def active_intervals(scan, length):
    intervals = []
    cursor = 0
    for event, seconds in re.findall(r"silence_(start|end): ([\d.]+)", scan):
        ms = min(length, round(float(seconds) * 1000))
        if event == "start":
            if cursor < ms:
                intervals.append([cursor, ms])
            cursor = length
        else:
            cursor = ms
    if cursor < length:
        intervals.append([cursor, length])
    return intervals
