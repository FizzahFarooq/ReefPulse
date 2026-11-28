"""Generate the class mapping files (source class id -> ReefPulse class key):
ml/src/reefpulse_ml/mappings/coralscapes_v{1,2}.json

The grouping decisions live here so they can be reviewed in one place. Re-run after editing:
    python ml/scripts/make_mappings.py
Every source class must be assigned exactly once, or the script fails.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ---- Coralscapes V1 (39 classes) -------------------------------------------------------------
V1_LABELS = {
    1: "seagrass", 2: "trash", 3: "other coral dead", 4: "other coral bleached", 5: "sand",
    6: "other coral alive", 7: "human", 8: "transect tools", 9: "fish",
    10: "algae covered substrate", 11: "other animal", 12: "unknown hard substrate",
    13: "background", 14: "dark", 15: "transect line", 16: "massive/meandering bleached",
    17: "massive/meandering alive", 18: "rubble", 19: "branching bleached", 20: "branching dead",
    21: "millepora", 22: "branching alive", 23: "massive/meandering dead", 24: "clam",
    25: "acropora alive", 26: "sea cucumber", 27: "turbinaria", 28: "table acropora alive",
    29: "sponge", 30: "anemone", 31: "pocillopora alive", 32: "table acropora dead",
    33: "meandering bleached", 34: "stylophora alive", 35: "sea urchin", 36: "meandering alive",
    37: "meandering dead", 38: "crown of thorn", 39: "dead clam",
}  # fmt: skip
V1_GROUPS = {
    # millepora (fire coral) is a hydrozoan, but it is a live reef-building calcifier -> live coral
    "live_coral": [6, 17, 21, 22, 25, 27, 28, 31, 34, 36],
    "bleached_coral": [4, 16, 19, 33],
    "dead_coral": [3, 20, 23, 32, 37],
    # dead coral overgrown by algae is annotated as "algae covered substrate" in Coralscapes
    "algae": [10],
    "substrate": [5, 12, 18],
    # seagrass is a plant, not algae; background/dark/water are "others" (not ignored) because the
    # model must still label every pixel of an uploaded image
    "others": [1, 2, 7, 8, 9, 11, 13, 14, 15, 24, 26, 29, 30, 35, 38, 39],
}

# ---- CoralscapesV2 (95 classes) --------------------------------------------------------------
V2_GROUPS = {
    "live_coral": [2, 15, 18, 21, 26, 29, 33, 35, 41, 42, 45, 48, 51, 54, 56, 59, 62, 65, 73, 76,
                   79, 82, 85, 91, 95],
    "bleached_coral": [3, 16, 19, 27, 30, 36, 43, 46, 49, 52, 57, 60, 63, 66, 74, 77, 80, 83, 86],
    "dead_coral": [4, 17, 20, 28, 31, 34, 37, 44, 47, 50, 53, 58, 61, 64, 67, 75, 81, 84, 87, 92],
    "algae": [5, 6, 7, 8, 9, 10, 11, 12],
    "substrate": [38, 68, 69],
    "others": [1, 13, 14, 22, 23, 24, 25, 32, 39, 40, 55, 70, 71, 72, 78, 88, 89, 90, 93, 94],
}  # fmt: skip
V2_NUM_CLASSES = 95


def build(groups, source_ids, name, labels=None):
    mapping = {}
    for key, ids in groups.items():
        for i in ids:
            if i in mapping:
                raise ValueError(f"{name}: class {i} assigned twice ({mapping[i]}, {key})")
            mapping[i] = key
    missing = set(source_ids) - set(mapping)
    extra = set(mapping) - set(source_ids)
    if missing or extra:
        raise ValueError(f"{name}: missing {sorted(missing)}, unknown {sorted(extra)}")
    out = {
        "dataset": name,
        "unlabelled_source_id": 0,
        "mapping": {str(i): mapping[i] for i in sorted(mapping)},
    }
    if labels:
        out["source_labels"] = {str(i): labels[i] for i in sorted(labels)}
    return out


def main():
    out_dir = ROOT / "src" / "reefpulse_ml" / "mappings"
    out_dir.mkdir(parents=True, exist_ok=True)
    v1 = build(V1_GROUPS, V1_LABELS.keys(), "coralscapes_v1", V1_LABELS)
    v2 = build(V2_GROUPS, range(1, V2_NUM_CLASSES + 1), "coralscapes_v2")
    for data in (v1, v2):
        path = out_dir / f"{data['dataset']}.json"
        path.write_text(json.dumps(data, indent=2) + "\n")
        print(f"wrote {path.relative_to(ROOT)} ({len(data['mapping'])} source classes)")


if __name__ == "__main__":
    main()
