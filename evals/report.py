"""Read saved eval results: a summary per version of the skill, and a comparison of two versions."""
import json
import sys
from pathlib import Path
from statistics import mean, median

FEW = 3


def load(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        sys.exit(f"✗ cannot read results from {path}: {e}")


def middle(rows, key):
    values = [r[key] for r in rows if r.get(key) is not None]
    return median(values) if values else None


def show(value, unit=""):
    if value is None:
        return "-"
    return f"{value / 1000:.0f}k" if unit == "k" else f"{value:.1f}"


def ok(rows):
    return f"{sum(r['ok'] for r in rows)}/{len(rows)}"


def summary(rows, now):
    cases = sorted({r["case"] for r in rows})
    versions = list(dict.fromkeys(r["skill"] for r in rows if r["skill"] != "none"))
    print(f"{'version':<10}" + "".join(f"{c:>15}" for c in cases) + f"{'all ok':>9}{'escaped':>9}{'min':>7}{'tokens':>8}")
    for v in [*versions, *(["none"] if any(r["skill"] == "none" for r in rows) else [])]:
        mine = [r for r in rows if r["skill"] == v]
        cells = "".join(f"{ok([r for r in mine if r['case'] == c]) if any(r['case'] == c for r in mine) else '·':>15}" for c in cases)
        label = "plain" if v == "none" else v
        print(f"{label:<10}{cells}{ok(mine):>9}{sum(r['escaped'] or 0 for r in mine):>9}{show(middle(mine, 'minutes')):>7}{show(middle(mine, 'output_tokens'), 'k'):>8}"
              + ("  <- this folder" if v == now else ""))
    print("\nok = finished, and the hidden checks, its own lint and tests found nothing. escaped = problems left in work it called done.\n"
          "min and tokens are the middle value of all runs. plain = the same task for one agent without the skill.")
    if now not in versions:
        print(f"The version in this folder ({now}) has no runs yet: implement eval run")


def compare(rows, old, new, now):
    """Print how `new` does against `old`, case by case. True when no case got worse and none is missing."""
    ids = {"now": now, "plain": "none"}
    a, b = ([r for r in rows if r["skill"] == ids.get(v, v)] for v in (old, new))
    for name, found in ((old, a), (new, b)):
        if not found:
            sys.exit(f"✗ no results for {name}{f' ({now})' if name == 'now' else ''}. Known: {', '.join(dict.fromkeys(r['skill'] for r in rows))}")
    print(f"{'case':<15}{'ok':>12}{'escaped':>14}{'min':>14}{'tokens':>14}")
    worse, missing, few = [], [], False
    for case in sorted({r["case"] for r in a}):
        x, y = ([r for r in side if r["case"] == case] for side in (a, b))
        if not y:
            missing.append(case)
            continue
        few = few or min(len(x), len(y)) < FEW
        rate = [mean(r["ok"] for r in side) for side in (x, y)]
        leaks = [mean(r["escaped"] or 0 for r in side) for side in (x, y)]
        bad = rate[1] < rate[0] or leaks[1] > leaks[0]
        if bad:
            worse.append(case)
        cells = [f"{ok(x)} > {ok(y)}", f"{leaks[0]:.1f} > {leaks[1]:.1f}", *(f"{show(middle(x, k), u)} > {show(middle(y, k), u)}" for k, u in (("minutes", ""), ("output_tokens", "k")))]
        print(f"{case:<15}{cells[0]:>12}{cells[1]:>14}{cells[2]:>14}{cells[3]:>14}  {'WORSE' if bad else 'better' if rate[1] > rate[0] or leaks[1] < leaks[0] else 'same'}")
    if missing:
        print(f"Not run with {new}: {', '.join(missing)}")
    if few:
        print(f"Some cases have fewer than {FEW} runs on a side. Models vary from run to run, so read this as a hint: implement eval run --runs {FEW}")
    return not worse and not missing
