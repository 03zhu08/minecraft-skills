# Visual & Mathematical QA Audit Checklist (YSM / DragonCore / Bedrock)

Never approve a model or animation from high-level summary metrics (like coarse OBB=0) or tiny distant wide-angle frames alone. Every failure mode listed below actually occurred in production and is now a permanent hard gate.

---

## 1. Stage 1 — Static Low-Cube `.bbmodel` Audit (Blender-Free Default, Before Rigging/Animation)

| Gate | How to Verify | Reject Immediately If... |
|---|---|---|
| **Round-1 Native Blockbench + 50% Overlay Fidelity Gate** | Render via `render_bb_4view.cjs`, then run `compare_4view_fidelity.py` (`stage1_fidelity_report.json` + 50% blue/green contour overlay in `stage1_fidelity_sheet.jpg`) | Any view Silhouette IoU `< 0.80`; 16-slice width/depth profile MAE `> 0.035`; visible blue/green contour drift on jaw/hair/boots; side boot-arch interior holes `> 0 px`; native rendered face skin `ΔRGB > 18` |
| **Shared-Edge Seam Integrity** | Run `bb_shared_edge.py audit model.bbmodel --pairs seams.json --tol 0.03` + inspect side close-up | Curved hair locks, sleeves, skirts, or trims show seam endpoint error `> 0.03`, bright side gaps, or inward corner bulges |
| **4× Face, Gaze & Hair Zoom** | Crop reference 4-view and model front/35° head to identical scale side-by-side at 4× zoom | Flat wide "pancake" jaw; cheek locks sitting behind cheekbones instead of framing the face; small washed-out eyes with excessive bright white sclera (iris should occupy ~75%–80% of eye socket); buried/droopy eyebrows; messy slanted hair slabs causing jagged black seams; wrong color patches bleeding onto the opposite hair half |
| **YSM Pixel Texture Style & Skin RGB** | Inspect rendered texture craft & sample median/p75/p90 RGB of face, forearm, and shin vs reference 4-view | Flat solid-color voxel slabs lacking 3–4 tone hair highlight bands, cloth folds, or collar/belt/hem AO (`-18%~-28%`); inconsistent texel density or blurry filtering; rendered skin drifts >10–15 brightness levels darker/yellower than reference (`ΔRGB > 18`) |
| **Articulated 5-Finger Hands** | Dedicated close-up panel of left & right palms/fingers | Solid single-cube/mitten hands; missing independent thumb or 4 distinct fingers; fingerless glove too thin/short |
| **Shoulders, Limbs & Proportions** | Compare front & side width-to-height profiles against reference (head width, side hair depth, chest depth, thigh depth, boot length) | Paper-thin side torso (`0.09 H` instead of `0.15–0.16 H`); flat horizontal bridge shoulders with bright armpit gap (`> 0` gap rows) |
| **Boot Geometry & Arch Seal** | Dedicated front, side, and rear-3/4 close-up of boots | Tall featureless black rain-boot tubes instead of reference boot height/toe/sole; **vertical hollow background gap** visible through midfoot arch in side view (`0` transparent interior pixels required!) |
| **Whitebox ↔ Painted Parity** | Run `audit_whitebox.py --pair` on `.blend` files | Part count, mesh topology, or world vertices differ between whitebox and colored master |
| **7-Bone Closed-Eye Sclera** | Replace sclera with pure magenta (`#FF00FF`); confirm open-eye positive count > 0, then check closed-eye at `-45°`, `0°`, `+45°` | Any closed-eye angle leaks `> 0 px` of magenta sclera (including anti-aliased edge bleed) |

---

## 2. Stage 2 & 3 — Bedrock `.bbmodel`, Motion & VFX Audit

