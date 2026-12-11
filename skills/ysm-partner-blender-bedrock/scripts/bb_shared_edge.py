#!/usr/bin/env python3
"""Clean-room Shared-Edge Rotated Cube Solver & Seam Auditor for Bedrock `.bbmodel`.

Enables direct low-cube `.bbmodel` authoring (without a Blender intermediate pass)
by constructing adjacent rotated cubes (curved hair locks, sleeves, skirts, boots,
articulated fingers) that share an exact geometric edge `P0 -> P1` in world/parent
space, and auditing saved `.bbmodel` files for actual transformed edge-seam error.

Rotation convention:
    Blockbench Bedrock uses intrinsic XYZ / extrinsic ZYX Euler angles:
    R(rx, ry, rz) = Rz(rz) @ Ry(ry) @ Rx(rx)  (degrees, right-handed Y-up).

Usage:
    # 1. Solve a rotated cube starting from shared edge P0->P1:
    python3 bb_shared_edge.py solve \\
        --p0 0,20,4 --p1 2,20,4 \\
        --along 0,-1,0.35 --inward 0,0,-1 \\
        --length 4.0 --thickness 1.2

    # 2. Audit declared shared-edge pairs on a saved `.bbmodel`:
    python3 bb_shared_edge.py audit model.bbmodel --pairs seams.json --tol 0.03
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
from typing import Any


Vec3 = tuple[float, float, float]
Mat3 = tuple[Vec3, Vec3, Vec3]


def v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def v_len(a: Vec3) -> float:
    return math.sqrt(v_dot(a, a))


def v_norm(a: Vec3) -> Vec3:
    n = v_len(a)
    if n <= 1e-12:
        raise ValueError("Zero-length vector cannot be normalized.")
    return (a[0] / n, a[1] / n, a[2] / n)


def v_dist(a: Vec3, b: Vec3) -> float:
    return v_len(v_sub(a, b))


def mat_mul_vec(m: Mat3, v: Vec3) -> Vec3:
    return (v_dot(m[0], v), v_dot(m[1], v), v_dot(m[2], v))


def mat_mul(a: Mat3, b: Mat3) -> Mat3:
    bt = (
        (b[0][0], b[1][0], b[2][0]),
        (b[0][1], b[1][1], b[2][1]),
        (b[0][2], b[1][2], b[2][2]),
    )
    return (
        (v_dot(a[0], bt[0]), v_dot(a[0], bt[1]), v_dot(a[0], bt[2])),
        (v_dot(a[1], bt[0]), v_dot(a[1], bt[1]), v_dot(a[1], bt[2])),
        (v_dot(a[2], bt[0]), v_dot(a[2], bt[1]), v_dot(a[2], bt[2])),
    )


def euler_zyx_to_mat(rot_deg: Vec3) -> Mat3:
    """Return R = Rz(rz) @ Ry(ry) @ Rx(rx) matching Blockbench Bedrock Euler."""
    rx, ry, rz = (math.radians(a) for a in rot_deg)
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    return (
        (cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
        (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
        (-sy, cy * sx, cy * cx),
    )


def mat_to_euler_zyx(m: Mat3) -> Vec3:
    """Decompose orthonormal R = Rz(rz) @ Ry(ry) @ Rx(rx) into degrees."""
    r20 = max(-1.0, min(1.0, m[2][0]))
    ry = math.asin(-r20)
    cy = math.cos(ry)
    if abs(cy) > 1e-7:
        rx = math.atan2(m[2][1], m[2][2])
        rz = math.atan2(m[1][0], m[0][0])
    else:
        # Gimbal lock at |ry| == 90 deg
        rx = math.atan2(-m[1][2], m[1][1])
        rz = 0.0
    return (math.degrees(rx), math.degrees(ry), math.degrees(rz))


def parse_vec3_arg(raw: str) -> Vec3:
    parts = [float(x.strip()) for x in raw.split(",")]
    if len(parts) != 3:
        raise ValueError(f"Expected x,y,z vector, got: {raw}")
    return (parts[0], parts[1], parts[2])


def solve_shared_edge_cube(
    p0: Vec3,
    p1: Vec3,
    along_hint: Vec3,
    inward_hint: Vec3,
    length: float,
    thickness: float,
) -> dict[str, Any]:
    """Construct a Bedrock cube whose outer leading edge is exactly P0 -> P1.

    Local frame assignment:
    - Local +X: shared edge direction `P0 -> P1` (width = |P1 - P0|)
    - Local +Y: projection of `along_hint` orthogonal to X (segment length)
    - Local +Z: inward thickness axis `X × Y` oriented along `inward_hint`
    Pivot `origin` is placed at the midpoint of the shared edge so the cube's
    leading edge stays invariant under subtle pitch adjustments.
    """
    if length <= 0 or thickness <= 0:
        raise ValueError("length and thickness must be positive.")

    edge_vec = v_sub(p1, p0)
    width = v_len(edge_vec)
    if width <= 1e-6:
        raise ValueError("Shared edge P0 and P1 must be distinct points.")

    ex = v_norm(edge_vec)
    along_proj = v_sub(along_hint, v_scale(ex, v_dot(along_hint, ex)))
    ey = v_norm(along_proj)
    ez = v_norm(v_cross(ex, ey))

    # Orient local +Z toward inward_hint while keeping right-handed det(R) = +1
    if v_dot(ez, inward_hint) < 0:
        # Flip both X and Z (keeps right-handedness; swaps P0<->P1 along local X)
        ex = v_scale(ex, -1.0)
        ez = v_scale(ez, -1.0)

    # Rotation matrix columns are [ex, ey, ez]
    rot_mat: Mat3 = (
        (ex[0], ey[0], ez[0]),
        (ex[1], ey[1], ez[1]),
        (ex[2], ey[2], ez[2]),
    )
    rot_deg = mat_to_euler_zyx(rot_mat)

    origin = v_scale(v_add(p0, p1), 0.5)
    c_from = (origin[0] - width * 0.5, origin[1], origin[2])
    c_to = (origin[0] + width * 0.5, origin[1] + length, origin[2] + thickness)

    # Verify reconstructed world corners of the shared edge
    r_check = euler_zyx_to_mat(rot_deg)
    local_a = (-width * 0.5, 0.0, 0.0)
    local_b = (width * 0.5, 0.0, 0.0)
    world_a = v_add(origin, mat_mul_vec(r_check, local_a))
    world_b = v_add(origin, mat_mul_vec(r_check, local_b))
    err = min(
        max(v_dist(world_a, p0), v_dist(world_b, p1)),
        max(v_dist(world_a, p1), v_dist(world_b, p0)),
    )

    return {
        "from": [round(v, 4) for v in c_from],
        "to": [round(v, 4) for v in c_to],
        "origin": [round(v, 4) for v in origin],
        "rotation": [round(v, 4) for v in rot_deg],
        "dimensions": {"width": round(width, 4), "length": round(length, 4), "thickness": round(thickness, 4)},
        "verified_edge_endpoints": [[round(v, 4) for v in world_a], [round(v, 4) for v in world_b]],
        "max_endpoint_error": round(err, 6),
    }


CUBE_EDGE_PAIRS = (
    (0, 1), (2, 3), (4, 5), (6, 7),
    (0, 2), (1, 3), (4, 6), (5, 7),
    (0, 4), (1, 5), (2, 6), (3, 7),
)


def cube_world_corners(cube: dict[str, Any], parent_chain: list[dict[str, Any]]) -> list[Vec3]:
    """Compute the 8 world-space corners of a `.bbmodel` cube under static parent groups."""
    x0, y0, z0 = (float(v) for v in cube["from"])
    x1, y1, z1 = (float(v) for v in cube["to"])
    inflate = float(cube.get("inflate", 0.0) or 0.0)
    x0, y0, z0 = x0 - inflate, y0 - inflate, z0 - inflate
    x1, y1, z1 = x1 + inflate, y1 + inflate, z1 + inflate

    corners: list[Vec3] = [
        (x0, y0, z0), (x1, y0, z0), (x0, y1, z0), (x1, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x0, y1, z1), (x1, y1, z1),
    ]

    # Apply cube's own rotation around cube origin
    c_orig = tuple(float(v) for v in cube.get("origin", [0.0, 0.0, 0.0]))
    c_rot = tuple(float(v) for v in cube.get("rotation", [0.0, 0.0, 0.0]))
    if any(abs(a) > 1e-9 for a in c_rot):
        rm = euler_zyx_to_mat(c_rot)
        corners = [v_add(c_orig, mat_mul_vec(rm, v_sub(p, c_orig))) for p in corners]

    # Apply parent group rotations from innermost parent out to root
    for grp in reversed(parent_chain):
        g_orig = tuple(float(v) for v in grp.get("origin", [0.0, 0.0, 0.0]))
        g_rot = tuple(float(v) for v in grp.get("rotation", [0.0, 0.0, 0.0]))
        if any(abs(a) > 1e-9 for a in g_rot):
            rm = euler_zyx_to_mat(g_rot)
            corners = [v_add(g_orig, mat_mul_vec(rm, v_sub(p, g_orig))) for p in corners]

    return corners


def build_parent_chains(model: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    groups_by_uuid = {g["uuid"]: g for g in model.get("groups", []) if isinstance(g, dict) and "uuid" in g}
    chains: dict[str, list[dict[str, Any]]] = {}

    def walk(nodes: list[Any], stack: list[dict[str, Any]]) -> None:
        for node in nodes:
            if isinstance(node, str):
                chains[node] = list(stack)
            elif isinstance(node, dict):
                uid = node.get("uuid")
                grp = groups_by_uuid.get(uid, node)
                walk(node.get("children", []), stack + [grp])

    walk(model.get("outliner", []), [])
    return chains


def best_shared_edge_error(corners_a: list[Vec3], corners_b: list[Vec3]) -> dict[str, Any]:
    best_err = float("inf")
    best_info: dict[str, Any] = {}
    for ea0, ea1 in CUBE_EDGE_PAIRS:
        pa0, pa1 = corners_a[ea0], corners_a[ea1]
        for eb0, eb1 in CUBE_EDGE_PAIRS:
            pb0, pb1 = corners_b[eb0], corners_b[eb1]
            d_same = max(v_dist(pa0, pb0), v_dist(pa1, pb1))
            d_flip = max(v_dist(pa0, pb1), v_dist(pa1, pb0))
            err = min(d_same, d_flip)
            if err < best_err:
                best_err = err
                best_info = {
                    "edge_a_corners": [ea0, ea1],
                    "edge_b_corners": [eb0, eb1],
                    "edge_a_world": [[round(v, 4) for v in pa0], [round(v, 4) for v in pa1]],
                    "edge_b_world": [[round(v, 4) for v in pb0], [round(v, 4) for v in pb1]],
                    "max_endpoint_error": round(err, 5),
                }
    return best_info


def cmd_solve(args: argparse.Namespace) -> int:
    res = solve_shared_edge_cube(
        parse_vec3_arg(args.p0),
        parse_vec3_arg(args.p1),
        parse_vec3_arg(args.along),
        parse_vec3_arg(args.inward),
        args.length,
        args.thickness,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    model = json.loads(args.model.read_text(encoding="utf-8"))
    pairs_spec = json.loads(args.pairs.read_text(encoding="utf-8"))
    pairs = pairs_spec["pairs"] if isinstance(pairs_spec, dict) and "pairs" in pairs_spec else pairs_spec

    by_uuid = {e["uuid"]: e for e in model.get("elements", []) if e.get("type", "cube") == "cube"}
    by_name = {e["name"]: e for e in model.get("elements", []) if e.get("type", "cube") == "cube" and "name" in e}
    chains = build_parent_chains(model)

    def resolve_cube(key: str) -> dict[str, Any]:
        if key in by_uuid:
            return by_uuid[key]
        if key in by_name:
            return by_name[key]
        raise KeyError(f"Cube not found by uuid or name: {key}")

    results = []
    failures = []
    for entry in pairs:
        a_key = entry["a"] if isinstance(entry, dict) else entry[0]
        b_key = entry["b"] if isinstance(entry, dict) else entry[1]
        label = entry.get("label", f"{a_key} <-> {b_key}") if isinstance(entry, dict) else f"{a_key} <-> {b_key}"
        tol = float(entry.get("tol", args.tol)) if isinstance(entry, dict) else args.tol

        ca = resolve_cube(a_key)
        cb = resolve_cube(b_key)
        wa = cube_world_corners(ca, chains.get(ca["uuid"], []))
        wb = cube_world_corners(cb, chains.get(cb["uuid"], []))
        info = best_shared_edge_error(wa, wb)
        passed = info["max_endpoint_error"] <= tol
        rec = {
            "label": label,
            "a": {"uuid": ca["uuid"], "name": ca.get("name")},
            "b": {"uuid": cb["uuid"], "name": cb.get("name")},
            "tol": tol,
            "passed": passed,
            **info,
        }
        results.append(rec)
        if not passed:
            failures.append(f"{label}: seam error {info['max_endpoint_error']} > tol {tol}")

    report = {
        "model": str(args.model),
        "total_pairs": len(results),
        "passed": len(failures) == 0,
        "failures": failures,
        "results": results,
    }
    if args.report:
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if not failures else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Clean-room Shared-Edge Rotated Cube Solver & Seam Auditor.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("solve", help="Compute Bedrock cube transform from shared edge P0->P1.")
    sp.add_argument("--p0", required=True, help="First endpoint x,y,z of shared edge.")
    sp.add_argument("--p1", required=True, help="Second endpoint x,y,z of shared edge.")
    sp.add_argument("--along", required=True, help="Direction vector x,y,z along segment outer face.")
    sp.add_argument("--inward", required=True, help="Inward thickness direction vector x,y,z.")
    sp.add_argument("--length", type=float, required=True, help="Segment length along outer face.")
    sp.add_argument("--thickness", type=float, required=True, help="Inward thickness.")
    sp.set_defaults(func=cmd_solve)

    sa = sub.add_parser("audit", help="Audit declared shared-edge cube pairs in a saved .bbmodel.")
    sa.add_argument("model", type=pathlib.Path, help="Path to saved .bbmodel file.")
    sa.add_argument("--pairs", type=pathlib.Path, required=True, help="JSON file listing cube pairs to audit.")
    sa.add_argument("--tol", type=float, default=0.03, help="Default max endpoint error tolerance (model units).")
    sa.add_argument("--report", type=pathlib.Path, help="Optional JSON output report path.")
    sa.set_defaults(func=cmd_audit)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
