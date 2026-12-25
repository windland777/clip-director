"""Read, crop and remap subtitle intervals in integer milliseconds."""

import re


def stamp(ms):
    return (
        f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    )


def timestamp(value):
    match = re.fullmatch(r"(\d{2,}):(\d{2}):(\d{2}),(\d{3})", value)
    if not match:
        raise ValueError("无效 SRT 时间戳")
    hours, minutes, seconds, millis = map(int, match.groups())
    if minutes >= 60 or seconds >= 60:
        raise ValueError("无效 SRT 时间戳")
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def read_srt(path):
    cues = []
    content = path.read_text(encoding="utf-8-sig").strip()
    for block in re.split(r"\n\s*\n", content) if content else []:
        ordinal, times, text = block.split("\n", 2)
        start, end = map(timestamp, times.split(" --> "))
        if (
            not ordinal.isdecimal()
            or start >= end
            or (cues and cues[-1]["end"] > start)
        ):
            raise ValueError("字幕必须单调且不重叠")
        cues.append(dict(start=start, end=end, text=text))
    return cues


def clip_cues(cues, clip):
    result = []
    offset = clip["position"] - clip["start"]
    for cue in cues:
        start = max(cue["start"], clip["start"])
        end = min(cue["end"], clip["end"])
        if end > start:
            result.append(
                dict(start=start + offset, end=end + offset, text=cue["text"])
            )
    return result
