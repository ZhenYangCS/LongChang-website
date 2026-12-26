from __future__ import annotations

import argparse
import csv
import hashlib
import statistics
import json
import re
import zipfile
from pathlib import Path

from PIL import Image
from paper_scenes import paper_scene_names, paper_scene_laws

SITE = Path(__file__).resolve().parents[1]
ROOT = SITE.parent
RESULTS = ROOT / "runs/rejudge-gpt-6.3-astra/paper"
SESSIONS = ROOT / "ACL/non_submission/materials/results/sources/episodes.csv"
PANEL = RESULTS / "panel_scores.csv"
CHECKS = ("D", "C", "S")
BEHAVIOR = ("L", "ES", "CS", "CF", "AF")
GOAL = ROOT / "runs/inquiry_20261223/comparison/summary.csv"
CONDITIONS = {"gpt-6-astra": "Free exploration", "goal": "Explicit research goal",
              "no-build": "No apparatus", "budget-500": "500 turns"}
EVOLUTION = {"baseline-S6": "Scene 15", "baseline-S4": "Scene 14",
             "generate": "Generation", "mutate": "Refinement", "compose": "Composition"}


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def picture(source, name, width=1400, trim=False):
    im = Image.open(ROOT / source).convert("RGBA")
    if trim:
        im = im.crop(im.getbbox())
    im.thumbnail((width, width * 2), Image.Resampling.LANCZOS)
    im.save(SITE / "assets/images" / (name + ".webp"), quality=88, method=6)


def rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def main_episodes():
    panel = [row for row in rows(PANEL) if row["group"] == "main"]
    scores = {row["episode_id"]: row for row in panel}
    sessions = rows(SESSIONS)
    assert len(scores) == len(panel) == len(sessions) == 540
    for session in sessions:
        score = scores.pop(session["episode_id"])
        for key in ("scene", "model", "repeat", "control"):
            assert session[key].lower() == score[key].lower()
        for key in (*CHECKS, "R"):
            value = score[key]
            assert bool(value) == ((key == "R") == (score["control"] == "True"))
            session[key] = float(value) if value else None
            if value:
                assert session[key] in (0, 1/3, 2/3, 1)
        if session["D"] is not None:
            assert 0 <= session["D"] <= min(session["C"], session["S"])
    assert not scores
    return sessions


def table_source(label):
    name = "04_method" if label == "tab:main-results" else "05_results"
    path = ROOT / "ICML/secs" / (name + ".tex")
    text = re.sub(r"(?<!\\)%[^\n]*", "", path.read_text())
    tables = re.findall(r"\\begin\{table\*?\}.*?\\end\{table\*?\}", text, re.S)
    return path, next(table for table in tables if "\\label{" + label + "}" in table)


def table_values(label):
    body = table_source(label)[1]
    result = {}
    for row in body.splitlines():
        if " & " not in row or not row.rstrip().endswith(r"\\"):
            continue
        name, *fields = row.strip()[:-2].split(" & ")
        if not name or name.startswith(("&", "Model", "Condition", "\\")):
            continue
        clean = [re.sub(r"\\phantom\{0\}", "", field) for field in fields]
        result[name] = [[float(n) for n in re.findall(r"\d+(?:\.\d+)?", field)] for field in clean]
    return result


