"""Translate seconds to milliseconds and verify each exported revision."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from captions import clip_cues, read_srt
from director import render
from media import digest, save
from quality import inspect_output
from studio_index import read, write_captions
from timeline import Clip, replace, validate
from timeline import undo


def length(data):
    return round(data["duration"] * 1000)


def candidates(data):
    return {s["id"]: s for s in data["segments"] if round((s["end"] - s["start"]) * 1000) == 10000}


def label(segment):
    text = segment["asr"] or segment["visual"]
    return " ".join(text.split())[:100]


def build_timeline(data, ids):
    if len(ids) != 3 or len(set(ids)) != 3:
        raise ValueError("请为开头、中段和结尾各选一个不同的候选 ID")
    by_id = candidates(data)
    clips = []
    for i, sid in enumerate(ids):
        if sid not in by_id:
            raise ValueError("无此十秒候选 " + sid)
        s = by_id[sid]
        clip = Clip(
            id=f"clip-{i}",
            source=data["sha256"],
            start=round(s["start"] * 1000),
            end=round(s["end"] * 1000),
            position=i * 10000,
            locked=False,
            subtitle=label(s),
            reason="模型选段 " + sid,
        )
        clips.append(clip.model_dump())
    timeline = {"version": 1, "parent": None, "clips": clips}
    validate(timeline, length(data), data["sha256"])
    return timeline


def lock_segment(timeline, positions):
    locked = deepcopy(timeline)
    for pos in positions:
        if pos < 0 or pos >= len(locked["clips"]):
            raise ValueError("不存在的片段")
        locked["clips"][pos]["locked"] = True
    return locked


def replace_clip(data, timeline, sid):
    s = candidates(data).get(sid)
    if not s or any(c["start"] == round(s["start"] * 1000) for c in timeline["clips"]):
        raise ValueError("请选择尚未使用的十秒候选片段")
    return replace(
        timeline, timeline["version"], 1, round(s["start"] * 1000), label(s), length(data)
    )


def undo_edit(data, current, parent):
    # Locks belong to the second request. Verify them before reverting that transaction.
    expected = lock_segment(parent, [0, 2])
    undo(current, expected, length(data), data["sha256"])
    return parent


def view(data, timeline):
    ids = {round(s["start"] * 1000): sid for sid, s in candidates(data).items()}
    return [
        {
            "id": ids[c["start"]],
            "start": c["start"] / 1000,
            "end": c["end"] / 1000,
            "at": c["position"] / 1000,
            "locked": c["locked"],
        }
        for c in timeline["clips"]
    ]


def check_frames(old, new):
    if len(old) != 750 or len(new) != 750:
        raise ValueError("成片帧数异常")
    changes = [i for i, pair in enumerate(zip(old, new)) if pair[0] != pair[1]]
    violations = sum(i < 250 or i >= 500 for i in changes)
    if violations:
        raise ValueError(f"锁定区域有 {violations} 帧被改动")
    return {"locked_frames": 500, "lock_violations": violations, "changed_frames": len(changes)}


def proofread(cues, review, sha256):
    if review["sha256"] != sha256:
        raise ValueError("校对表与当前素材不匹配")
    fixed = deepcopy(cues)
    for cue in fixed:
        for src, dst in review["replace"].items():
            if not src.strip() or not dst.strip() or not dst.isprintable():
                raise ValueError("无效的字幕校对项")
            cue["text"] = cue["text"].replace(src, dst)
    return fixed


def write_ms(path, cues):
    write_captions(
        path,
        [{"start": c["start"] / 1000, "end": c["end"] / 1000, "text": c["text"]} for c in cues],
    )


def export_video(source, root, timeline, previous=None, review=None):
    started = perf_counter()
    name = "v" + str(timeline["version"])
    folder = name
    revision = 1
    while (root / folder).exists():
        revision += 1
        folder = f"{name}-r{revision}"
    with TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        sidecar = root / "source.srt"
        raw = read_srt(sidecar)
        original = [x for c in timeline["clips"] for x in clip_cues(raw, c)]
        if review:
            sidecar = stage / "reviewed.srt"
            write_ms(sidecar, proofread(raw, review, timeline["clips"][0]["source"]))
            write_ms(stage / "asr.srt", original)
        render(stage, source, timeline, cache=root / "cache", sidecar=sidecar, align_audio=True)
        render_seconds = round(perf_counter() - started, 3)
        audit, hashes = inspect_output(stage, name)
        expected = (
            proofread(original, review, timeline["clips"][0]["source"]) if review else original
        )
        actual = read_srt(stage / (name + ".srt"))
        if actual != expected:
            raise ValueError("字幕与所选片段的 ASR 时间戳不匹配")
        logs = read(stage / (name + ".render.json"))
        audit.update(
            subtitles_match_source=actual == original,
            subtitle_times_match_asr=True,
            reviewed_cues=sum(a != b for a, b in zip(actual, original)),
            duration_error=round(abs(audit["duration"] - 30), 3),
            render_seconds=render_seconds,
            sha256=digest(stage / (name + ".mp4")),
        )
        if previous:
            before = (root / previous["mp4"]).parent
            audit.update(check_frames(read(before / "frames.json"), hashes))
            old = read(before / "render.json")
            if any(logs[i]["key"] != old[i]["key"] for i in (0, 2)):
                raise ValueError("锁定片段的渲染配方发生了变化")
            audit["locked_recipes_equal"] = True
        save(stage / "frames.json", hashes)
        save(stage / "audit.json", audit)
        for old, new in (
            (".mp4", "export.mp4"),
            (".srt", "captions.srt"),
            (".timeline.json", "timeline.json"),
            (".render.json", "render.json"),
        ):
            (stage / (name + old)).rename(stage / new)
        dest = root / folder
        dest.mkdir()
        for path in stage.iterdir():
            path.rename(dest / path.name)
    return {
        "mp4": f"{folder}/export.mp4",
        "srt": f"{folder}/captions.srt",
        "timeline": f"{folder}/timeline.json",
        "cache_hits": sum(l["hit"] for l in logs),
        "audit": audit,
        "review": review,
    }
