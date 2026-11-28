"""Hybrid segmentation model: SegFormer MiT-B2 encoder + UNet++-style nested decoder (FR8.5).

The MiT encoder produces 4 feature maps at strides 4, 8, 16, 32 (no stride-2 map), so the
decoder is a 4-level UNet++: node X(i, j) fuses all previous nodes on level i with the upsampled
node X(i+1, j-1) (dense nested skip connections). Output X(0, 3) is at stride 4 and is upsampled
to the input size.

`build_model` also builds the ablation variants (Module 6, FE-3) from the same config.
"""

import segmentation_models_pytorch as smp
import torch
import torch.nn as nn
import torch.nn.functional as F

from .classes import NUM_CLASSES


class ConvBNReLU(nn.Sequential):
    def __init__(self, cin, cout):
        super().__init__(
            nn.Conv2d(cin, cout, 3, padding=1, bias=False),
            nn.BatchNorm2d(cout),
            nn.ReLU(inplace=True),
        )


class DecoderBlock(nn.Sequential):
    def __init__(self, cin, cout):
        super().__init__(ConvBNReLU(cin, cout), ConvBNReLU(cout, cout))


class UNetPlusPlusDecoder(nn.Module):
    def __init__(self, encoder_channels, decoder_channels):
        super().__init__()
        assert len(encoder_channels) == len(decoder_channels)
        self.depth = len(encoder_channels)
        d = decoder_channels
        self.lateral = nn.ModuleList(
            nn.Sequential(nn.Conv2d(c, dc, 1, bias=False), nn.BatchNorm2d(dc), nn.ReLU(True))
            for c, dc in zip(encoder_channels, d, strict=True)
        )
        self.nodes = nn.ModuleDict()
        for j in range(1, self.depth):
            for i in range(self.depth - j):
                self.nodes[f"{i}_{j}"] = DecoderBlock(d[i] * j + d[i + 1], d[i])

    def forward(self, feats):
        x = {(i, 0): lat(f) for i, (lat, f) in enumerate(zip(self.lateral, feats, strict=True))}
        for j in range(1, self.depth):
            for i in range(self.depth - j):
                up = F.interpolate(
                    x[(i + 1, j - 1)], size=x[(i, 0)].shape[-2:], mode="bilinear",
                    align_corners=False,
                )  # fmt: skip
                x[(i, j)] = self.nodes[f"{i}_{j}"](
                    torch.cat([x[(i, k)] for k in range(j)] + [up], 1)
                )
        return x[(0, self.depth - 1)]


class MiTUNetPlusPlus(nn.Module):
    def __init__(
        self,
        encoder_name="mit_b2",
        encoder_weights="imagenet",
        num_classes=NUM_CLASSES,
        decoder_channels=(64, 128, 256, 256),
        dropout=0.1,
    ):
        super().__init__()
        self.encoder = smp.encoders.get_encoder(
            encoder_name, in_channels=3, weights=encoder_weights
        )
        enc_ch = [c for c in self.encoder.out_channels if c > 0][-len(decoder_channels) :]
        self.n_feats = len(enc_ch)
        self.decoder = UNetPlusPlusDecoder(enc_ch, list(decoder_channels))
        self.head = nn.Sequential(
            nn.Dropout2d(dropout), nn.Conv2d(decoder_channels[0], num_classes, 1)
        )

    def forward(self, x):
        feats = [f for f in self.encoder(x) if f.shape[1] > 0][-self.n_feats :]
        out = self.head(self.decoder(feats))
        return F.interpolate(out, size=x.shape[-2:], mode="bilinear", align_corners=False)


def build_model(cfg: dict) -> nn.Module:
    """cfg keys: arch, encoder, encoder_weights, num_classes, decoder_channels (optional)."""
    arch = cfg.get("arch", "mit_unetplusplus")
    enc = cfg.get("encoder", "mit_b2")
    weights = cfg.get("encoder_weights", "imagenet")
    n = cfg.get("num_classes", NUM_CLASSES)
    if arch == "mit_unetplusplus":  # proposed model
        return MiTUNetPlusPlus(
            enc, weights, n, tuple(cfg.get("decoder_channels", (64, 128, 256, 256)))
        )
    if arch == "unet":  # ablation: plain U-Net decoder
        return smp.Unet(enc, encoder_weights=weights, classes=n)
    if arch == "segformer":  # ablation: original lightweight SegFormer MLP decoder
        return smp.Segformer(enc, encoder_weights=weights, classes=n)
    if arch == "unetplusplus":  # ablation: smp UNet++ (CNN encoders such as resnet50)
        return smp.UnetPlusPlus(enc, encoder_weights=weights, classes=n)
    raise ValueError(f"unknown arch '{arch}'")
