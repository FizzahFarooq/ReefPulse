import json

import numpy as np
import pytest
import torch

from reefpulse_ml.classes import IGNORE_INDEX, KEY_TO_ID, NUM_CLASSES
from reefpulse_ml.losses import CEDiceLoss
from reefpulse_ml.metrics import SegMetrics
from reefpulse_ml.preprocessing import color_correct, pad_to_multiple, resize_long_side
from reefpulse_ml.remap import MAPPINGS_DIR, build_lut, load_mapping, remap_mask


@pytest.mark.parametrize("name,n_src", [("coralscapes_v1", 39), ("coralscapes_v2", 95)])
def test_mapping_covers_every_source_class(name, n_src):
    m = load_mapping(name)
    assert sorted(int(k) for k in m["mapping"]) == list(range(1, n_src + 1))
    assert set(m["mapping"].values()) == set(KEY_TO_ID)  # all six classes are used


def test_remap_v1_examples():
    lut = build_lut(load_mapping("coralscapes_v1"))
    src = np.array([[0, 6, 4, 3], [10, 5, 13, 21]], dtype=np.uint8)
    out = remap_mask(src, lut)
    k = KEY_TO_ID
    expected = [[IGNORE_INDEX, k["live_coral"], k["bleached_coral"], k["dead_coral"]],
                [k["algae"], k["substrate"], k["others"], k["live_coral"]]]  # fmt: skip
    assert out.tolist() == expected


def test_mapping_files_are_valid_json():
    for p in MAPPINGS_DIR.glob("*.json"):
        json.loads(p.read_text())


def test_preprocessing_shapes():
    img = np.random.randint(0, 255, (1024, 2048, 3), dtype=np.uint8)
    small = resize_long_side(img, 1024)
    assert small.shape == (512, 1024, 3)
    assert color_correct(small).shape == small.shape
    mask = np.random.randint(0, 6, (100, 130), dtype=np.uint8)
    r = resize_long_side(mask, 65, is_mask=True)
    assert set(np.unique(r)) <= set(range(6))
    assert pad_to_multiple(np.zeros((100, 130, 3), np.uint8)).shape == (128, 160, 3)


def test_metrics_perfect_and_ignore():
    target = torch.tensor([[[0, 1], [2, IGNORE_INDEX]]])
    m = SegMetrics()
    m.update(torch.tensor([[[0, 1], [2, 5]]]), target)  # wrong pixel is ignored
    r = m.compute()
    assert r["mean_iou"] == pytest.approx(1.0)
    assert r["pixel_accuracy"] == pytest.approx(1.0)


def test_metrics_half_right():
    m = SegMetrics()
    m.update(torch.tensor([[[0, 0]]]), torch.tensor([[[0, 1]]]))
    r = m.compute()
    assert r["pixel_accuracy"] == pytest.approx(0.5)
    assert r["per_class_iou"]["live_coral"] == pytest.approx(0.5)


def test_loss_runs_with_ignore():
    logits = torch.randn(2, NUM_CLASSES, 8, 8, requires_grad=True)
    target = torch.randint(0, NUM_CLASSES, (2, 8, 8))
    target[0, 0, 0] = IGNORE_INDEX
    loss = CEDiceLoss([1.0] * NUM_CLASSES)(logits, target)
    loss.backward()
    assert torch.isfinite(loss)


def test_model_forward_shape():
    from reefpulse_ml.model import build_model

    model = build_model({"arch": "mit_unetplusplus", "encoder_weights": None}).eval()
    with torch.no_grad():
        out = model(torch.randn(1, 3, 256, 384))
    assert out.shape == (1, NUM_CLASSES, 256, 384)


def test_predictor_loads_checkpoint_and_predicts(tmp_path):
    import json

    import torch

    from reefpulse_ml.inference import Predictor
    from reefpulse_ml.model import build_model

    cfg = {
        "name": "tiny",
        "model": {
            "arch": "mit_unetplusplus",
            "encoder": "mit_b0",
            "decoder_channels": [16, 32, 64, 64],
        },
        "data": {"color_correction": True},
    }
    model = build_model({**cfg["model"], "encoder_weights": None})
    torch.save({"model": model.state_dict(), "config": cfg, "epoch": 3}, tmp_path / "best.pt")
    (tmp_path / "metrics_test.json").write_text(json.dumps({"mean_iou": 0.61}))

    p = Predictor(tmp_path / "best.pt")
    rgb = np.random.default_rng(0).integers(0, 255, (70, 100, 3), dtype=np.uint8)
    mask, conf = p.predict(rgb)
    assert mask.shape == conf.shape == (70, 100)  # padding is cropped away again
    assert mask.dtype == np.uint8 and mask.max() < 6
    assert 0 <= conf.min() and conf.max() <= 1
    assert p.color_correction is True and p.name == "tiny (epoch 3)"
    assert p.test_metrics == {"mean_iou": 0.61}
