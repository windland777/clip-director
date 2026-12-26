"""Retrieval-only stress test: remove narration from frozen indexes, keep visual text."""
from clip_eval import REQUESTS, choose, digest, hit, read, save

ARCHIVE = REQUESTS.parent


def visual_only(index):
    return {"segments": [
        dict(id=s["id"], start=s["start"], end=s["end"], visual=s["visual"], asr="")
        for s in index["segments"]
    ]}


def predict():
    predictions = []
    for name, req in read(REQUESTS).items():
        source = ARCHIVE / (name + ".index.json")
        data = visual_only(read(source))
        queries = req["initial"] + req["replace_middle"]
        occupied, picks = [], []
        for slot, query in enumerate(queries):
            pick = choose(data, "fusion", query, slot, set(occupied))
            if slot < 3:
                occupied.append(pick["id"])
            else:
                occupied[1] = pick["id"]
            picks.append(pick)
        predictions.append(dict(name=name, index_sha256=digest(source), kind=req["kind"], picks=picks))
    return predictions


def summarize(items, targets):
    raw, selected = [], []
    for item in items:
        refs = targets[item["name"]]
        raw.append([hit(p["raw"], refs[p["slot"]]) for p in item["picks"]])
        selected.append([hit(p["selected"], refs[p["slot"]]) for p in item["picks"]])
    return dict(targets=sum(map(len, raw)), raw_hits=sum(map(sum, raw)),
                selected_hits=sum(map(sum, selected)), requests=4 * len(items),
                satisfied=sum(int(all(matches[:3])) + sum(matches[3:]) for matches in selected))


def main():
    predictions = predict()
    # Load evaluation references and previous run hashes only after all selections are frozen.
    previous = read(ARCHIVE / "predictions.json")
    hashes = {c["name"]: c["index_sha256"] for c in previous["chains"]}
    if digest(REQUESTS) != previous["requests_sha256"] or any(
        p["index_sha256"] != hashes[p["name"]] for p in predictions
    ):
        raise ValueError("请求或原始索引已变更")
    refs = ARCHIVE / "targets.json"
    if digest(refs) != read(ARCHIVE / "summary.json")["targets_sha256"]:
        raise ValueError("参考区间与原实验不一致")
    targets = read(refs)
    groups = {kind: summarize([x for x in predictions if x["kind"] == kind], targets)
              for kind in sorted({x["kind"] for x in predictions})}
    save(ARCHIVE / "silent-retrieval.json", dict(
        protocol="retrieval_only_vlm_no_asr_no_render", requests_sha256=digest(REQUESTS),
        targets_sha256=digest(refs), predictions=predictions, groups=groups))
    print(groups)


if __name__ == "__main__":
    main()