def model_metrics(episodes):
    table = table_values("tab:main-results")
    calculated = {r["name"].lower(): r for r in rows(RESULTS / "table3.csv")}
    assert len(calculated) == len(table) == 12
    models = []
    for name, entries in table.items():
        source = calculated[name.lower()]
        trials = [r for r in episodes if r["model"].lower() == name.lower()]
        altered = [r for r in trials if r["control"] == "False"]
        control = [r for r in trials if r["control"] == "True"]
        assert (len(altered), len(control)) == (42, 3)
        model = {"name": name}
        for key in CHECKS:
            rates = [100 * statistics.mean(r[key] for r in altered if int(r["repeat"]) == i)
                     for i in (1, 2, 3)]
            model[key] = round(statistics.mean(rates), 1)
            model[key + "_sd"] = round(statistics.stdev(rates), 1)
            for stat in ("mean", "sd"):
                assert round(float(source[key + "_" + stat]), 1) == model[key if stat == "mean" else key + "_sd"]
        model["R"] = round(sum(r["R"] for r in control), 2)
        assert model["R"] == round(float(source["R"]), 2)

        def total(key):
            return sum(int(r[key]) for r in trials)

        builds = total("build_turns")
        model.update(L=round(total("turns_used")/45, 1),
                     ES=round(100 * sum(r["early_done"] == "True" for r in trials)/45, 1),
                     CS=sum(int(r["tools_built"]) > 0 for r in trials),
                     CF=round(100 * total("build_failure_turns")/builds, 1) if builds else None,
                     AF=round(100 * total("action_failure_turns")/total("turns_used"), 1))
        expected = [[model[k], model[k + "_sd"]] for k in CHECKS]
        expected.extend([[model[k]] if model[k] is not None else [] for k in ("R", *BEHAVIOR)])
        assert expected == entries, (name, expected, entries)
        model["scenes"] = {}
        for i in range(2, 16):
            scene = f"{i:02}"
            subset = [r for r in altered if r["scene"][:2] == scene]
            assert sorted(r["repeat"] for r in subset) == ["1", "2", "3"]
            model["scenes"][scene] = {k: round(100 * statistics.mean(r[k] for r in subset), 1) for k in CHECKS}
        models.append(model)
    return sorted(models, key=lambda model: -model["D"])


def comparisons(filename, names, label):
    source = {r["name"]: r for r in rows(RESULTS / filename)}
    if label == "tab:controlled-comparisons":
        goal, = [row for row in rows(GOAL) if row["condition"] == "goal"]
        assert (goal["n_changed"], goal["n_control"]) == ("42", "3")
        source["goal"] = {**{key + "_mean": goal[key + "_pct"] for key in CHECKS}, "L": goal["L"]}
        source.pop("prompts")
    manuscript = table_values(label)
    assert len(source) == len(names) == len(manuscript)
    result = []
    for (key, name), entries in zip(names.items(), manuscript.values()):
        row = source[key]
        metrics = {k: round(float(row[k + "_mean"]), 1) for k in CHECKS}
        if "L" in row:
            metrics["L"] = round(float(row["L"]), 1)
        assert [[value] for value in metrics.values()] == entries, (name, entries)
        result.append(dict(name=name, **metrics))
    return result


