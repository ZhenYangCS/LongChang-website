"""Recompute the paper's discovery results from the published decisions offline."""
import json
from collections import Counter
from pathlib import Path
from statistics import correlation, mean, stdev

ROOT = Path(__file__).resolve().parent
JUDGES = ("gpt-6.3-astra", "deepseek-flash", "gemini-3.7-flash")
BASE = "GPT-6-Astra"


def load(filename):
    return json.loads((ROOT / filename).read_text(encoding="utf-8"))


def require(test, message):
    if not test:
        raise ValueError(message)


def votes():
    reports = {}
    for judge in JUDGES:
        data = load(judge + ".json")
        require(data["judge"].lower() == judge and len(data["records"]) == 690, judge)
        seen = set()
        for row in data["records"]:
            key = row["episode_id"]
            require(key not in seen, "Duplicate record " + key)
            seen.add(key)
            info = {k: row[k] for k in ("group", "scene", "model", "repeat", "control",
                                       "budget", "turns", "request_sha256")}
            if key not in reports:
                reports[key] = {"info": info, "id": key, "scores": []}
            require(info == reports[key]["info"], "Judges evaluated different inputs " + key)
            result = row["judgement"]
            c, s = result["correct"], result["supported"]
            require(type(c) is bool and result["reason"].strip(), key)
            if row["control"]:
                require(s is None, key)
                score = {"R": int(not c)}
            else:
                require(type(s) is bool, key)
                score = {"C": int(c), "S": int(s), "D": int(c and s)}
            require(score == row["scores"], "Decision mismatch " + key)
            reports[key]["scores"].append(score)
    require(len(reports) == 690 and all(len(r["scores"]) == 3 for r in reports.values()),
            "Incomplete judge panel")
    return [{**r["info"], "id": r["id"], "scores": r["scores"]} for r in reports.values()]


def total(report, field):
    return sum(v[field] for v in report["scores"])


def panel_metrics(records):
    changed = [r for r in records if not r["control"]]
    rates = {}
    for field in "DCS":
        by_repeat = [100 * mean(total(r, field) for r in changed if r["repeat"] == n) / 3
                     for n in range(1, 4)]
        rates[field] = round(mean(by_repeat), 1)
        rates[field + "_sd"] = round(stdev(by_repeat), 1)
    rates["L"] = round(mean(r["turns"] for r in records), 1)
    rates["R"] = round(sum(total(r, "R") for r in records if r["control"]) / 3, 2)
    return rates


def check_models(main, study):
    activities = study["activity"]
    for model in study["models"]:
        group = [r for r in main if r["model"] == model["name"]]
        require(len(group) == 45 and sum(r["control"] for r in group) == 3, model["name"])
        require(len({(r["scene"], r["repeat"]) for r in group}) == 45, model["name"])
        rates = panel_metrics(group)
        events = [activities[r["id"]] for r in group]
        turns = sum(r["turns"] for r in group)
        builds = sum(x["build_turns"] for x in events)
        rates.update(
            ES=round(100 * mean(e["early_done"] for e in events), 1),
            CS=sum(e["tools_built"] > 0 for e in events),
            CF=round(100 * sum(e["build_failure_turns"] for e in events) / builds, 1) if builds else None,
            AF=round(100 * sum(e["action_failure_turns"] for e in events) / turns, 1),
        )
        for key, value in rates.items():
            require(value == model[key], model["name"] + " " + key)
        for scene, target in model["scenes"].items():
            subset = [r for r in group if r["scene"].startswith(scene + "_")]
            actual = {key: round(100 * sum(total(r, key) for r in subset) / 9, 1) for key in "DCS"}
            require(len(subset) == 3 and target == actual, model["name"] + " scene " + scene)
        print(f'{model["name"]:18}  D {rates["D"]:4.1f}%  C {rates["C"]:4.1f}%  S {rates["S"]:5.1f}%')


