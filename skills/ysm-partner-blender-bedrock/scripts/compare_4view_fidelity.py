#!/usr/bin/env python3
"""Stage-1 4-View Reference vs Blender Render Fidelity & Pre-Submission Self-Audit.

Runs on the 4 orthographic/35-deg views (front, side, back, front35) to catch
Round-1 geometry, silhouette, proportion, boot-arch hole, and skin/hair/outfit
color drift BEFORE submitting Stage 1 for review.

Features:
1. Foreground alpha/chroma-key segmentation + foot-to-head vertical normalization.
2. Per-view Silhouette IoU (target >= 0.80).
3. 16-slice Horizontal Width/Depth Profile MAE (catches paper-thin side torso,
   over-wide pancake jaw, skinny rain-boot tubes, or flat hair crown).
4. Interior Background Hole Check on Side view (catches hollow boot midfoot arch
   and bright armpit slits).
5. Regional Color Fidelity (head/hair, skin, torso, boots median & p75 RGB delta)
   to calibrate Blender Filmic/AgX rendered albedo against the 4-view reference.
6. Automatic 4x Head/Face/Hair + Boots side-by-side diagnostic contact sheet.

Usage:
    python3 compare_4view_fidelity.py \\
        --ref-front ref_front.png --ref-side ref_side.png \\
        --ref-back ref_back.png --ref-35 ref_35.png \\
        --ren-front ren_front.png --ren-side ren_side.png \\
        --ren-back ren_back.png --ren-35 ren_35.png \\
        --out-dir ./stage1_fidelity_audit

    # Or inspect a single 4-panel horizontal strip (front | side | back | 35):
    python3 compare_4view_fidelity.py \\
        --ref-strip turnaround_4view.png \\
        --ren-strip blender_painted_4view.png \\
        --out-dir ./stage1_fidelity_audit
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from collections import deque
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont


VIEW_NAMES = ("front", "side", "back", "front35")

SLICE_LABELS = (
    "head_top", "hair_crown", "forehead", "eyes_face",
    "jaw_neck", "shoulders", "upper_chest", "mid_torso",
    "waist", "hips_hem", "upper_thigh", "lower_thigh",
    "knee", "calf_cuff", "boot_shaft", "boot_sole",
)


def load_rgba(path: pathlib.Path) -> Image.Image:
    return Image.open(path).convert("RGBA")


def split_strip(img: Image.Image) -> dict[str, Image.Image]:
    w, h = img.size
    step = w / 4.0
    out: dict[str, Image.Image] = {}
    for idx, name in enumerate(VIEW_NAMES):
        x0 = int(round(idx * step))
        x1 = int(round((idx + 1) * step))
        out[name] = img.crop((x0, 0, x1, h))
    return out


def extract_foreground_mask(img: Image.Image, bg_tol: float = 22.0) -> np.ndarray:
    """Return boolean mask (H, W) of foreground character pixels.

    Uses alpha channel if transparent background exists; otherwise flood-fills
    from the four outer corners against corner median background color.
    """
    arr = np.asarray(img, dtype=np.float32)
    alpha = arr[:, :, 3]
    if float(np.mean(alpha < 128)) > 0.05:
        return alpha >= 128

    rgb = arr[:, :, :3]
    h, w, _ = rgb.shape
    border = np.concatenate([
        rgb[0, :, :], rgb[-1, :, :], rgb[:, 0, :], rgb[:, -1, :]
    ], axis=0)
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(rgb - bg[None, None, :], axis=2)

    # Flood fill background from border pixels matching bg color
    is_bg_cand = dist <= bg_tol
    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()

    for x in range(w):
        if is_bg_cand[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if is_bg_cand[h - 1, x]:
            visited[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_bg_cand[y, 0] and not visited[y, 0]:
            visited[y, 0] = True
            q.append((y, 0))
        if is_bg_cand[y, w - 1] and not visited[y, w - 1]:
            visited[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg_cand[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    return ~visited


def crop_and_normalize(
    img: Image.Image,
    mask: np.ndarray,
    canvas_size: int = 512,
    char_height: int = 448,
) -> tuple[Image.Image, np.ndarray]:
    """Scale character cleanly so head-top to foot-sole = char_height, centered in X."""
    ys, xs = np.where(mask)
    if len(ys) == 0:
        raise ValueError("Empty foreground mask; check background transparency or contrast.")

    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    ch = y1 - y0
    cw = x1 - x0
    scale = char_height / float(ch)
    new_w = max(1, int(round(cw * scale)))
    new_h = max(1, int(round(ch * scale)))

    crop_img = img.crop((x0, y0, x1, y1)).resize((new_w, new_h), Image.Resampling.LANCZOS)
    crop_mask = Image.fromarray((mask[y0:y1, x0:x1].astype(np.uint8) * 255)).resize(
        (new_w, new_h), Image.Resampling.NEAREST
    )

    canvas = Image.new("RGBA", (canvas_size, canvas_size), (235, 233, 228, 0))
    mask_canvas = Image.new("L", (canvas_size, canvas_size), 0)

    ox = (canvas_size - new_w) // 2
    oy = (canvas_size - new_h) // 2
    canvas.paste(crop_img, (ox, oy))
    mask_canvas.paste(crop_mask, (ox, oy))
    return canvas, np.asarray(mask_canvas) >= 128


def silhouette_iou(m1: np.ndarray, m2: np.ndarray) -> float:
    inter = int(np.logical_and(m1, m2).sum())
    union = int(np.logical_or(m1, m2).sum())
    return float(inter) / float(union) if union else 0.0


def slice_widths(mask: np.ndarray, n_slices: int = 16) -> list[float]:
    """Compute normalized horizontal span (width / char_height) for n vertical bands."""
    ys, _ = np.where(mask)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    ch = float(max(1, y1 - y0))
    spans: list[float] = []
    for i in range(n_slices):
        sy0 = y0 + int(round(i * ch / n_slices))
        sy1 = y0 + int(round((i + 1) * ch / n_slices))
        band = mask[sy0:max(sy0 + 1, sy1), :]
        row_spans = []
        for row in band:
            cols = np.where(row)[0]
            if len(cols):
                row_spans.append((cols[-1] - cols[0] + 1) / ch)
        spans.append(float(np.median(row_spans)) if row_spans else 0.0)
    return spans


def detect_interior_holes(
    img: Image.Image,
    mask: np.ndarray,
    y_frac_lo: float,
    y_frac_hi: float,
    bg_rgb: np.ndarray | None = None,
    bg_tol: float = 14.0,
) -> int:
    """Count background pixels completely enclosed inside foreground in a vertical band.

    Detects both alpha-transparent interior holes and opaque studio-background
    see-through holes (e.g. hollow side-view boot midfoot arch).
    """
    ys, _ = np.where(mask)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    ch = y1 - y0
    band_lo = y0 + int(round(y_frac_lo * ch))
    band_hi = y0 + int(round(y_frac_hi * ch))

    h, w = mask.shape
    eff_mask = mask.copy()
    if bg_rgb is not None:
        arr = np.asarray(img, dtype=np.float32)[:, :, :3]
        dist = np.linalg.norm(arr - bg_rgb[None, None, :], axis=2)
        eff_mask = eff_mask & (dist > bg_tol)

    outside = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if not eff_mask[0, x]:
            outside[0, x] = True
            q.append((0, x))
        if not eff_mask[h - 1, x]:
            outside[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if not eff_mask[y, 0] and not outside[y, 0]:
            outside[y, 0] = True
            q.append((y, 0))
        if not eff_mask[y, w - 1] and not outside[y, w - 1]:
            outside[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not outside[ny, nx] and not eff_mask[ny, nx]:
                outside[ny, nx] = True
                q.append((ny, nx))

    holes = (~eff_mask) & (~outside)
    return int(holes[band_lo:band_hi, :].sum())


def sample_region_rgb(
    img: Image.Image,
    mask: np.ndarray,
    y_lo: float,
    y_hi: float,
    x_center_frac: float = 1.0,
    skin_only: bool = False,
) -> dict[str, Any]:
    """Sample median & p75 RGB within a normalized vertical region of the character."""
    arr = np.asarray(img, dtype=np.float32)[:, :, :3]
    ys, xs = np.where(mask)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    ch = y1 - y0
    cw = x1 - x0

    ry0 = y0 + int(round(y_lo * ch))
    ry1 = y0 + int(round(y_hi * ch))
    pad_x = int(round((1.0 - x_center_frac) * 0.5 * cw))
    rx0 = x0 + pad_x
    rx1 = max(rx0 + 1, x1 - pad_x)

    sub_mask = mask[ry0:ry1, rx0:rx1]
    pixels = arr[ry0:ry1, rx0:rx1][sub_mask]
    if skin_only and len(pixels):
        r, g, b = pixels[:, 0], pixels[:, 1], pixels[:, 2]
        # Warm light-to-medium human skin heuristic (avoids dark hair, pure white sclera, black outfits)
        is_skin = (r > 135) & (g > 95) & (b > 75) & (r >= g) & (g >= b - 10) & ((r - b) < 95)
        if int(is_skin.sum()) >= 20:
            pixels = pixels[is_skin]

    if len(pixels) == 0:
        return {"count": 0, "median_rgb": None, "median_hex": None, "p75_rgb": None}

    med = np.median(pixels, axis=0)
    p75 = np.percentile(pixels, 75, axis=0)
    med_i = [int(round(v)) for v in med]
    p75_i = [int(round(v)) for v in p75]
    return {
        "count": int(len(pixels)),
        "median_rgb": med_i,
        "median_hex": "#{:02X}{:02X}{:02X}".format(*med_i),
        "p75_rgb": p75_i,
    }


def rgb_delta(a: list[int] | None, b: list[int] | None) -> float | None:
    if not a or not b:
        return None
    return float(np.linalg.norm(np.array(a, dtype=float) - np.array(b, dtype=float)))


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if pathlib.Path(path).is_file():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def crop_band_zoom(
    img: Image.Image,
    mask: np.ndarray,
    y_lo: float,
    y_hi: float,
    out_size: int = 384,
) -> Image.Image:
    ys, xs = np.where(mask)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    ch = y1 - y0
    cy0 = max(0, y0 + int(round(y_lo * ch)) - 8)
    cy1 = min(img.height, y0 + int(round(y_hi * ch)) + 8)
    band_w = max(cy1 - cy0, (x1 - x0) + 16)
    cx_mid = (x0 + x1) // 2
    cx0 = max(0, cx_mid - band_w // 2)
    cx1 = min(img.width, cx0 + band_w)
    sub = img.crop((cx0, cy0, cx1, cy1))
    bg = Image.new("RGBA", sub.size, (238, 236, 232, 255))
    bg.alpha_composite(sub)
    return bg.convert("RGB").resize((out_size, out_size), Image.Resampling.NEAREST)


def mask_contour(mask: np.ndarray) -> np.ndarray:
    """Return 1px outer silhouette boundary of a boolean mask."""
    padded = np.pad(mask, 1, mode="constant", constant_values=False)
    eroded = (
        padded[1:-1, 1:-1]
        & padded[:-2, 1:-1]
        & padded[2:, 1:-1]
        & padded[1:-1, :-2]
        & padded[1:-1, 2:]
    )
    return mask & (~eroded)


def make_overlay_tile(
    ref_img: Image.Image,
    ref_mask: np.ndarray,
    ren_img: Image.Image,
    ren_mask: np.ndarray,
    out_size: int,
) -> Image.Image:
    """Blend 50% ref + 50% model render, then draw Blue (Ref) & Green (Model) contour edges."""
    bg_ref = Image.new("RGBA", ref_img.size, (238, 236, 232, 255))
    bg_ref.alpha_composite(ref_img)
    bg_ren = Image.new("RGBA", ren_img.size, (238, 236, 232, 255))
    bg_ren.alpha_composite(ren_img)

    blended = np.asarray(Image.blend(bg_ref.convert("RGB"), bg_ren.convert("RGB"), 0.5), dtype=np.uint8).copy()
    ref_edge = mask_contour(ref_mask)
    ren_edge = mask_contour(ren_mask)
    # Dilate edges by 1px for clear visibility at tile resolution
    def dilate1(m: np.ndarray) -> np.ndarray:
        p = np.pad(m, 1, mode="constant", constant_values=False)
        return p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]

    re_d = dilate1(ref_edge)
    me_d = dilate1(ren_edge)
    blended[re_d] = (45, 115, 245)       # Blue = Reference contour
    blended[me_d] = (35, 200, 95)        # Green = Model contour
    blended[re_d & me_d] = (20, 215, 225)  # Cyan = Exact overlap
    return Image.fromarray(blended).resize((out_size, out_size), Image.Resampling.LANCZOS)


def build_contact_sheet(
    ref_norm: dict[str, tuple[Image.Image, np.ndarray]],
    ren_norm: dict[str, tuple[Image.Image, np.ndarray]],
    report: dict[str, Any],
    out_path: pathlib.Path,
) -> None:
    """Render a 5-row diagnostic comparison sheet:
    Row 0: 4-view Reference
    Row 1: 4-view Model Render (Blockbench or Blender)
    Row 2: 50% Semi-Transparent Overlay + Blue (Ref) / Green (Model) Contour Edges
    Row 3: 4x Head/Face/Hair Zoom (Front & 35 deg)
    Row 4: Close-up Boots & Side Arch Zoom (Front & Side)
    """
    cell = 280
    pad = 12
    header_h = 46
    cols = 4
    rows = 5
    w = cols * cell + (cols + 1) * pad
    h = header_h + rows * cell + (rows + 1) * pad
    sheet = Image.new("RGB", (w, h), (245, 243, 239))
    draw = ImageDraw.Draw(sheet)
    font = load_font(16)
    small = load_font(13)

    summary_iou = " | ".join(
        f"{k}:{report['views'][k]['iou']:.3f}" for k in VIEW_NAMES if k in report["views"]
    )
    skin_d = report.get("color_audit", {}).get("face_skin", {}).get("delta_rgb")
    skin_str = f"Skin dRGB={skin_d:.1f}" if skin_d is not None else "Skin=N/A"
    holes = report.get("side_interior_holes", {}).get("boot_arch_px", 0)
    draw.text(
        (pad, 12),
        f"Stage-1 Fidelity Audit  |  IoU [{summary_iou}]  |  {skin_str}  |  Side Boot Holes={holes}px",
        fill=(25, 25, 28),
        font=font,
    )

    def paste_rgba(img: Image.Image, col: int, row: int, label: str) -> None:
        bg = Image.new("RGBA", img.size, (238, 236, 232, 255))
        bg.alpha_composite(img)
        tile = bg.convert("RGB").resize((cell, cell), Image.Resampling.LANCZOS)
        x = pad + col * (cell + pad)
        y = header_h + pad + row * (cell + pad)
        sheet.paste(tile, (x, y))
        draw.rectangle((x, y, x + cell, y + 22), fill=(30, 32, 38))
        draw.text((x + 6, y + 4), label, fill=(245, 245, 245), font=small)

    # Row 0: Reference; Row 1: Model Render; Row 2: 50% Overlay + Blue/Green Contours
    for idx, name in enumerate(VIEW_NAMES):
        if name in ref_norm:
            paste_rgba(ref_norm[name][0], idx, 0, f"REF {name}")
        if name in ren_norm:
            iou = report["views"][name]["iou"]
            paste_rgba(ren_norm[name][0], idx, 1, f"MODEL {name} (IoU {iou:.3f})")
        if name in ref_norm and name in ren_norm:
            ov = make_overlay_tile(ref_norm[name][0], ref_norm[name][1], ren_norm[name][0], ren_norm[name][1], cell)
            x = pad + idx * (cell + pad)
            y = header_h + pad + 2 * (cell + pad)
            sheet.paste(ov, (x, y))
            draw.rectangle((x, y, x + cell, y + 22), fill=(30, 32, 38))
            draw.text((x + 6, y + 4), f"OVERLAY {name} (Blue=Ref Green=Model)", fill=(245, 245, 245), font=small)

    # Row 3: 4x Head Zoom (Front Ref/Ren, 35deg Ref/Ren)
    head_specs = [
        ("front", ref_norm, "4x REF Head Front"),
        ("front", ren_norm, "4x MODEL Head Front"),
        ("front35", ref_norm, "4x REF Head 35deg"),
        ("front35", ren_norm, "4x MODEL Head 35deg"),
    ]
    for col, (vname, src, label) in enumerate(head_specs):
        if vname in src:
            zoom = crop_band_zoom(src[vname][0], src[vname][1], 0.0, 0.34, cell)
            x = pad + col * (cell + pad)
            y = header_h + pad + 3 * (cell + pad)
            sheet.paste(zoom, (x, y))
            draw.rectangle((x, y, x + cell, y + 22), fill=(30, 32, 38))
            draw.text((x + 6, y + 4), label, fill=(245, 245, 245), font=small)

    # Row 4: Boots & Side Thickness Close-up (Front Ref/Ren, Side Ref/Ren)
    boot_specs = [
        ("front", ref_norm, "REF Boots Front"),
        ("front", ren_norm, "MODEL Boots Front"),
        ("side", ref_norm, "REF Boots & Arch Side"),
        ("side", ren_norm, f"MODEL Boots Side (holes={holes}px)"),
    ]
    for col, (vname, src, label) in enumerate(boot_specs):
        if vname in src:
            zoom = crop_band_zoom(src[vname][0], src[vname][1], 0.72, 1.0, cell)
            x = pad + col * (cell + pad)
            y = header_h + pad + 4 * (cell + pad)
            sheet.paste(zoom, (x, y))
            draw.rectangle((x, y, x + cell, y + 22), fill=(30, 32, 38))
            draw.text((x + 6, y + 4), label, fill=(245, 245, 245), font=small)

    sheet.save(out_path, quality=94)


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit Stage-1 Blender render fidelity against 4-view reference.")
    ap.add_argument("--ref-strip", type=pathlib.Path, help="4-panel horizontal reference strip (front|side|back|35).")
    ap.add_argument("--ren-strip", type=pathlib.Path, help="4-panel horizontal Blender render strip.")
    for name in VIEW_NAMES:
        ap.add_argument(f"--ref-{name.replace('front35', '35')}", type=pathlib.Path)
        ap.add_argument(f"--ren-{name.replace('front35', '35')}", type=pathlib.Path)
    ap.add_argument("--out-dir", type=pathlib.Path, required=True, help="Output directory for JSON + contact sheet.")
    ap.add_argument("--min-iou", type=float, default=0.80, help="Minimum per-view Silhouette IoU gate (default: 0.80).")
    ap.add_argument("--max-profile-mae", type=float, default=0.035, help="Max 16-slice normalized width MAE (default: 0.035).")
    ap.add_argument("--max-skin-delta", type=float, default=18.0, help="Max Euclidean RGB delta for rendered face skin (default: 18).")
    ap.add_argument("--bg-tol", type=float, default=22.0, help="Background color tolerance for opaque images.")
    args = ap.parse_args()

    ref_imgs: dict[str, Image.Image] = {}
    ren_imgs: dict[str, Image.Image] = {}

    if args.ref_strip:
        ref_imgs.update(split_strip(load_rgba(args.ref_strip)))
    if args.ren_strip:
        ren_imgs.update(split_strip(load_rgba(args.ren_strip)))

    for name in VIEW_NAMES:
        arg_key = name.replace("front35", "35")
        rp = getattr(args, f"ref_{arg_key}")
        bp = getattr(args, f"ren_{arg_key}")
        if rp:
            ref_imgs[name] = load_rgba(rp)
        if bp:
            ren_imgs[name] = load_rgba(bp)

    common = [v for v in VIEW_NAMES if v in ref_imgs and v in ren_imgs]
    if not common:
        print("Error: Provide matching --ref-* and --ren-* images or --ref-strip/--ren-strip.", file=sys.stderr)
        return 2

    args.out_dir.mkdir(parents=True, exist_ok=True)
    ref_norm: dict[str, tuple[Image.Image, np.ndarray]] = {}
    ren_norm: dict[str, tuple[Image.Image, np.ndarray]] = {}
    views_report: dict[str, Any] = {}
    failures: list[str] = []

    for name in common:
        rm = extract_foreground_mask(ref_imgs[name], bg_tol=args.bg_tol)
        bm = extract_foreground_mask(ren_imgs[name], bg_tol=args.bg_tol)
        ref_norm[name] = crop_and_normalize(ref_imgs[name], rm)
        ren_norm[name] = crop_and_normalize(ren_imgs[name], bm)

        iou = silhouette_iou(ref_norm[name][1], ren_norm[name][1])
        r_prof = slice_widths(ref_norm[name][1])
        b_prof = slice_widths(ren_norm[name][1])
        diffs = [abs(a - b) for a, b in zip(r_prof, b_prof)]
        mae = float(np.mean(diffs))
        worst_idx = int(np.argmax(diffs))

        views_report[name] = {
            "iou": round(iou, 4),
            "profile_mae": round(mae, 4),
            "worst_slice": SLICE_LABELS[worst_idx],
            "worst_slice_ref": round(r_prof[worst_idx], 4),
            "worst_slice_ren": round(b_prof[worst_idx], 4),
            "slices": {
                SLICE_LABELS[i]: {"ref": round(r_prof[i], 4), "ren": round(b_prof[i], 4), "diff": round(diffs[i], 4)}
                for i in range(len(SLICE_LABELS))
            },
        }
        if iou < args.min_iou:
            failures.append(f"[{name}] Silhouette IoU {iou:.4f} < {args.min_iou:.2f}")
        if mae > args.max_profile_mae:
            failures.append(
                f"[{name}] 16-slice profile MAE {mae:.4f} > {args.max_profile_mae:.3f} "
                f"(worst={SLICE_LABELS[worst_idx]}: ref={r_prof[worst_idx]:.3f} vs ren={b_prof[worst_idx]:.3f})"
            )

    side_holes: dict[str, int] = {}
    if "side" in ren_norm:
        raw_side = np.asarray(ren_imgs["side"], dtype=np.float32)
        side_bg: np.ndarray | None = None
        if float(np.mean(raw_side[:, :, 3] < 128)) <= 0.05:
            border = np.concatenate([
                raw_side[0, :, :3], raw_side[-1, :, :3], raw_side[:, 0, :3], raw_side[:, -1, :3]
            ], axis=0)
            side_bg = np.median(border, axis=0)
        boot_arch_px = detect_interior_holes(
            ren_norm["side"][0], ren_norm["side"][1], 0.78, 1.0, bg_rgb=side_bg, bg_tol=min(14.0, args.bg_tol * 0.65)
        )
        armpit_px = detect_interior_holes(
            ren_norm["side"][0], ren_norm["side"][1], 0.28, 0.50, bg_rgb=side_bg, bg_tol=min(14.0, args.bg_tol * 0.65)
        )
        side_holes = {"boot_arch_px": boot_arch_px, "upper_torso_px": armpit_px}
        if boot_arch_px > 0:
            failures.append(f"[side] Hollow interior background gap in boot arch ({boot_arch_px} px > 0)")

    color_audit: dict[str, Any] = {}
    if "front" in ref_norm and "front" in ren_norm:
        regions = {
            "face_skin": (0.14, 0.30, 0.55, True),
            "hair_crown": (0.01, 0.16, 0.85, False),
            "torso_outfit": (0.33, 0.58, 0.65, False),
            "boots": (0.80, 0.98, 0.85, False),
        }
        for rname, (y0, y1, xf, skin_only) in regions.items():
            rs = sample_region_rgb(ref_norm["front"][0], ref_norm["front"][1], y0, y1, xf, skin_only)
            bs = sample_region_rgb(ren_norm["front"][0], ren_norm["front"][1], y0, y1, xf, skin_only)
            d = rgb_delta(rs["median_rgb"], bs["median_rgb"])
            color_audit[rname] = {"ref": rs, "ren": bs, "delta_rgb": round(d, 2) if d is not None else None}
            if rname == "face_skin" and d is not None and d > args.max_skin_delta:
                failures.append(
                    f"[front] Rendered face skin RGB drifted {d:.1f} > {args.max_skin_delta:.1f} "
                    f"(ref={rs['median_hex']} vs ren={bs['median_hex']})"
                )

    report = {
        "passed": len(failures) == 0,
        "gates": {
            "min_iou": args.min_iou,
            "max_profile_mae": args.max_profile_mae,
            "max_skin_delta": args.max_skin_delta,
        },
        "views": views_report,
        "side_interior_holes": side_holes,
        "color_audit": color_audit,
        "failures": failures,
    }

    json_path = args.out_dir / "stage1_fidelity_report.json"
    sheet_path = args.out_dir / "stage1_fidelity_sheet.jpg"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    build_contact_sheet(ref_norm, ren_norm, report, sheet_path)

    print(f"Report: {json_path}")
    print(f"Sheet:  {sheet_path}")
    for name in common:
        v = views_report[name]
        print(
            f"  {name:8s} IoU={v['iou']:.4f}  MAE={v['profile_mae']:.4f}  "
            f"worst={v['worst_slice']}({v['worst_slice_ref']:.3f} vs {v['worst_slice_ren']:.3f})"
        )
    if side_holes:
        print(f"  side holes: boot_arch={side_holes['boot_arch_px']}px, upper_torso={side_holes['upper_torso_px']}px")
    if "face_skin" in color_audit:
        fs = color_audit["face_skin"]
        print(f"  face skin: ref={fs['ref']['median_hex']} vs ren={fs['ren']['median_hex']} (dRGB={fs['delta_rgb']})")

    if failures:
        print("\nFAILED STAGE-1 FIDELITY GATES (fix before submitting Round 1):", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
        return 1

    print("\nPASSED ALL STAGE-1 FIDELITY GATES.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