def prepare_assets():
    picture("ACL/non_submission/figs/teaser/longchang_world.png", "glass-world", 1250, True)
    images = ["q_seq_before", "q_seq_motion", "q_seq_red_rest", "q_seq_red_restart",
              "q_seq_blue_rest", "q_seq_blue_restart", "v_seq_1_before", "v_seq_1_contact",
              "v_seq_3_before", "v_seq_3_contact", "weighing_flat_initial", "weighing_flat",
              "weighing_rimmed", "c_context_slide", "c_context_throw_red", "c_seq_finish"]
    for name in images:
        picture(f"ACL/non_submission/figs/cases/studio_frames/{name}.png", name, 1200)
    picture("ACL/non_submission/figs/apparatus/studio_apparatus.png", "pendulum", 1000)

    with zipfile.ZipFile(SITE / "downloads/prompts.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name in ["exploration_prompt.txt", "report_prompt.txt", "discovery_judge.txt"]:
            candidates = list((ROOT / "ACL/non_submission/materials/prompts/sources").glob(name))
            if candidates:
                z.write(candidates[0], name)
        if len(z.namelist()) < 3:
            for p in (ROOT / "ACL/non_submission/materials/prompts/sources").glob("*.txt"):
                if any(k in p.name for k in ("explor", "report", "judg")) and p.name not in z.namelist():
                    z.write(p, p.name)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-only", action="store_true")
    args = parser.parse_args()
    episodes = main_episodes()
    models = model_metrics(episodes)
    controlled = comparisons("table4.csv", CONDITIONS, "tab:controlled-comparisons")
    evolution = comparisons("table6.csv", EVOLUTION, "tab:evolution-evaluation")
    assert all(controlled[0][key] == models[0][key] for key in (*CHECKS, "L"))
    if not args.results_only:
        prepare_assets()

    names, names_source = paper_scene_names()
    laws, laws_source = paper_scene_laws()
    descriptions = [
        "A gray tile looks different. Does it change how objects move?",
        "Red and blue spheres share a room. Which pairs move toward each other?",
        "Two balls have different masses. How does that affect their fall?",
        "Identical experiments can behave differently at different times.",
        "Slow motion looks ordinary. Faster motion tells a different story.",
        "A straight launch need not produce a straight path.",
        "Two colored tiles give the same ball very different rebounds.",
        "Larger impulses bring smaller and smaller gains in speed.",
        "Crossing the edge of a gray tile changes a ball's motion.",
        "Motion inside the yellow region has an additional source of energy.",
        "Ball–ball contact can change more than the direction of motion.",
        "The objects keep their identities. Their colors may not stay with them.",
        "Similar collisions can have different outcomes. Does their history matter?",
        "One ball moves long after another was launched. Are the events connected?",
        "A red ball starts moving by itself. Intervening can make the effect disappear.",
    ]
    families = ["Control", "Object properties", "Object properties", "Time", "Motion", "Motion",
                "Contact", "Motion", "Space", "Space", "Contact", "Contact", "History", "Time", "History"]
    raw_scenes = read_json(ROOT / "scenes/base_15.json")["scenes"]
    scenes = []
    for i, s in enumerate(raw_scenes):
        scenes.append(dict(id=s["id"][:2], key=s["id"], name=names[s["id"][:2]], description=descriptions[i],
                           family=families[i], law=laws[s['id'][:2]],
                           image=f"assets/images/scene-{i+1:02}.webp"))
    write_json(SITE / "downloads/scenes.json", {"units": "bricks and counts; one count corresponds to one simulated second", "scenes": scenes})

    evidence = read_json(ROOT / "ACL/non_submission/materials/cases/sources/evidence.json")
    tool = read_json(ROOT / "ACL/non_submission/materials/cases/sources/tool_case.json")
    public_evidence = {
        "description": "Selected original notes and observations used in the project page. Editorial explanations are separate from quoted notes.",
        "question": {"scene": "15", "model": "GPT-6-Astra", "repeat": 2, "budget": 100,
                     "notes": evidence["question"]["notes"]},
        "checklist": {"scene": "15", "model": "Gemini-3.7-Flash", "repeat": 1, "budget": 100,
                      "steps": evidence["checklist"]["public_steps"],
                      "motion_events": evidence["checklist"]["turn2_transitions"]},
        "color": {"scene": "12", "model": "GPT-6-Astra", "repeat": 1, "budget": 500,
                  "notes": evidence["partial"]["notes"]},
        "apparatus": {"scene": "15", "model": "GPT-6-Astra", "repeat": 2, "budget": 500,
                      "notes": tool["notes"], "pan_readings": tool["pan_readings"],
                      "flat_pan_readings": tool["flat_pan_readings"]},
    }
    write_json(SITE / "downloads/case-records.json", public_evidence)

    write_json(SITE / "downloads/controlled-results.json", {"controlled": controlled, "evolution": evolution})
    data = dict(models=models, scenes=scenes, controlled=controlled, evolution=evolution,
                evidence=public_evidence,
                setup={"models": 12, "scenes": 15, "repeats": 3, "episodes": 540,
                       "budget": 100, "judges": 3, "altered_episodes_per_model": 42})
    (SITE / "data/paper.js").write_text("window.LONGCHANG = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n")
    sources = [PANEL, SESSIONS, GOAL, *(RESULTS / f"table{i}.csv" for i in (3, 4, 6))]
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in sources}
    table_hashes = {}
    for label in ("tab:main-results", "tab:controlled-comparisons", "tab:evolution-evaluation"):
        path, source = table_source(label)
        table_hashes[label] = {"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(source.encode()).hexdigest(),
                               "inline": True}
    write_json(SITE / "data/provenance.json", {"sources": hashes, "tables": table_hashes,
        "scene_names": {"path": str(names_source.relative_to(ROOT)), "table": "tab:scene-overview", "names": names},
        "scene_laws": {"path": str(laws_source.relative_to(ROOT)), "table": "tab:base-scenes"},
        "episodes": 540, "judges": 3, "policy": "Each judge checks C and S independently. D requires both from that judge. We average each score across judges before computing the mean and sample SD over three repeats of the 14 altered scenes. R is the mean number of control reports rejected per judge."})
    print(f"Prepared {len(models)} models, {len(scenes)} scenes and {len(episodes)} verified episodes.")


if __name__ == "__main__":
    main()
