"""Module 5: ARHS formula + its integration in the pipeline and API (FR6.2, FR6.3, FR6.6)."""

import io
import uuid
from datetime import date

import pytest
from conftest import login, register
from PIL import Image as PILImage
from test_analyses import upload_pair, upload_single

from app import arhs
from app.extensions import db
from app.models import Analysis, ArhsRecord, HealthCategory, ImageRole, JobStatus
from app.pipeline.run import run_analysis


def cov(live=0.0, bleached=0.0, dead=0.0, algae=0.0, substrate=0.0, others=0.0):
    return {"live_coral": live, "bleached_coral": bleached, "dead_coral": dead,
            "algae": algae, "substrate": substrate, "others": others}  # fmt: skip


# --- formula -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("score", "expected"),
    [(100, "healthy"), (70, "healthy"), (69.5, "healthy"), (69.4, "moderate"), (40, "moderate"),
     (39.4, "critical"), (0, "critical")],
)  # fmt: skip
def test_category_thresholds_use_the_displayed_whole_number(score, expected):
    assert arhs.category(score) == expected


def test_weights_sum_to_one():
    assert sum(arhs.WEIGHTS_SINGLE.values()) == pytest.approx(1)
    assert sum(arhs.WEIGHTS_PAIRED.values()) == pytest.approx(1)


def test_healthy_reef():
    r = arhs.score_single(cov(live=45, bleached=2, substrate=33, algae=5, others=15))
    assert r.category == "healthy"
    assert r.score > 85


def test_bleached_reef_is_worse_than_the_same_reef_healthy():
    healthy = arhs.score_single(cov(live=40, substrate=40, others=20)).score
    bleached = arhs.score_single(cov(live=10, bleached=30, substrate=40, others=20)).score
    assert bleached < healthy - 30


def test_dead_coral_lowers_the_score():
    alive = arhs.score_single(cov(live=30, substrate=50, others=20)).score
    dead = arhs.score_single(cov(live=10, dead=20, substrate=50, others=20)).score
    assert dead < alive - 30


def test_degraded_reef_is_critical():
    r = arhs.score_single(cov(live=3, dead=30, algae=45, substrate=12, others=10))
    assert r.category == "critical"


def test_open_water_does_not_change_the_score():
    """Score uses the reef floor only: adding water to the frame must not change it."""
    close = arhs.score_single(cov(live=30, bleached=10, algae=10, substrate=50)).score
    far = arhs.score_single(cov(live=15, bleached=5, algae=5, substrate=25, others=50)).score
    assert close == pytest.approx(far)


def test_score_is_bounded_and_explained():
    r = arhs.score_single(cov(live=100))
    assert r.score == 100
    assert r.details["version"] == arhs.VERSION
    assert set(r.details["components"]) == set(arhs.WEIGHTS_SINGLE)
    assert r.details["indicators"]["bleached_share_of_coral"] == 0


def test_no_coral_scores_zero_for_coral_terms():
    r = arhs.score_single(cov(substrate=80, others=20))
    assert r.details["components"]["coral_cover"] == 0
    assert r.details["components"]["healthy_coral"] == 0
    assert r.category == "critical"


def test_too_little_reef_is_rejected():
    with pytest.raises(arhs.NotEnoughReef):
        arhs.score_single(cov(live=1, others=99))


def test_paired_formula_rewards_recovery_and_penalises_decline():
    t2 = cov(live=30, bleached=5, substrate=50, others=15)
    up, flat, down = (arhs.score_paired(t2, r).score for r in (1.0, 0.0, -1.0))
    assert up > flat > down
    assert up - down == pytest.approx(100 * arhs.WEIGHTS_PAIRED["change"])
    assert arhs.score_paired(t2, 5.0).score == up  # signed change is clamped to [-1, 1]


# --- pipeline + API ----------------------------------------------------------------------------


def test_single_analysis_gets_arhs_record(user_client, store, queued):
    analysis_id = upload_single(user_client).json["analysis"]["id"]
    run_analysis(analysis_id)
    a = user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    assert isinstance(a["arhs"]["score"], int) and 0 <= a["arhs"]["score"] <= 100  # whole number
    assert a["arhs"]["category"] in ("healthy", "moderate", "critical")
    assert a["arhs"]["details"]["formula"] == "single (3 weights)"
    assert a["previous"] is None  # first observation at this location
    listed = user_client.get("/api/analyses").json["analyses"][0]
    assert listed["arhs"]["score"] == a["arhs"]["score"]
    assert "details" not in listed["arhs"]


def test_image_without_reef_fails_without_arhs(user_client, store, queued, monkeypatch):
    analysis_id = upload_single(user_client).json["analysis"]["id"]
    monkeypatch.setattr(arhs, "MIN_BENTHIC_SHARE", 1.01)  # nothing counts as enough reef
    run_analysis(analysis_id)
    a = user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    assert a["status"] == "failed"
    assert "Too little reef" in a["error_message"]
    assert ArhsRecord.query.count() == 0  # REL-3


