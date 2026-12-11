"""Run inside Blender on the actual saved whitebox. Optional --pair checks its colored counterpart."""
import argparse
import hashlib
from collections import Counter
import json
import sys
from pathlib import Path
import bpy
import numpy as np


def matte_white(material):
    def neutral(color):
        rgb = np.array(color[:3], dtype=float)
        return min(rgb) > .14 and max(rgb)-min(rgb) < .19
    if not material.use_nodes:
        return neutral(material.diffuse_color) and material.roughness >= .45 and material.metallic < .25
    active = next((n for n in material.node_tree.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)
    if not active or not active.inputs['Surface'].is_linked:
        return False
    if active.inputs['Volume'].is_linked or active.inputs['Displacement'].is_linked:
        return False
    shader = active.inputs['Surface'].links[0].from_node
    if shader.type not in {'BSDF_PRINCIPLED','BSDF_DIFFUSE'}:
        return False
    base = shader.inputs.get('Base Color') or shader.inputs.get('Color')
    if not base or base.is_linked or not neutral(base.default_value):
        return False
    for socket, minimum, maximum in [('Roughness',.45 if shader.type == 'BSDF_PRINCIPLED' else 0,1),('Metallic',0,.25),('Transmission Weight',0,.01),('Emission Strength',0,.01)]:
        term = shader.inputs.get(socket)
        if term and (term.is_linked or not minimum <= term.default_value <= maximum):
            return False
    normal = shader.inputs.get('Normal')
    alpha = shader.inputs.get('Alpha')
    return not (normal and normal.is_linked) and not (alpha and (alpha.is_linked or alpha.default_value < .999))


def inspect_model(check_materials=False):
    entries = {}
    bad = []
    materials = set()
    for obj in sorted(bpy.context.scene.objects, key=lambda o: o.name):
        if obj.hide_render:
            continue
        if obj.type != 'MESH':
            if obj.type in {'CURVE','CURVES','SURFACE','META','FONT','VOLUME','POINTCLOUD','GREASEPENCIL','GPENCIL'} or obj.instance_type != 'NONE':
                bad.append([obj.name,['renderable non-mesh geometry or instance']])
            continue
        mesh = obj.data
        reasons = []
        verts = np.array([tuple(obj.matrix_world @ v.co) for v in mesh.vertices])
        if mesh.shape_keys and any(not k.mute and abs(k.value) > 1e-6 for k in list(mesh.shape_keys.key_blocks)[1:]):
            reasons.append('active shape deformation')
        if obj.modifiers or any(p.use_smooth for p in mesh.polygons):
            reasons.append('modifier or smooth surface')
        if (len(verts), len(mesh.edges), len(mesh.polygons)) != (8, 12, 6):
            reasons.append('requires 8 vertices, 12 edges and 6 faces')
        if any(len(f.vertices) != 4 for f in mesh.polygons):
            reasons.append('non-quad face')
        faces = [list(f.vertices) for f in mesh.polygons]
        oriented = Counter((a,b) for f in faces for a,b in zip(f, f[1:]+f[:1]))
        if len({frozenset(f) for f in faces}) != len(faces) or any(count != 1 or oriented[b,a] != 1 for (a,b),count in oriented.items()):
            reasons.append('duplicate, open, or inconsistent faces')
        if check_materials:
            if not len(obj.material_slots) or any(f.material_index >= len(obj.material_slots) or
                    not obj.material_slots[f.material_index].material or not matte_white(obj.material_slots[f.material_index].material) for f in mesh.polygons):
                reasons.append('requires a single opaque matte neutral surface on every rendered face')
        if not reasons:
            adjacency = {i: [] for i in range(8)}
            for e in mesh.edges:
                a, b = e.vertices
                adjacency[a].append(b)
                adjacency[b].append(a)
            for i, adjacent in adjacency.items():
                if len(adjacent) != 3:
                    reasons.append('cuboid edge incidence')
                    break
                edges = verts[adjacent] - verts[i]
                lens = np.linalg.norm(edges, axis=1)
                if min(lens) <= 1e-5:
                    reasons.append('zero volume')
                    break
                triad = edges / lens[:, None]
                if np.max(abs(triad @ triad.T - np.eye(3))) > 0.001:
                    reasons.append('shear or taper')
                    break
        materials.update(s.material.name for s in obj.material_slots if s.material)
        if reasons:
            bad.append([obj.name, reasons])
        digest = hashlib.sha256(verts.round(6).astype('<f8').tobytes())
        for f in mesh.polygons:
            digest.update(np.array(f.vertices, dtype='<i4').tobytes())
        entries[obj.name] = digest.hexdigest()
    return entries, bad, materials


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pair', type=Path)
    cli.add_argument('--out', type=Path)
    args = cli.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    white, bad, materials = inspect_model(check_materials=True)
    summary = {'whitebox_parts': len(white), 'invalid': len(bad), 'examples': bad[:5],
               'white_materials': sorted(materials)}
    ok = bool(white) and not bad and len(materials) == 1
    if args.pair:
        bpy.ops.wm.open_mainfile(filepath=str(args.pair.resolve()))
        colored, bad_color, _ = inspect_model()
        summary['same_meshes_and_topology'] = colored == white
        summary['colored_invalid'] = len(bad_color)
        ok = ok and colored == white and not bad_color
    if args.out:
        args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False))
    if not ok:
        raise ValueError('白模形体或白模/上色同源核验失败')
