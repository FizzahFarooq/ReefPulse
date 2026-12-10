"""Module 2 / M5 tests: upload validation, storage, job queue, pipeline (stub model), access."""

import io
from datetime import date, timedelta

import numpy as np
import pytest
from conftest import login, register
from PIL import Image as PILImage

from app import jobs
from app.extensions import db
from app.models import Analysis, JobStatus, Location, utcnow
from app.pipeline.run import run_analysis

TODAY = date.today().isoformat()


def image_bytes(w=640, h=600, fmt="JPEG", seed=0, shift=(0, 0)):
    """Noise image with "water" on top; `shift` moves the scene (T2 of the same spot)."""
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 255, (h, w, 3), dtype=np.uint8)
    arr[: h // 2] = (40, 90, 200)  # some "water" so the stub finds more than one class
    arr = np.roll(arr, shift, axis=(0, 1))
    buf = io.BytesIO()
    PILImage.fromarray(arr).save(buf, fmt)
    return buf.getvalue()


def upload_single(client, **overrides):
    data = {
        "mode": "single",
        "location": "Hurghada Reef",
        "capture_date": TODAY,
        "depth": "6.5",
        "image": (io.BytesIO(image_bytes()), "reef.jpg"),
    }
    data.update(overrides)
    data = {k: v for k, v in data.items() if v is not None}
    return client.post("/api/analyses", data=data, content_type="multipart/form-data")


def upload_pair(client, d1="2025-01-01", d2="2025-06-01", t2_seed=1):
    return client.post(
        "/api/analyses",
        data={
            "mode": "paired",
            "location": "Reef B",
            "capture_date_t1": d1,
            "capture_date_t2": d2,
            "image_t1": (io.BytesIO(image_bytes(seed=1)), "t1.jpg"),
            # same scene, camera moved a little (seed 1) - or an unrelated image (other seed)
            "image_t2": (
                io.BytesIO(image_bytes(fmt="PNG", seed=t2_seed, shift=(9, -14))),
                "t2.png",
            ),
        },
        content_type="multipart/form-data",
    )


# --- upload ------------------------------------------------------------------------------------


def test_upload_single_queues_job_and_stores_original(user_client, store, queued):
    res = upload_single(user_client)
    assert res.status_code == 202
    a = res.json["analysis"]
    assert a["status"] == "queued" and a["mode"] == "single"
    assert a["location"] == "Hurghada Reef"
    assert a["images"][0]["file_name"] == "reef.jpg"
    assert a["images"][0]["depth_m"] == 6.5
    assert queued == [a["id"]]
    keys = sorted(store)
    assert any(k.endswith("single/original.jpg") for k in keys)
    assert any(k.endswith("single/thumbnail.jpg") for k in keys)
    assert all(k.startswith("users/1/analyses/") for k in keys)


def test_location_is_reused_case_insensitively(user_client, store, queued):
    upload_single(user_client)
    upload_single(user_client, location="  hurghada   REEF ")
    assert Location.query.count() == 1
    locs = user_client.get("/api/locations").json["locations"]
    assert locs == [{"id": locs[0]["id"], "name": "Hurghada Reef"}]


def test_upload_pair(user_client, store, queued):
    res = upload_pair(user_client)
    assert res.status_code == 202
    roles = [i["role"] for i in res.json["analysis"]["images"]]
    assert roles == ["t1", "t2"]
    assert any(k.endswith("t2/original.png") for k in store)


def test_upload_reports_every_missing_field(user_client, store, queued):
    res = user_client.post("/api/analyses", data={"mode": "single"},
                           content_type="multipart/form-data")  # fmt: skip
    assert res.status_code == 400
    assert set(res.json["errors"]) == {"image", "location", "capture_date"}
    assert queued == [] and store == {}


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("image", (io.BytesIO(image_bytes(400, 600)), "small.jpg"), "at least 512 × 512"),
        ("image", (io.BytesIO(image_bytes(fmt="GIF")), "anim.gif"), "not accepted"),
        ("image", (io.BytesIO(b"\x00\x00\x00 ftypmp42" * 50), "clip.mp4"), "not a readable"),
        ("image", (io.BytesIO(b"#!/bin/sh\nrm -rf /\n"), "evil.jpg"), "not a readable"),
        ("capture_date", (date.today() + timedelta(days=1)).isoformat(), "future"),
        ("capture_date", "31/12/2024", "valid date"),
        ("depth", "-3", "negative"),
        ("depth", "deep", "number"),
        ("location", "   ", "Location is required"),
    ],
)
def test_upload_validation(user_client, store, queued, field, value, message):
    res = upload_single(user_client, **{field: value})
    assert res.status_code == 400
    assert message in res.json["errors"][field][0]
    assert queued == []