def _record(analysis_id, score, observed):
    a = db.session.get(Analysis, uuid.UUID(analysis_id))
    a.status = JobStatus.COMPLETED
    db.session.add(ArhsRecord(analysis_id=a.id, user_id=a.user_id, location_id=a.location_id,
                              score=score, category=HealthCategory(arhs.category(score)),
                              formula=a.mode, components={}, observed_at=observed))  # fmt: skip
    db.session.commit()


def test_previous_score_same_location_only(user_client, store, queued):  # FR6.6
    old = upload_single(user_client, location="Reef A").json["analysis"]["id"]
    other_loc = upload_single(user_client, location="Reef B").json["analysis"]["id"]
    new = upload_single(user_client, location="reef a").json["analysis"]["id"]
    _record(old, 80.0, date(2025, 1, 1))
    _record(other_loc, 20.0, date(2025, 3, 1))
    _record(new, 62.4, date(2025, 6, 1))

    prev = user_client.get(f"/api/analyses/{new}").json["analysis"]["previous"]
    assert prev["analysis_id"] == old
    assert prev["score"] == 80 and prev["delta"] == 62 - 80
    assert user_client.get(f"/api/analyses/{old}").json["analysis"]["previous"] is None


def test_previous_score_ignores_other_users(user_client, app, store, queued):
    mine = upload_single(user_client, location="Reef A").json["analysis"]["id"]
    other = app.test_client()
    register(other, email="fizzah@example.com")
    login(other, email="fizzah@example.com")
    theirs = upload_single(other, location="Reef A").json["analysis"]["id"]
    _record(theirs, 90.0, date(2024, 1, 1))
    _record(mine, 50.0, date(2025, 1, 1))
    assert user_client.get(f"/api/analyses/{mine}").json["analysis"]["previous"] is None


def test_mask_color_view(user_client, store, queued):  # FR8.1
    analysis_id = upload_single(user_client).json["analysis"]["id"]
    run_analysis(analysis_id)
    a = user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    res = user_client.get(a["images"][0]["urls"]["mask_color"])
    assert res.status_code == 200 and res.mimetype == "image/png"
    img = PILImage.open(io.BytesIO(res.data))
    assert img.mode == "RGB"
    from app.analyses.routes import CLASS_INFO

    palette = {tuple(int(c["color"][i : i + 2], 16) for i in (1, 3, 5)) for c in CLASS_INFO}
    assert {rgb for _, rgb in img.getcolors(10_000)} <= palette  # only class colours (UI-4)


def test_model_info_for_stub(user_client):
    res = user_client.get("/api/model").json
    assert res == {"segmenter": "stub", "placeholder": True, "test_metrics": None,
                   "change_metrics": None}  # fmt: skip


def test_model_info_reads_evaluation_metrics(user_client, app, tmp_path):
    (tmp_path / "metrics_test.json").write_text(
        '{"mean_iou": 0.63, "mean_dice": 0.74, "pixel_accuracy": 0.88, "per_class_iou": {}}'
    )
    app.config.update(SEGMENTER="model", MODEL_PATH=str(tmp_path / "best.pt"))
    res = user_client.get("/api/model").json
    assert res["placeholder"] is False
    assert res["test_metrics"] == {"mean_iou": 0.63, "mean_dice": 0.74, "pixel_accuracy": 0.88}
    assert res["change_metrics"] is None


def test_model_info_labels_change_metrics_by_pair_type(user_client, app, tmp_path):  # FR7.7
    (tmp_path / "metrics_test.json").write_text('{"mean_iou": 0.6}')
    (tmp_path / "change_metrics_synthetic.json").write_text(
        '{"pairs": 400, "change_accuracy": 0.91, "kappa": 0.72}'
    )
    app.config.update(SEGMENTER="model", MODEL_PATH=str(tmp_path / "best.pt"))
    cm = user_client.get("/api/model").json["change_metrics"]
    assert cm == {"synthetic": {"label": "Synthetic", "pairs": 400, "change_accuracy": 0.91,
                                "kappa": 0.72}}  # fmt: skip


def test_pairs_get_the_four_weight_arhs_dated_t2(user_client, store, queued):  # FR7.6
    analysis_id = upload_pair(user_client).json["analysis"]["id"]
    run_analysis(analysis_id)
    a = user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    assert a["status"] == "completed"
    assert a["arhs"]["details"]["weights"] == arhs.WEIGHTS_PAIRED
    rec = ArhsRecord.query.filter_by(analysis_id=uuid.UUID(analysis_id)).one()
    assert rec.observed_at.isoformat() == "2025-06-01"  # trends use the T2 date
    assert {i["role"] for i in a["images"]} == {ImageRole.T1.value, ImageRole.T2.value}
