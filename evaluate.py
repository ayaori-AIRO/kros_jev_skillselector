"""Score the fixed door policy baseline or a user-supplied JEV callable."""
import argparse
import csv
import importlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ACTIONS = ("open_door", "detour", "inspect")


def color_baseline(image):
    r, g, b = np.asarray(image.convert("RGB"), dtype=float).transpose(2, 0, 1)
    green = ((g > 1.45*r) & (g > 1.45*b)).sum() >= 40
    red = ((r > 1.8*g) & (r > 1.8*b)).sum() >= 40
    if green != red:
        return "open_door" if green else "detour"
    return "inspect"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", type=Path)
    parser.add_argument("--jev", help="Python module:function taking a SAM observation dict")
    parser.add_argument("--observations", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if bool(args.jev) != bool(args.observations):
        parser.error("--jev and --observations must be supplied together")
    decide = None
    if args.jev:
        module, func = args.jev.split(":")
        decide = getattr(importlib.import_module(module), func)
    with (args.cases/"labels.csv").open() as f:
        rows = list(csv.DictReader(f))
    counts = Counter()
    results = []
    for row in rows:
        if decide:
            observation = json.loads((args.observations/(Path(row["image"]).stem+".json")).read_text())
            predicted = decide(observation)
        else:
            with Image.open(args.cases/row["image"]) as image:
                predicted = color_baseline(image)
        if predicted not in ACTIONS:
            raise ValueError(f"Unknown action {predicted!r}")
        counts[row["expected"], predicted] += 1
        results.append(dict(row, predicted=predicted))
    with args.out.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=("image","layout","expected","predicted"))
        writer.writeheader()
        writer.writerows(results)
    print("expected/predicted", *ACTIONS)
    for expected in ACTIONS:
        print(expected, *[counts[expected,a] for a in ACTIONS])
    print("correct/total", sum(counts[a,a] for a in ACTIONS), "/", len(rows))


if __name__ == "__main__":
    main()
