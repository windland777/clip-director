"""Offline retrieval benchmark. Predict and render without reading the target file."""
import argparse
import shutil
import subprocess
from pathlib import Path
from statistics import mean
from time import perf_counter

from captions import read_srt
from media import active_intervals, digest, save
from studio_index import find_segments, read
from studio_render import build_timeline, export_video, lock_segment, replace_clip, view

HERE = Path(__file__).resolve().parent
REQUESTS = HERE / "evaluation" / "requests.json"
MODES = ("fixed", "asr", "fusion")


def choose(data, mode, query, slot, occupied):
    """Top-1 and constrained Top-1. Fixed spans do not depend on content or labels."""
    if mode == "fixed":
        windows = sorted(data["segments"], key=lambda s: s["start"])
        order = [0, len(windows) // 2, len(windows) - 1]
        order += [i for i in range(len(windows)) if i not in order]
        ranked = [windows[order[slot]]]
    else:
        ranked = find_segments(data, query, mode)
    selected = next(s for s in ranked if s["id"] not in occupied)
    return {
        "slot": slot,
        "query": query,
        "raw": [ranked[0]["start"], ranked[0]["end"]],
        "selected": [selected["start"], selected["end"]],
        "id": selected["id"],
        "score": selected.get("score"),
    }


def speech_offsets(video, srt):
    """First/last subtitle boundary vs actual non-silence per 10 s of rendered speech."""
    scan = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(video), "-vn",
         "-af", "silencedetect=n=-40dB:d=0.30", "-f", "null", "-"],
        check=True, capture_output=True,
    ).stderr.decode(errors="replace")
    intervals = active_intervals(scan, 30_000)
    cues = read_srt(srt)
    offsets = []
    for start in range(0, 30_000, 10_000):
        end = start + 10_000
        voice = [(a, b) for a, b in intervals if start <= (a + b) / 2 < end]
        captions = [x for x in cues if start <= x["start"] < end]
        if not voice or not captions:
            raise ValueError("示例的每个窗口都应有口播和字幕")
        offsets.extend([captions[0]["start"] - voice[0][0],
                        captions[-1]["end"] - voice[-1][1]])
    return offsets


def run_chain(out, src, index_dir, requests, mode):
    out.mkdir(parents=True, exist_ok=False)
    data = read(index_dir / "index.json")
    if data["sha256"] != digest(src):
        raise ValueError("素材与索引不匹配")
    shutil.copyfile(index_dir / "source.srt", out / "source.srt")
    previous = timeline = None
    groups = [requests["initial"]] + [[q] for q in requests["replace_middle"]]
    rows = []
    for version, queries in enumerate(groups, 1):
        started = perf_counter()
        occupied = {s["id"] for s in view(data, timeline)} if timeline else set()
        picks = []
        for q in queries:
            slot = len(picks) if version == 1 else version + 1
            pick = choose(data, mode, q, slot, occupied)
            picks.append(pick)
            occupied.add(pick["id"])
        if version == 1:
            timeline = build_timeline(data, [s["id"] for s in picks])
        else:
            timeline = replace_clip(data, lock_segment(timeline, [0, 2]), picks[0]["id"])
        # This is an ablation of retrieval, without an LLM making editing decisions.
        for clip in timeline["clips"]:
            clip["reason"] = "评测策略 " + mode
        setup = perf_counter() - started
        previous = export_video(src, out, timeline, previous)
        audit = previous["audit"]
        offsets = speech_offsets(out / previous["mp4"], out / previous["srt"])
        row = dict(version=version, picks=picks, render_s=audit["render_seconds"],
                   elapsed_s=round(setup + audit["render_seconds"], 3),
                   cache_hits=previous["cache_hits"], decoded=audit["decoded"],
                   duration_error_s=audit["duration_error"], mp4=previous["mp4"],
                   subtitle_match=audit["subtitles_match_source"], boundary_ms=offsets,
                   lock_violations=audit.get("lock_violations", 0),
                   locked_frames=audit.get("locked_frames", 0), sha256=audit["sha256"])
        rows.append(row)
        print(out.name, "v" + str(version), row["mp4"], row["elapsed_s"], flush=True)
    return dict(kind=requests["kind"], source_sha256=data["sha256"],
                index_sha256=digest(index_dir / "index.json"), mode=mode, edits=rows)


