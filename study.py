"""只读练习。复用真实索引、会话与评测，绝不发起模型请求。"""
import argparse
from pathlib import Path

from clip_eval import summarize
from media import digest
from studio_index import read, terms, find_segments
from studio_render import check_frames, undo_edit, view

HERE = Path(__file__).resolve().parent
EVAL = HERE / "evaluation"


def search(data, query):
    wanted = terms(query)
    print("查询词对", sorted(wanted))
    for s in find_segments(data, query):
        a, v = wanted & terms(s["asr"]), wanted & terms(s["visual"])
        print(s["id"], "ASR", sorted(a), "画面", sorted(v), "排序分", s["score"])


def compare(root):
    data = read(root / "index.json")
    session = read(root / "session.json")
    if len(session["history"]) != 2:
        raise ValueError("需要完成两轮的会话")
    frames, timelines = [], []
    for rec in session["history"]:
        mp4 = root / rec["mp4"]
        folder = mp4.parent
        if digest(mp4) != rec["audit"]["sha256"]:
            raise ValueError("成片与验收记录不符")
        t = read(root / rec["timeline"])
        if view(data, t) != rec["clips"]:
            raise ValueError("时间线与会话不符")
        timelines.append(t)
        frames.append(read(folder / "frames.json"))
        print(folder.name, "镜头", [x["id"] for x in rec["clips"]],
              "缓存", [x["hit"] for x in read(folder / "render.json")])
        for tool in read(folder / "tools.json"):
            if tool["caller"] != "harness":
                print(tool["caller"], tool["tool"], tool["args"])
    print("比较已记录的帧摘要", check_frames(*frames))
    print("撤销校验", undo_edit(data, timelines[1], timelines[0]) == timelines[0])


def scores():
    data, ref = read(EVAL / "predictions.json"), read(EVAL / "targets.json")
    summary = read(EVAL / "summary.json")
    for key in ("predictions", "targets"):
        if digest(EVAL / f"{key}.json") != summary[f"{key}_sha256"]:
            raise ValueError("记录摘要不一致")
    if digest(EVAL / "requests.json") != data["requests_sha256"]:
        raise ValueError("任务清单有变")
    for kind, modes in summary["groups"].items():
        for mode, expected in modes.items():
            chain = [x for x in data["chains"] if (x["kind"], x["mode"]) == (kind, mode)]
            r = summarize(chain, ref)
            if r != expected:
                raise ValueError(f"{kind}/{mode} 与已存报告不符")
            print(kind, mode, f'命中 {r["selected_hits"]}/{r["queries"]}',
                  f'解码 {r["decoded"]}/{r["requested_exports"]}',
                  f'缓存 {r["incremental_hits"]}/{r["incremental_segments"]}')


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=["search", "compare", "score"])
    p.add_argument("query", nargs="?", default="程序报错分析")
    p.add_argument("--root", type=Path, default=HERE / "runs/clip-studio")
    args = p.parse_args()
    if args.task == "search":
        index = args.root / "index.json"
        search(read(index if index.exists() else EVAL / "tracewise.index.json"), args.query)
    elif args.task == "compare":
        compare(args.root)
    else:
        scores()