def test_upload_rejects_files_over_20_mb(user_client, store, queued):
    big = image_bytes() + b"\x00" * (20 * 1024 * 1024)
    res = upload_single(user_client, image=(io.BytesIO(big), "big.jpg"))
    assert res.status_code == 400
    assert "larger than 20 MB" in res.json["errors"]["image"][0]


def test_pair_dates_must_be_in_order(user_client, store, queued):
    res = upload_pair(user_client, d1="2025-06-01", d2="2025-06-01")
    assert res.status_code == 400
    assert "later than the T1 date" in res.json["errors"]["capture_date_t2"][0]


def test_upload_needs_login(client, store, queued):
    assert upload_single(client).status_code == 401


def test_queue_down_marks_failed_but_keeps_upload(user_client, store, monkeypatch):
    def broken(_analysis):
        raise ConnectionError("redis down")

    monkeypatch.setattr(jobs, "enqueue", broken)
    res = upload_single(user_client)
    assert res.status_code == 202
    assert res.json["analysis"]["status"] == "failed"
    assert "could not be started" in res.json["analysis"]["error_message"]


# --- pipeline ----------------------------------------------------------------------------------


def test_pipeline_completes_single(user_client, store, queued):
    analysis_id = upload_single(user_client).json["analysis"]["id"]
    run_analysis(analysis_id)

    a = user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    assert a["status"] == "completed"
    assert a["model_name"] == "stub-colour-rules"
    img = a["images"][0]
    assert {c["key"] for c in img["coverage"]} == {
        "live_coral", "bleached_coral", "dead_coral", "algae", "substrate", "others"}  # fmt: skip
    assert sum(c["percent"] for c in img["coverage"]) == pytest.approx(100, abs=0.1)
    assert all(c["color"].startswith("#") for c in img["coverage"])
    assert all(img["urls"][k] for k in ("original", "preprocessed", "overlay", "mask"))

    mask = PILImage.open(io.BytesIO(store[next(k for k in store if k.endswith("mask.png"))]))
    assert mask.mode == "L" and max(mask.size) == 1024  # processed at training resolution
    assert np.asarray(mask).max() <= 5


def test_pipeline_completes_pair(user_client, store, queued):  # Module 4
    analysis_id = upload_pair(user_client).json["analysis"]["id"]
    run_analysis(analysis_id)
    a = user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    assert a["status"] == "completed"
    assert all(i["coverage"] for i in a["images"])
    t1, t2 = a["images"]
    assert t2["urls"]["aligned"] and t1["urls"]["aligned"] is None

    ch = a["change"]
    assert ch["alignment"]["inliers"] >= 25
    assert sum(ch["area_percent"].values()) == pytest.approx(100, abs=0.1)
    rate = ch["area_percent"]["degraded"] + ch["area_percent"]["recovered"]
    assert ch["change_rate"] == pytest.approx(rate + ch["area_percent"]["new_growth"], abs=0.02)
    assert ch["direction"] in ("decline", "improvement", "none")
    assert [c["key"] for c in ch["legend"]] == ["stable", "degraded", "recovered", "new_growth"]
    assert len(ch["transition_matrix"]["percent"]) == 6

    assert a["arhs"]["details"]["formula"] == "paired (4 weights)"  # FR7.6
    assert "change" in a["arhs"]["details"]["components"]
    res = user_client.get(ch["heatmap_url"])
    assert res.status_code == 200 and res.mimetype == "image/png"
    # T2 is in T1's frame: both masks have the same size
    masks = [PILImage.open(io.BytesIO(store[k])) for k in sorted(store) if k.endswith("mask.png")]
    assert masks[0].size == masks[1].size


def test_pair_that_cannot_be_aligned_fails_clearly(user_client, store, queued):  # FR5.13
    analysis_id = upload_pair(user_client, t2_seed=7).json["analysis"]["id"]
    run_analysis(analysis_id)
    a = user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    assert a["status"] == "failed"
    assert "similar viewpoint" in a["error_message"]
    assert a["arhs"] is None and a["change"] is None  # REL-3


def test_change_map_404_for_single_and_other_users(user_client, app, store, queued):
    analysis_id = upload_single(user_client).json["analysis"]["id"]
    run_analysis(analysis_id)
    assert "change" not in user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    assert user_client.get(f"/api/analyses/{analysis_id}/change-map").status_code == 404


