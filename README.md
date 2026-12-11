# Minecraft YSM / DragonCore Character & Combat VFX Skills

A pair of production-tested AI Agent Skills for building high-craft Minecraft RPG character models (`Yes Steve Model` / `DragonCore` / `Bedrock .bbmodel`), 29-clip combat animations (with seamless 4-hit `combo_full` chains), and *Arknights: Endfield*-style translucent two-layer WorldFX.

---

## Included Skills

| Skill | Directory | Role & Focus |
|---|---|---|
| **YSM Partner Blender → Bedrock Engine** | [`skills/ysm-partner-blender-bedrock/`](./skills/ysm-partner-blender-bedrock/) | **3D Execution Workflow (Codex / Modeling Agent)**: Blender voxel whitebox & painted master → articulated 5-finger hands & 0px closed-eye sclera → low-cube rotated/thin-plate `.bbmodel` conversion → 29-clip runtime compression + `story_pack` split → Blockbench native round-trip & DragonCore/Bedrock packaging (`4` executable audit/export scripts included). |
| **YSM Partner Art Director, Endfield VFX & QA Audit** | [`skills/ysm-partner-art-director-vfx/`](./skills/ysm-partner-art-director-vfx/) | **Art Direction, Combat VFX & QA Workflow (Orchestrator / Review Agent)**: *Arknights: Endfield* translucent two-layer VFX design (3-tier alpha hierarchy, ≥50% 5-block target contrast, 6-star arena density, off-body invariance), strict visual/mathematical QA gates (4× face/hair/skin RGB, 2-Bone IK grip, 4-angle hem clearance, 60 Hz Euler gimbal-flip "鬼畜" scan, `combo_full` zero-leak gate), and versioned asset handoff (`scan_euler_gimbal_flips.py` included). |

---

## End-to-End Collaborative Workflow

```text
Reference YSM 4-View + Combat/VFX Design Book
        │
        ▼
[ysm-partner-blender-bedrock]  Stage 1: Blender Voxel Whitebox & Painted Master
        │                      (5-finger hands, 0px ±45° blink, exact skin RGB & silhouette)
        ▼
[ysm-partner-art-director-vfx] Gate 1: 4× Zoom Face/Hair/Skin RGB & Boot/Shoulder Visual Audit
        │
        ▼
[ysm-partner-blender-bedrock]  Stage 2: Low-Cube Rotated/Thin-Plate .bbmodel + 29 Clips (`combo_full`)
        │                      + Translucent Two-Layer WorldFX + RDP Compression (≤ 3.5 MiB)
        ▼
[ysm-partner-art-director-vfx] Gate 2: Close-Up VFX-OFF Choreography + 2-Bone IK Grip + 4-Angle Hem
        │                      + ≥50% 5m Target Contrast + 60Hz Euler Scan + combo_full Zero-Leak Check
        ▼
Versioned Delivery Package (`v01` .bbmodel, skins, previews, WorldFX zip, mcpack, contract JSON, specs)
```

---

## Quick Installation

### For Codex (`~/.codex/skills/`)
```bash
cp -r skills/ysm-partner-blender-bedrock ~/.codex/skills/
```

### For Antigravity / Gemini / Claude Agent Skills (`~/.gemini/config/skills/` or your agent's skill root)
```bash
cp -r skills/ysm-partner-art-director-vfx ~/.gemini/config/skills/
```

### Standalone QA & Compression Scripts
```bash
# 1. Audit Blender whitebox & whitebox↔painted topology parity
blender -b whitebox.blend --python-exit-code 1 -P skills/ysm-partner-blender-bedrock/scripts/audit_whitebox.py -- --pair painted.blend

# 2. Compress runtime .bbmodel to 29 core clips (incl. combo_full) + split story_pack
python3 skills/ysm-partner-blender-bedrock/scripts/compress_bb_animations.py input.bbmodel --out ./out_dir --split-story --contract contract.json

# 3. Independent 60 Hz Euler gimbal-flip & combo_full FX-leak scan
python3 skills/ysm-partner-art-director-vfx/scripts/scan_euler_gimbal_flips.py path/to/runpack.zip
```
