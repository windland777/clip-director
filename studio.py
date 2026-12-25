"""ClipDirector | Local two-turn recording editor."""

import argparse
import asyncio
import json
from pathlib import Path

from studio_index import build_index, find_segments, read

FIRST = "将这段技术演示视频剪辑成30秒，开头展示实验结果，中间展示操作过程，结尾保留评测数据，添加中文字幕。"
SECOND = "锁定开头和结尾，把中间部分替换成程序报错分析，保持总时长不变。"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["index", "find", "edit", "demo", "undo"])
    cli.add_argument("source", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("instruction", nargs="?")
    cli.add_argument("--mode", default="fusion", choices=["asr", "fusion"])
    cli.add_argument("--corrections", type=Path, help="只校对成片字幕，不参与检索或规划")
    args = cli.parse_args()
    source, root = args.source.resolve(), args.out.resolve()
    if args.action in ("index", "demo"):
        data = build_index(source, root)
        print(f"{len(data['segments'])} windows -> {root / 'index.json'}")
        if args.action == "index":
            return
    if args.action in ("find", "edit") and not args.instruction:
        cli.error("请输入检索或剪辑指令")
    if args.action == "find":
        hits = find_segments(read(root / "index.json"), args.instruction, args.mode)
        print(json.dumps(hits[:5], ensure_ascii=False, indent=2))
        return
    from studio_tools import run_session

    if args.action == "demo":
        if (root / "session.json").exists():
            cli.error("演示需要没有历史会话的目录")
        for instruction in (FIRST, SECOND):
            asyncio.run(run_session(source, root, instruction, corrections=args.corrections))
    else:
        asyncio.run(
            run_session(
                source,
                root,
                args.instruction,
                undo=args.action == "undo",
                corrections=args.corrections,
            )
        )
    print(root / "session.json")


if __name__ == "__main__":
    main()
