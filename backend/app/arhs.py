"""Automated Reef Health Score (Module 5, FR6.2/6.3, FR7.6).

    ARHS_single = 100 × (w1·C + w2·H + w3·A)            three-weight formula
    ARHS_paired = 100 × (w1·C + w2·H + w3·A + w4·R)     four-weight formula (on T2 + change)

All components are in [0, 1], higher = healthier. They are computed on the reef floor only
(benthos = every class except "others": water, fish, divers, background), so a photo with a lot
of open water is not penalised for it.

    C  coral cover    = min(live coral share of benthos / CORAL_REFERENCE, 1)
    H  healthy coral  = live / (live + bleached + dead) - bleached AND dead coral lower it
                        (0 if there is no coral at all)
    A  low algae      = 1 − algae share of benthos
    R  change         = (1 + signed_change) / 2, signed_change in [−1, 1] from change detection:
                        (recovered + new growth − degraded) ÷ (coral at T1 + new growth),
                        so −1 = all coral at T1 degraded, +1 = all of it recovered / grew.
                        (The displayed Change Rate % of FR7.4 has no direction, so it cannot be
                        used directly: recovery would lower the score.)

Category: Healthy 70–100, Moderate 40–69, Critical 0–39, decided on the whole-number score
that is displayed, so label and number always agree.

!! The weights and CORAL_REFERENCE are PROVISIONAL (version below). They are to be confirmed by
the ARHS owner and calibrated against expert ratings (PER-13) + sensitivity analysis (PER-14).
Every stored record keeps its version, weights and inputs, so old scores stay explainable.
"""

from dataclasses import dataclass

VERSION = "arhs-0.1-provisional"
CORAL_REFERENCE = 0.5  # live-coral share of the reef floor that already counts as fully healthy
MIN_BENTHIC_SHARE = 0.05  # below this, too little reef is visible to score the image

WEIGHTS_SINGLE = {"coral_cover": 0.5, "healthy_coral": 0.3, "low_algae": 0.2}
WEIGHTS_PAIRED = {"coral_cover": 0.4, "healthy_coral": 0.25, "low_algae": 0.15, "change": 0.2}

BENTHIC = ("live_coral", "bleached_coral", "dead_coral", "algae", "substrate")
CORAL = ("live_coral", "bleached_coral", "dead_coral")


class NotEnoughReef(ValueError):
    """The image shows too little reef floor for a meaningful score."""


@dataclass
class ArhsResult:
    score: float  # 0-100, unrounded (rounded for display)
    category: str  # healthy | moderate | critical
    details: dict  # version, weights, components, indicators - stored for transparency


def category(score: float) -> str:
    s = round(score)
    return "healthy" if s >= 70 else "moderate" if s >= 40 else "critical"


def indicators(coverage: dict[str, float]) -> dict[str, float]:
    """Decision features from class coverage percentages (also used by suggestions, Module 9)."""
    total = sum(coverage.values()) or 1.0
    benthic = sum(coverage.get(k, 0.0) for k in BENTHIC)
    coral = sum(coverage.get(k, 0.0) for k in CORAL)
    return {
        "benthic_share": benthic / total,
        "live_share_of_benthos": coverage.get("live_coral", 0.0) / benthic if benthic else 0.0,
        "bleached_share_of_coral": coverage.get("bleached_coral", 0.0) / coral if coral else 0.0,
        "dead_share_of_coral": coverage.get("dead_coral", 0.0) / coral if coral else 0.0,
        "live_share_of_coral": coverage.get("live_coral", 0.0) / coral if coral else 0.0,
        "algae_share_of_benthos": coverage.get("algae", 0.0) / benthic if benthic else 0.0,
        "coral_share_of_benthos": coral / benthic if benthic else 0.0,
    }


def components(coverage: dict[str, float]) -> tuple[dict[str, float], dict[str, float]]:
    ind = indicators(coverage)
    if ind["benthic_share"] < MIN_BENTHIC_SHARE:
        raise NotEnoughReef(
            "Too little reef is visible in this image to calculate a health score. "
            "Please upload an image that shows more of the reef."
        )
    comp = {
        "coral_cover": min(ind["live_share_of_benthos"] / CORAL_REFERENCE, 1.0),
        "healthy_coral": ind["live_share_of_coral"],
        "low_algae": 1 - ind["algae_share_of_benthos"],
    }
    return comp, ind


def _combine(comp: dict, weights: dict, ind: dict, formula: str) -> ArhsResult:
    score = 100 * sum(weights[k] * comp[k] for k in weights)
    score = min(max(score, 0.0), 100.0)
    r4 = lambda d: {k: round(v, 4) for k, v in d.items()}  # noqa: E731
    return ArhsResult(
        score=round(score, 2),
        category=category(score),
        details={
            "version": VERSION,
            "formula": formula,
            "weights": weights,
            "components": r4(comp),
            "indicators": r4(ind),
            "coral_reference": CORAL_REFERENCE,
        },
    )


def score_single(coverage: dict[str, float]) -> ArhsResult:
    comp, ind = components(coverage)
    return _combine(comp, WEIGHTS_SINGLE, ind, "single (3 weights)")


def score_paired(coverage_t2: dict[str, float], signed_change: float) -> ArhsResult:
    """Coverage of the aligned T2 + signed change in [-1, 1] (change_stats()["arhs_change"])."""
    comp, ind = components(coverage_t2)
    comp["change"] = (1 + max(-1.0, min(1.0, signed_change))) / 2
    ind["signed_change"] = signed_change
    return _combine(comp, WEIGHTS_PAIRED, ind, "paired (4 weights)")