def test_pipeline_failure_saves_nothing_partial(user_client, store, queued):  # REL-3/4
    analysis_id = upload_pair(user_client).json["analysis"]["id"]
    t2_key = next(k for k in store if k.endswith("t2/original.png"))
    store[t2_key] = b"corrupted"  # T1 succeeds, T2 fails
    run_analysis(analysis_id)

    a = user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    assert a["status"] == "failed"
    assert "could not be read" in a["error_message"]
    assert all(i["coverage"] is None for i in a["images"])  # T1 result not saved either
    assert a["arhs"] is None


def test_retry_failed_job(user_client, store, queued):  # REL-10
    analysis_id = upload_single(user_client).json["analysis"]["id"]
    assert user_client.post(f"/api/analyses/{analysis_id}/retry").status_code == 409
    a = db.session.get(Analysis, __import__("uuid").UUID(analysis_id))
    a.status, a.error_message = JobStatus.FAILED, "boom"
    db.session.commit()

    res = user_client.post(f"/api/analyses/{analysis_id}/retry")
    assert res.status_code == 202
    assert res.json["analysis"]["status"] == "queued"
    assert queued == [analysis_id, analysis_id]
    run_analysis(analysis_id)
    assert user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]["status"] == "completed"


def test_stuck_job_is_marked_failed(user_client, store, queued):  # REL-7 / REL-9
    analysis_id = upload_single(user_client).json["analysis"]["id"]
    a = Analysis.query.one()
    a.status, a.started_at = JobStatus.PROCESSING, utcnow() - timedelta(minutes=6)
    db.session.commit()
    res = user_client.get(f"/api/analyses/{analysis_id}").json["analysis"]
    assert res["status"] == "failed"
    assert "longer than 5 minutes" in res["error_message"]


def test_recent_job_is_not_expired(user_client, store, queued):
    upload_single(user_client)
    a = Analysis.query.one()
    a.status, a.started_at = JobStatus.PROCESSING, utcnow() - timedelta(minutes=2)
    db.session.commit()
    assert user_client.get("/api/analyses").json["analyses"][0]["status"] == "processing"


# --- listing + access control ------------------------------------------------------------------


def test_list_is_newest_first_and_own_only(user_client, app, store, queued):
    first = upload_single(user_client, location="A").json["analysis"]["id"]
    second = upload_single(user_client, location="B").json["analysis"]["id"]
    other = app.test_client()
    register(other, email="fizzah@example.com")
    login(other, email="fizzah@example.com")
    upload_single(other, location="C")

    res = user_client.get("/api/analyses").json
    assert [a["id"] for a in res["analyses"]] == [second, first]
    assert res["total"] == 2
    assert res["analyses"][0]["images"][0]["thumbnail_url"].endswith("/single/thumbnail")


def test_other_users_cannot_see_analysis_or_images(user_client, app, store, queued):  # SEC-2
    analysis_id = upload_single(user_client).json["analysis"]["id"]
    run_analysis(analysis_id)
    other = app.test_client()
    register(other, email="fizzah@example.com")
    login(other, email="fizzah@example.com")
    for path in (
        f"/api/analyses/{analysis_id}",
        f"/api/analyses/{analysis_id}/images/single/original",
    ):
        assert other.get(path).status_code == 404
    assert other.post(f"/api/analyses/{analysis_id}/retry").status_code == 404
    assert other.get("/api/analyses/not-a-uuid").status_code == 404


def test_image_endpoint_serves_owner(user_client, store, queued):
    analysis_id = upload_single(user_client).json["analysis"]["id"]
    run_analysis(analysis_id)
    for kind, mimetype in [("original", "image/jpeg"), ("overlay", "image/jpeg"),
                           ("mask", "image/png"), ("thumbnail", "image/jpeg")]:  # fmt: skip
        res = user_client.get(f"/api/analyses/{analysis_id}/images/single/{kind}")
        assert res.status_code == 200 and res.mimetype == mimetype
        assert PILImage.open(io.BytesIO(res.data)).size[0] > 0
    assert user_client.get(f"/api/analyses/{analysis_id}/images/t1/original").status_code == 404
    assert user_client.get(f"/api/analyses/{analysis_id}/images/single/secret").status_code == 404


def test_classes_endpoint():
    from app.analyses.routes import CLASS_INFO

    assert [c["key"] for c in CLASS_INFO][:2] == ["live_coral", "bleached_coral"]
    assert CLASS_INFO[0]["color"] == "#2ecc71"