def scene_interval(free, goal):
    """Count the paired bootstrap distribution by convolution over the 14 scenes."""
    def counts(rows):
        return Counter({s: sum(total(r, "D") for r in rows if r["scene"] == s)
                        for s in {r["scene"] for r in rows if not r["control"]}})
    a, b = counts(free), counts(goal)
    require(len(a) == len(b) == 14 and a.keys() == b.keys(), "Unpaired scenes")
    diffs = [b[s] - a[s] for s in a]
    draws = Counter({0: 1})
    for _ in diffs:
        next_draws = Counter()
        for value, frequency in draws.items():
            for delta in diffs:
                next_draws[value + delta] += frequency
        draws = next_draws

    def quantile(numerator):
        cumulative = 0
        for value, count in sorted(draws.items()):
            cumulative += count
            if 40 * cumulative >= numerator * 14**14:
                return 100 * value / 126

    print(f'Gain {100*sum(diffs)/126:.1f} pp, central 95% [{quantile(1):.1f}, {quantile(39):.1f}]')


def ranks(values):
    return [1 + sum(w > v for w in values) + (values.count(v) - 1) / 2 for v in values]


def robustness(main, study):
    altered = [r for r in main if not r["control"]]
    flagged = study["execution_checks"]
    require(set(flagged) <= {r["id"] for r in altered}, "Unexpected execution check")
    n = len(altered)
    counts = Counter(total(r, "D") for r in altered)
    unanimous = counts[0] + counts[3]
    observed = (n + 2 * unanimous) / (3 * n)
    p = sum(k * v for k, v in counts.items()) / (3 * n)
    expected = p**2 + (1 - p)**2
    print(f'Unanimous {unanimous}/{n}, pairwise {observed:.1%}, '
          f'Fleiss kappa {(observed-expected)/(1-expected):.3f}')
    print(f'Execution check: {len(flagged)} reports, {sum(map(len,flagged.values()))} turns')
    rules = [
        ("Three judges", lambda v, key: sum(v), 3),
        *((f"Omit {judge}", lambda v, key, j=i: sum(v)-v[j], 2) for i, judge in enumerate(JUDGES)),
        ("First judge only", lambda v, key: v[0], 1),
        ("Majority", lambda v, key: int(sum(v) >= 2), 1),
        ("Execution check", lambda v, key: 0 if key in flagged else sum(v), 3),
    ]
    for i, (label, score, judges) in enumerate(rules):
        results = Counter({m["name"]: 0 for m in study["models"]})
        for row in altered:
            results[row["model"]] += score([v["D"] for v in row["scores"]], row["id"])
        ranking = ranks(list(results.values()))
        if i == 0:
            original = ranking
        first, second = results.most_common(2)
        successes = sum(results.values())
        print(f'{label:24} {successes:3}/{judges*n:<4} {successes/(judges*n):6.2%}   '
              f'{first[0]} {first[1]/(42*judges):.1%}, next {second[1]/(42*judges):.1%}, '
              f'rho {correlation(original, ranking):.3f}')


def main():
    rows = votes()
    study = load("study.json")
    groups = {key: [r for r in rows if r["group"] == key] for key in {r["group"] for r in rows}}
    sizes = {"main": 540, "goal": 45, "no-build": 45, "budget-500": 45,
             "baseline-S6": 3, "baseline-S4": 3, "generate": 3, "mutate": 3, "compose": 3}
    require({k: len(v) for k, v in groups.items()} == sizes, "Unexpected condition sizes")
    require(set(study["activity"]) == {r["id"] for r in rows}, "Mismatched report IDs")
    check_models(groups["main"], study)
    groups["free"] = [r for r in groups["main"] if r["model"] == BASE]
    for key, row in zip(["free", "goal", "no-build", "budget-500", "baseline-S6", "baseline-S4",
                         "generate", "mutate", "compose"], study["controlled"] + study["evolution"], strict=True):
        result = panel_metrics(groups[key])
        for metric in (set(row) - {"name"}):
            require(row[metric] == result[metric], f"{key} {metric}")
        print(f'{row["name"]:24} D {result["D"]:.1f}%')
    scene_interval(groups["free"], groups["goal"])
    robustness(groups["main"], study)
    print(f'Checked {len(rows)} reports and {len(rows)*3:,} judgments.')


if __name__ == "__main__":
    main()
