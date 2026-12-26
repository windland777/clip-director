"""Versioned clips and timeline invariants. Offsets are integral milliseconds."""

from pydantic import BaseModel, ConfigDict, Field


class StrictRecord(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", str_strip_whitespace=True, str_min_length=1
    )


class Clip(StrictRecord):
    id: str
    source: str = Field(pattern=r"^[a-f0-9]{64}$")
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    position: int = Field(ge=0)
    locked: bool
    subtitle: str
    reason: str


class Timeline(StrictRecord):
    version: int = Field(ge=1)
    parent: int | None
    clips: list[Clip] = Field(min_length=1)


class Edit(StrictRecord):
    parent: int = Field(ge=1)
    index: int = Field(ge=0)
    start: int = Field(ge=0)
    label: str = Field(max_length=100)


def validate(t, length, source_id=None):
    record = Timeline.model_validate(t)
    if record.parent != (record.version - 1 or None):
        raise ValueError("版本链无效")
    if len({clip.id for clip in record.clips}) != len(record.clips):
        raise ValueError("片段 ID 重复")
    pos = 0
    expected = source_id or record.clips[0].source
    for clip in record.clips:
        if clip.source != expected:
            raise ValueError("素材标识不匹配")
        if clip.position != pos or not clip.start < clip.end <= length:
            raise ValueError("时间线范围错误")
        pos += clip.end - clip.start
    if pos != 30000:
        raise ValueError("无法满足目标时长")


def replace(t, parent, index, start, label, length):
    edit = Edit(parent=parent, index=index, start=start, label=label)
    validate(t, length)
    record = Timeline.model_validate(t)
    if edit.index >= len(record.clips) or not edit.label.isprintable():
        raise ValueError("编辑参数无效")
    clip = record.clips[edit.index]
    if record.version != edit.parent or clip.locked:
        raise ValueError("过期版本或锁定片段")
    if clip.start == edit.start and clip.subtitle == edit.label:
        raise ValueError("片段已在指定位置")
    duration = clip.end - clip.start
    clip.start, clip.end = edit.start, edit.start + duration
    clip.subtitle = edit.label
    clip.reason = f"按编辑请求替换为{edit.label}"
    record.parent, record.version = record.version, record.version + 1
    result = record.model_dump()
    validate(result, length)
    return result


def undo(timeline, parent, length, source_id):
    validate(timeline, length, source_id)
    validate(parent, length, source_id)
    if timeline["parent"] != parent["version"] or len(parent["clips"]) != len(
        timeline["clips"]
    ):
        raise ValueError("无效的父版本")
    for before, after in zip(parent["clips"], timeline["clips"]):
        if (
            before["id"] != after["id"]
            or before["locked"] != after["locked"]
            or (before["locked"] and before != after)
        ):
            raise ValueError("父版本与当前锁定状态不一致")
    return parent
