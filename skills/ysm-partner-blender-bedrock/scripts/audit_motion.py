"""Read-only structural and timeline comparison for two Blockbench projects."""
import argparse
import hashlib
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_bytes())


def structure(model):
    groups = {g["uuid"]: g["name"] for g in model["groups"]}
    elements = {e["uuid"] for e in model["elements"]}
    if len(groups) != len(model["groups"]) or len(elements) != len(model["elements"]):
        raise ValueError("Duplicate element or group identifier")
    found_groups, found_elements = set(), set()

    def visit(children):
        for item in children:
            if isinstance(item, str):
                if item not in elements or item in found_elements:
                    raise ValueError(f"Missing or multiply bound element {item}")
                found_elements.add(item)
            else:
                uid = item["uuid"]
                if uid not in groups or uid in found_groups:
                    raise ValueError(f"Missing or multiply bound group {uid}")
                found_groups.add(uid)
                visit(item["children"])

    visit(model["outliner"])
    if found_elements != elements or found_groups != set(groups):
        raise ValueError("The outliner does not own all elements and groups")
    return groups


def particle_asset(data, project, portable):
    raw = data.get("file")
    if not raw:
        return None
    rel = Path(raw)
    path = (project.parent / rel).resolve()
    if portable and (rel.is_absolute() or not path.is_relative_to(project.parent.resolve())):
        raise ValueError(f"Particle file outside delivery: {raw}")
    particle = load(path)["particle_effect"]
    description = particle["description"]
    texture = description["basic_render_parameters"].get("texture")
    pixels = None
    if texture:
        if portable and Path(texture).is_absolute():
            raise ValueError(f"Absolute particle texture path: {texture}")
        rp = path.parent.parent.resolve()
        texpath = (rp / (texture if texture.endswith(".png") else texture + ".png")).resolve()
        if (portable and not texpath.is_relative_to(rp)) or not texpath.is_file():
            raise ValueError(f"Missing or external particle texture {texpath}")
        pixels = hashlib.sha256(texpath.read_bytes()).hexdigest()
    return description["identifier"], pixels



def contract(model, project, portable):
    result = {}
    for anim in model.get("animations", []):
        name = anim["name"]
        if name in result:
            raise ValueError(f"Duplicate animation {name}")
        events = []
        locators = {e["name"] for e in model["elements"] if e["type"] == "locator"}
        for track in anim["animators"].values():
            if track["type"] != "effect":
                continue
            for key in track["keyframes"]:
                payload = []
                for data in key["data_points"]:
                    point = {k: v for k, v in data.items() if k != "file"}
                    if key["channel"] == "particle":
                        locator = data.get("locator")
                        if portable and locator and locator not in locators:
                            raise ValueError(f"Unknown particle locator in {name}: {locator}")
                        point["resource_id"] = particle_asset(data, project, portable)
                    payload.append(point)
                events.append((key["channel"], key["time"], payload))
        result[name] = (anim["length"], anim["loop"], anim.get("snapping"), events)
    return result


def audit(source, target):
    old, new = load(source), load(target)
    groups = structure(new)
    before, after = contract(old, source, False), contract(new, target, True)
    changed = [key for key in sorted(set(before) | set(after)) if before.get(key) != after.get(key)]
    if changed:
        raise ValueError(f"Animation contract differs for {changed}")
    particles = set()
    for anim in new.get("animations", []):
        for uid, track in anim["animators"].items():
            if track["type"] == "bone" and groups.get(uid) != track.get("name"):
                raise ValueError(f"Unbound animator in {anim['name']} / {track.get('name')}")
            for key in track.get("keyframes", []):
                for data in key.get("data_points", []):
                    if key["channel"] != "particle" or not data.get("file"):
                        continue
                    path = target.parent / data["file"]
                    particles.add(path)
    return {"animations": len(after), "bones": len(groups), "particle_files": len(particles)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("target", type=Path)
    args = cli.parse_args()
    print(json.dumps(audit(args.source, args.target), ensure_ascii=False))
