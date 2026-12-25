"""Validate both streams and compare every decoded video frame in the demo."""

from captions import read_srt
from media import FF, digest, inspect_media, run


def inspect_output(root, name):
    path = root / (name + ".mp4")
    probe = inspect_media(path)
    streams = [s["codec_name"] for s in probe["streams"]]
    duration = float(probe["format"]["duration"])
    if abs(duration - 30) > 0.25 or streams != ["h264", "aac"]:
        raise ValueError(f"Unexpected duration or streams: {duration}, {streams}")
    cues = read_srt(root / (name + ".srt"))
    if not cues or cues[-1]["end"] > 30000:
        raise ValueError("字幕为空或越界")
    run(FF + ["-xerror", "-i", str(path), "-f", "null", "-"])
    frames = []
    for second in [2, 18, 28]:
        frame = root / f"{name}-{second}.png"
        run(FF + ["-ss", str(second), "-i", str(path), "-frames:v", "1", str(frame)])
        frames.append(digest(frame))
    data = run(FF + ["-i", str(path), "-map", "0:v:0", "-f", "framemd5", "-"]).decode()
    hashes = [
        line.rsplit(",", 1)[-1].strip()
        for line in data.splitlines()
        if not line.startswith("#")
    ]
    if len(hashes) != 750:
        raise ValueError("预期 30 秒、25 fps 的 750 帧视频")
    return dict(
        duration=duration,
        streams=streams,
        frames=frames,
        decoded=True,
        decoded_frames=len(hashes),
        subtitle_count=len(cues),
        subtitles_in_bounds=True,
    ), hashes
