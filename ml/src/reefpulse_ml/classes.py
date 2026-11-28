"""The six ReefPulse classes (CON-8). Single source of truth for ids, names and colours.

Colours must be identical on every screen, overlay, chart and report (UI-4, USE-11), so the
frontend and the report generator should read them from here (or from an export of this file).
"""

IGNORE_INDEX = 255  # unlabelled pixels in the ground truth; skipped by the loss and metrics

CLASSES = [
    # id, key, display name, RGB colour
    (0, "live_coral", "Live coral", (46, 204, 113)),
    (1, "bleached_coral", "Bleached coral", (236, 240, 241)),
    (2, "dead_coral", "Dead coral", (141, 85, 36)),
    (3, "algae", "Algae", (128, 142, 27)),
    (4, "substrate", "Substrate", (194, 178, 128)),
    (5, "others", "Others", (52, 73, 94)),
]

NUM_CLASSES = len(CLASSES)
CLASS_KEYS = [c[1] for c in CLASSES]
CLASS_NAMES = [c[2] for c in CLASSES]
CLASS_COLORS = [c[3] for c in CLASSES]
KEY_TO_ID = {c[1]: c[0] for c in CLASSES}