| Gate | How to Verify | Reject Immediately If... |
|---|---|---|
| **Low-Cube Rotated/Thin-Plate Fit** | Inspect 4-view comparison (Reference vs Blender vs Static Bedrock) + cube count | Bloated small-block stacking; flat coarse solid-color voxel slabs lacking hand-painted folds/AO/bevels |
| **Close-Up VFX-OFF Choreography** | Inspect character-only close-up contact sheet (6 combat moves × 5 beats) + 1× VFX-OFF close-up GIF | Stiff mannequin standing throws; straight-leg T-Pose jumps; identical static silhouettes across `combo_1..4`; missing 2–3 frame Hitstop on heavy finishers |
| **2-Bone IK Weapon Grip & Arm-Torso Clips** | Measure palm-to-grip world distance across combat & idle close-ups | Hands cramped against chest while weapon floats detached (`> 0.20` model units); arm/sleeve intersecting torso/chin/head |
| **4-Angle Hem & Cloth Clearance** | Inspect `walk`, `run`, `dash`, `combo` from front, side, 3/4, and rear views | Boots/shins poking through skirt/robe hem or seam gaps even when coarse bone OBB reports `0` |
| **7-Bone Facial Rig Polarity** | Inspect EVERY row of the base & facial storyboard | `face_angry` looks `/ \` (worried) instead of `\ /` (fierce); `face_worry` looks `\ /`; double-eyelid z-fighting; `face_blink` sampled open |
| **60 Hz Euler Gimbal-Flip Scan ("鬼畜" Check)** | Run `scripts/scan_euler_gimbal_flips.py` on final exported `animation.json` / `.zip` | Any body/arm/hand/weapon bone exhibits `> 45°` single-frame jump at 60 Hz or `> 1,000 °/s` Euler flip spike (`|ry| ≈ ±90°` branch flip or timestamp rounding to `0.01s`) |
| **29 Core Runtime Clips & Size** | Verify clip list & file size on final `.bbmodel` + Blockbench native round-trip | Missing `combo_full` (must be 29 core runtime clips + separate `story_pack.animation.json`); runtime `.bbmodel` `> 3.5 MiB`; native round-trip mismatch |
| **Endfield Translucent VFX & Contrast** | Inspect 0–9m wide storyboard + EffectModel per-frame target contrast JSON | Opaque solid shields/domes/slabs; 5-block wireframe target contrast `< 50%` on any valid overlap frame; empty black floor inside 6-star ultimate; `> 0 px` terminal or daily residue |
| **`combo_full` Zero Skill/Ult Leak** | Run `scan_euler_gimbal_flips.py --check-combo-full` + live 3D viewer mid/end frame pixel diff | Skill/ultimate domes, lanterns, swordfall, or wind walls appearing during `combo_full` because non-combo `fx_world_*` / skill FX bones lacked explicit `scale: [0, 0, 0]` tracks |

---

## 3. Versioned Asset Delivery Standard (Shared Drive / Handoff)

When delivering finalized models & VFX to engineering:
1. **One folder per character** under `entities/human/<lowercase_game_id>/` (e.g. `wenrenzhaosha/`, `administrator/`, `xiaqitong/`).
2. **Versioned lowercase filenames** (`<id>_<content>_v<NN>.<ext>`, never use words like "final" / "new" / "fixed"; increment `v01 → v02` without overwriting old versions):
   - `<id>_model_v01.bbmodel` (29-clip runtime model)
   - `<id>_skin_v01.png` + `<id>_emissive_v01.png`
   - `<id>_preview_v01.png` (clean **Front + Side** comparison screenshot for every version)
   - `<id>_vfx_preview_v01.jpg` (combat 6-move VFX overview)
   - `<id>_vfx_runtime_v01.zip` (complete DragonCore entity + LDP `worldfx/` models/animations/textures + `integration_contract.json`)
   - `<id>_bedrock_v01.mcpack` (Bedrock/YSM resource pack)
   - `<id>_story_v01.json` (on-demand `story_pack.animation.json`)
   - `<id>_contract_v01.json` (standalone machine-readable `integration_contract.json`)
   - `<id>_design_spec_v01` (updated skill, motion & VFX design specification matching actual model state)
   - `<id>_handoff_v01` (engineering integration doc: entity keys, all animation IDs & durations, WorldFX event table, server-sync notes, offline vs live-test boundary)
   - `README` (line 1: character display name; followed by 6-column version table: `版本 | 日期 | 谁 | 改了什么 | 状态 | 同步到仓库的提交号`, with status in `进行中 / 定稿 / 废弃`)
3. **4-View Reference Turnarounds** go under `designs/` (e.g., `designs/partner_ysm_4views/<id>_turnaround_v01.png` + `README`).
4. **Always read back uploaded folders** after delivery to verify file count and completeness, and never publish private local paths or credentials in shared docs/chat.
