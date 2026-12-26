"""Segment-level encoding, cache and assembly."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from captions import clip_cues, read_srt, stamp
from media import FF, concat, digest, inspect_media, run, save
from timeline import validate

SIZE = "1280:720"
FONT = Path("C:/Windows/Fonts/msyh.ttc")


def encode_segment(source, clip, cues, cache, source_id, has_audio, align_audio=False):
    duration = clip["end"] - clip["start"]
    local = [
        (c["start"] - clip["position"], c["end"] - clip["position"], c["text"])
        for c in cues
    ]
    recipe = [
        source_id,
        clip["start"],
        clip["end"],
        SIZE,
        local,
        FONT.exists(),
        "h264-aac48k-25-pts" if align_audio else "h264-aac48k-25-v2",
    ]
    key = hashlib.sha256(json.dumps(recipe).encode()).hexdigest()
    target = cache / (key + ".mp4")
    if target.is_file():
        return target, True

    filters = [
        f"scale={SIZE}:force_original_aspect_ratio=decrease",
        f"pad={SIZE}:(ow-iw)/2:(oh-ih)/2",
        "setsar=1",
        "fps=25",
        "setpts=PTS-STARTPTS",
    ]
    with TemporaryDirectory(dir=cache) as staging:
        if FONT.exists():
            for i, (start, end, text) in enumerate(local):
                subtitle = Path(staging) / f"cue-{i}.txt"
                subtitle.write_text(text, encoding="utf8")
                escaped = (
                    subtitle.resolve()
                    .as_posix()
                    .replace(":", r"\:")
                    .replace("'", r"'\''")
                )
                filters.append(
                    f"drawtext=enable='gte(t,{start / 1000})*lt(t,{end / 1000})':expansion=none:"
                    f"fontfile='C\\:/Windows/Fonts/msyh.ttc':textfile='{escaped}':"
                    "fontsize=35:x=(w-tw)/2:y=h-95:fontcolor=white:box=1:boxborderw=10:boxcolor=black@0.68"
                )
        temp = Path(staging) / "encoded.mp4"
        args = FF + ["-ss", str(clip["start"] / 1000), "-i", str(source)]
        if not has_audio:
            args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"]
        run(
            args
            + [
                "-t",
                str(duration / 1000),
                "-vf",
                ",".join(filters),
                "-af",
                ("aresample=48000:async=1:first_pts=0:min_hard_comp=0.001"
                 if align_audio else "aresample=48000") + ",asetpts=PTS-STARTPTS,apad",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-ac",
                "1",
                str(temp),
            ]
        )
        temp.replace(target)
    return target, False


def render(root, source, timeline, cache=None, cancel=None, sidecar=None, align_audio=False):
    name = "v" + str(timeline["version"])
    if any(
        (root / (name + suffix)).exists()
        for suffix in [".mp4", ".srt", ".timeline.json", ".render.json"]
    ):
        raise FileExistsError("请为新实验选择独立输出目录")
    probe = inspect_media(source)
    length = round(float(probe["format"]["duration"]) * 1000)
    source_id = digest(source)
    validate(timeline, length, source_id)
    has_audio = any(s["codec_type"] == "audio" for s in probe["streams"])
    cues = read_srt(sidecar) if sidecar is not None else None
    if cues and cues[-1]["end"] > length:
        raise ValueError("源字幕超出素材时长")
    cache = cache or root / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    parts, log, subs = [], [], []
    for clip in timeline["clips"]:
        if cancel and cancel():
            raise InterruptedError("render cancelled")
        if cues is not None:
            selected = clip_cues(cues, clip)
        else:
            end = clip["position"] + clip["end"] - clip["start"]
            selected = [dict(start=clip["position"], end=end, text=clip["subtitle"])]
        for cue in selected:
            subs.append(
                f"{len(subs) + 1}\n{stamp(cue['start'])} --> {stamp(cue['end'])}\n{cue['text']}\n"
            )
        target, hit = encode_segment(
            source, clip, selected, cache, source_id, has_audio, align_audio
        )
        parts.append(target)
        log.append(dict(clip=clip["id"], hit=hit, key=target.stem))
    if cancel and cancel():
        raise InterruptedError("render cancelled")
    with TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        concat(parts, stage / (name + ".mp4"))
        (stage / (name + ".srt")).write_text("\n".join(subs), encoding="utf-8-sig")
        save(stage / (name + ".timeline.json"), timeline)
        save(stage / (name + ".render.json"), log)
        for suffix in (".srt", ".timeline.json", ".render.json", ".mp4"):
            (stage / (name + suffix)).rename(root / (name + suffix))