def predict(runs, root):
    requests = read(REQUESTS)
    for name in requests:
        for path in (runs / "clip-inputs" / (name + ".mp4"),
                     runs / ("clip-" + name) / "index.json",
                     runs / ("clip-" + name) / "source.srt"):
            if not path.is_file():
                raise FileNotFoundError(path)
    root.mkdir(parents=True, exist_ok=False)
    chains = []
    for name, req in requests.items():
        for mode in MODES:
            chain = run_chain(root / (name + "-" + mode), runs / "clip-inputs" / (name + ".mp4"),
                              runs / ("clip-" + name), req, mode)
            chains.append(dict(name=name, **chain))
            save(root / "predictions.json", dict(requests_sha256=digest(REQUESTS), chains=chains))


def hit(actual, target):
    """Temporal IoU >= 0.5. Both spans are in seconds."""
    a, b = actual
    c, d = target
    return max(0, min(b, d) - max(a, c)) >= 0.5 * (max(b, d) - min(a, c))


def summarize(chains, targets):
    edits = [row for c in chains for row in c["edits"]]
    queries = [(pick, targets[c["name"]][pick["slot"]]) for c in chains
               for edit in c["edits"] for pick in edit["picks"]]
    changes = [r for r in edits if r["version"] > 1]
    offsets = [abs(ms) for r in edits for ms in r["boundary_ms"]]
    return {
        "requested_exports": 4 * len(chains),
        "decoded": sum(r["decoded"] for r in edits),
        "queries": len(queries),
        "raw_hits": sum(hit(p["raw"], ref) for p, ref in queries),
        "selected_hits": sum(hit(p["selected"], ref) for p, ref in queries),
        "mean_abs_duration_error_s": round(mean(r["duration_error_s"] for r in edits), 4),
        "max_abs_duration_error_s": max(r["duration_error_s"] for r in edits),
        "lock_violations": sum(r["lock_violations"] for r in changes),
        "locked_frames": sum(r["locked_frames"] for r in changes),
        "subtitle_match": sum(r["subtitle_match"] for r in edits),
        "mean_abs_boundary_ms": round(mean(offsets), 1),
        "max_abs_boundary_ms": max(offsets),
        "incremental_hits": sum(r["cache_hits"] for r in changes),
        "incremental_segments": 3 * len(changes),
        "first_s": round(mean(r["elapsed_s"] for r in edits if r["version"] == 1), 3),
        "second_s": round(mean(r["elapsed_s"] for r in edits if r["version"] == 2), 3),
    }


def score(root):
    raw = root / "predictions.json"
    predictions = read(raw)
    requests = read(REQUESTS)
    expected = {(name, mode) for name in requests for mode in MODES}
    chains = predictions["chains"]
    if (predictions["requests_sha256"] != digest(REQUESTS)
            or len(chains) != len(expected)
            or {(c["name"], c["mode"]) for c in chains} != expected
            or any(len(c["edits"]) != 4 for c in chains)):
        raise ValueError("评测尚未全部导出，或任务清单已变动")
    target_path = REQUESTS.with_name("targets.json")
    targets = read(target_path)
    groups = {}
    for kind in sorted({c["kind"] for c in chains}):
        groups[kind] = {}
        for mode in MODES:
            subset = [c for c in chains if c["kind"] == kind and c["mode"] == mode]
            groups[kind][mode] = summarize(subset, targets)
    save(root / "summary.json", dict(predictions_sha256=digest(raw),
                                    targets_sha256=digest(target_path), groups=groups))
    print(root / "summary.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["predict", "score"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--runs", type=Path, default=HERE / "runs")
    opts = parser.parse_args()
    if opts.phase == "predict":
        predict(opts.runs, opts.output)
    else:
        score(opts.output)
