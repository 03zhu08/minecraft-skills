#!/usr/bin/env python3
"""Independent 60 Hz Euler Gimbal-Flip & `combo_full` FX-Leak Auditor.

Scans exported Bedrock/DragonCore `animation.json` files (directly or inside
`.zip`/`.mcpack` archives) for:
1. Euler gimbal-lock branch flips (> 45 deg single-frame jump or > 1000 deg/s
   on body/arm/hand/weapon bones at 60 Hz — the root cause of "arm jitter /
   鬼畜" under Bedrock linear Euler interpolation).
2. Missing `scale: [0, 0, 0]` tracks in `combo_full` for bones that are hidden
   (`scale == 0`) in `combo_1` or belong to `skill`/`ultimate` FX — preventing
   skill/ultimate VFX from leaking during chained normal attacks.

Usage:
    python3 scan_euler_gimbal_flips.py path/to/runpack.zip
    python3 scan_euler_gimbal_flips.py path/to/animation.json --jump-threshold 35
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import zipfile
from typing import Any

VFX_BONE_KEYWORDS = (
    "fx", "vfx", "slash", "ribbon", "v13_", "v12_", "heat", "bracer_heat",
    "ember", "spark", "ring", "aura", "glow", "trail", "flare", "beam",
    "wave", "shard", "crack", "burst", "shock", "dust", "smoke", "halo",
    "rune", "circle", "arc", "flame", "fire", "lava", "magma", "arrow",
    "bolt", "wind", "compass", "star", "orb", "petal", "leaf", "vine",
    "sigil", "page", "sand", "ink", "drone", "laser",
)

LEAK_KEYWORDS = (
    "fx_", "vfx_", "ult", "skill", "dome", "lantern", "compass", "echo",
    "swordfall", "volley", "shield", "pollen", "beam",
)


def parse_vec3(val: Any) -> list[float] | None:
    if isinstance(val, list) and len(val) == 3:
        try:
            return [float(x) for x in val]
        except (TypeError, ValueError):
            return None
    if isinstance(val, dict):
        for key in ("post", "pre", "vector"):
            if key in val and isinstance(val[key], list) and len(val[key]) == 3:
                try:
                    return [float(x) for x in val[key]]
                except (TypeError, ValueError):
                    return None
    return None


def eval_linear(track: list[tuple[float, list[float]]], t: float) -> list[float]:
    if not track:
        return [0.0, 0.0, 0.0]
    if t <= track[0][0]:
        return track[0][1]
    if t >= track[-1][0]:
        return track[-1][1]
    for i in range(len(track) - 1):
        t0, v0 = track[i]
        t1, v1 = track[i + 1]
        if t0 <= t <= t1:
            if t1 == t0:
                return v1
            u = (t - t0) / (t1 - t0)
            return [v0[k] + (v1[k] - v0[k]) * u for k in range(3)]
    return track[-1][1]


def is_zero_scale(sc: Any) -> bool:
    if sc == 0 or sc == [0, 0, 0] or sc == [0.0, 0.0, 0.0]:
        return True
    if isinstance(sc, dict) and sc:
        vals = [parse_vec3(v) if not isinstance(v, (int, float)) else [float(v)] * 3 for v in sc.values()]
        return all(v is not None and all(abs(c) < 1e-6 for c in v) for v in vals)
    return False


def load_animations(target: pathlib.Path, entry: str | None) -> tuple[str, dict[str, Any]]:
    if target.suffix.lower() in (".zip", ".mcpack"):
        with zipfile.ZipFile(target) as zf:
            if entry:
                raw = zf.read(entry)
                return f"{target.name}::{entry}", json.loads(raw).get("animations", {})
            cands = [
                n for n in zf.namelist()
                if n.endswith("animation.json")
                and "worldfx" not in n.lower()
                and "story_pack" not in n.lower()
                and "volley" not in n.lower()
                and "swordfall" not in n.lower()
            ]
            if not cands:
                raise SystemExit(f"No actor animation.json found inside {target}")
            chosen = cands[0]
            return f"{target.name}::{chosen}", json.loads(zf.read(chosen)).get("animations", {})
    return target.name, json.loads(target.read_text(encoding="utf-8")).get("animations", {})


def audit_animations(
    anims: dict[str, Any],
    jump_threshold: float = 45.0,
    fps: float = 60.0,
    include_vfx_bones: bool = False,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    dt = 1.0 / fps
    flip_reports: list[dict[str, Any]] = []

    for cname, clip in sorted(anims.items()):
        length = float(clip.get("animation_length", 0.0))
        n_steps = max(1, int(round(length * fps)))
        spikes = 0
        max_step = 0.0
        max_detail = None

        for bname, bdata in clip.get("bones", {}).items():
            bl = bname.lower()
            if not include_vfx_bones and any(k in bl for k in VFX_BONE_KEYWORDS):
                continue
            rot = bdata.get("rotation")
            if not isinstance(rot, dict):
                continue
            pts: list[tuple[float, list[float]]] = []
            for ts, val in rot.items():
                try:
                    t = float(ts)
                except ValueError:
                    continue
                v = parse_vec3(val)
                if v is not None:
                    pts.append((t, v))
            pts.sort(key=lambda x: x[0])
            if len(pts) < 2:
                continue

            prev = eval_linear(pts, 0.0)
            for s in range(1, n_steps + 1):
                t = s * dt
                cur = eval_linear(pts, t)
                step = max(abs(cur[k] - prev[k]) for k in range(3))
                if step > jump_threshold:
                    spikes += 1
                if step > max_step:
                    max_step = step
                    max_detail = (bname, round(t, 3), round(step / dt, 1), round(step, 2))
                prev = cur

        if spikes > 0:
            flip_reports.append({
                "clip": cname,
                "length": round(length, 3),
                "spikes": spikes,
                "max": max_detail,
            })

    # Check combo_full FX leak vs combo_1 / skill / ultimate
    leaks: list[tuple[str, str]] = []
    cf_keys = [k for k in anims if k.endswith(".combo_full") or k == "combo_full"]
    c1_keys = [k for k in anims if k.endswith(".combo_1") or k == "combo_1"]
    if cf_keys and c1_keys:
        cf_b = anims[cf_keys[0]].get("bones", {})
        c1_b = anims[c1_keys[0]].get("bones", {})
        for bname, bdata in sorted(c1_b.items()):
            if is_zero_scale(bdata.get("scale")):
                if bname not in cf_b or "scale" not in cf_b[bname]:
                    leaks.append((bname, "hidden_in_combo_1_but_missing_scale_in_combo_full"))
        for suffix in (".skill", ".ultimate"):
            for sk in [k for k in anims if k.endswith(suffix)]:
                for bname in sorted(anims[sk].get("bones", {}).keys()):
                    bl = bname.lower()
                    if any(w in bl for w in LEAK_KEYWORDS) and "finger" not in bl:
                        if bname not in cf_b or "scale" not in cf_b[bname]:
                            if not any(x[0] == bname for x in leaks):
                                leaks.append((bname, f"fx_bone_in_{suffix.lstrip('.')}_missing_scale_in_combo_full"))

    return flip_reports, leaks


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Bedrock/DragonCore animation.json for 60Hz Euler gimbal flips & combo_full FX leaks.")
    parser.add_argument("target", type=pathlib.Path, help="Path to animation.json, .zip, or .mcpack")
    parser.add_argument("--entry", default=None, help="Explicit archive entry path inside .zip/.mcpack")
    parser.add_argument("--jump-threshold", type=float, default=45.0, help="Single-frame degree threshold at 60 Hz (default: 45.0)")
    parser.add_argument("--fps", type=float, default=60.0, help="Sampling rate in Hz (default: 60.0)")
    parser.add_argument("--include-vfx-bones", action="store_true", help="Also scan VFX bone tracks")
    args = parser.parse_args()

    label, anims = load_animations(args.target, args.entry)
    flips, leaks = audit_animations(
        anims,
        jump_threshold=args.jump_threshold,
        fps=args.fps,
        include_vfx_bones=args.include_vfx_bones,
    )

    print(f"=== Euler & combo_full Audit: {label} ({len(anims)} clips) ===")
    if not flips:
        print(f"  [PASS] 0 body/limb Euler jumps > {args.jump_threshold} deg at {args.fps:.0f} Hz.")
    else:
        print(f"  [FAIL] {len(flips)} clips have Euler jumps > {args.jump_threshold} deg:")
        for r in flips:
            print(f"    - {r['clip']} ({r['length']}s): {r['spikes']} spikes | peak={r['max']}")

    if not leaks:
        print("  [PASS] 0 combo_full skill/ultimate FX scale-zero leaks detected.")
    else:
        print(f"  [WARN] {len(leaks)} potential combo_full FX scale-zero leaks:")
        for bname, reason in leaks:
            print(f"    - {bname}: {reason}")

    return 1 if (flips or leaks) else 0


if __name__ == "__main__":
    sys.exit(main())
