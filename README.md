# Minecraft YSM / DragonCore 角色建模与战斗 VFX 双端协作 Skills

一套经过实产打磨的双 Agent 协作 Skill，用于生产 Minecraft RPG 角色模型（`Yes Steve Model` / `DragonCore` / `Bedrock .bbmodel`）、29 条标准战斗与剧情动作（含无缝四连 `combo_full`），以及《明日方舟：终末地》风格的半透明双层战斗 VFX（本体近身光效 + 独立离体 WorldFX）。

---

## 协作模式与各自职能（用户 → Gemini 细化排单 → ChatGPT 执行）

这套工作流采用 **「前场统筹 + 后场执行」** 的双 Agent 分工，避免同一模型“既当运动员又当裁判”：

- **用户只需要跟 Gemini 沟通**（给参考图、提想法、看阶段审图拍板、给口语化修改意见，例如“战技不够酷炫”“眼神不对”“手臂在鬼畜”）；
- **Gemini 负责把用户的口语需求细化成精准可执行的工程提示词，按阶段排单给 ChatGPT（Codex），并在每轮产出后独立看图、跑脚本严审、达标再向用户汇报**；
- **ChatGPT（Codex）不直接和用户反复拉扯需求，专注按 Gemini 细化好的任务单高强度完成 3D 建模、贴图、绑骨、动作、VFX 制作与打包**。

| 端侧 | 装载 Skill | 核心职能定位 | 具体职责边界 |
|---|---|---|---|
| **Gemini 端**<br>（Antigravity / Gemini CLI） | [`skills/ysm-partner-art-director-vfx/`](./skills/ysm-partner-art-director-vfx/) | **需求翻译与提示词细化 / 美术总监 / VFX 规范制定 / 独立 QA / 排单总控** | 1. **细化用户提示词并排单给 ChatGPT**：把用户的简短/口语要求拆解为可落地的阶段任务书（补齐参考图路径、角色职业与玩法契约、数值阈值、必改部位与禁止回归项），按阶段派单给 ChatGPT 并跟进进度。<br>2. **定美术与《终末地》VFX 标准**：编写角色动作与《终末地》半透明双层 VFX 设计书（三层光学透明度分级、5 格目标对比度 ≥ 50%、3D 实体打击物、六星大招四层空间密度）。<br>3. **独立视觉 + 数学 QA 严审与打回**：不轻信自报指标，亲自看 50% 蓝绿叠图、4× 脸发/眼神放大、近景无特效武打、2-Bone IK 握持与 4 视角衣摆；运行 `scan_euler_gimbal_flips.py` 抓 60 Hz 欧拉万向锁“鬼畜”抖动与 `combo_full` 技能残留；有问题写成精准返工单打回 ChatGPT。<br>4. **阶段卡点汇报与最终交接**：阶段一造型完成后暂停请用户拍板；终验通过后收口 `v01` 齐套资产、更新设计说明书与工程交接单。 |
| **ChatGPT / Codex 端**<br>（Codex CLI / Agent） | [`skills/ysm-partner-blender-bedrock/`](./skills/ysm-partner-blender-bedrock/) | **3D 建模（免 Blender 直出 `.bbmodel`）/ 绑骨动画 / VFX 实现 / 打包执行引擎** | 1. **按 Gemini 排单执行阶段一（默认免 Blender 直出静态 `.bbmodel`）**：按四视图量尺取色，用正交阶梯体素做头脸、用 `bb_shared_edge.py` 共边旋转 Cube 做弯发/衣袖/裙摆（接缝误差 `≤ 0.03`），配五指分指双手、封实短靴与世界空间连续逐面像素贴图（含 3–4 阶明暗与 AO）；提交前先跑 `render_bb_4view.cjs` + `compare_4view_fidelity.py` 自检过关（如需保留 Blender 白模流程仍可按需启用）。<br>2. **按 Gemini 排单执行阶段二（同一工程加动作与双层 VFX）**：直接在已审静态 `.bbmodel` 上零损耗落位 7 骨 0 px 闭眼表情、29 条常驻动作（含无缝 `combo_full`）、4 类步态与《终末地》双层 WorldFX；执行 60 Hz 欧拉解缠去抖和 `combo_full` 零残留归零轨。<br>3. **精准返修与双端打包**：按 Gemini 给出的缺陷单做定点外科手术式返修（不动已通过部位）；用 `compress_bb_animations.py` 压到 `≤ 3.5 MiB` 并拆出 `story_pack.animation.json`，经原生 Blockbench 复核后输出 DragonCore / Bedrock 双端运行包。 |

---

## 双端四阶段协同流程（默认免 Blender，一段式直出）

```text
[用户提出目标 / 给出四视图或口语反馈]
        │
        ▼
[Stage 0 · Gemini 细化用户提示词并排单给 ChatGPT]
  锁定最新 YSM 四视图 + 编写动作/VFX 设计书 + 拆出带硬指标与验收项的阶段一任务单
        │
        ▼
[Stage 1 · ChatGPT（Codex）直出静态 .bbmodel（免 Blender）]
  16 切片量尺取色 → 正交头脸 + 共边旋转 Cube + 五指双手 + 世界连续手绘像素贴图
  → 原生 Blockbench 无头渲染 + 50% 蓝绿轮廓叠图自检（IoU ≥ 0.80 / 靴弓 0px / 肤色 ΔRGB ≤ 18）
        │
        ▼
[Gate 1 · Gemini 视觉初审 + 请用户拍板]  ◄── 不达标则由 Gemini 写细化返工单打回 ChatGPT
  核查 50% 蓝绿叠图、4× 脸/发/眼神放大、共边接缝、五指、斜肩与 0px ±45° 闭眼
        │  （通过后，Gemini 下发阶段二细化任务单；ChatGPT 直接在【同一份 .bbmodel】开工！）
        ▼
[Stage 2 · ChatGPT（Codex）动作 + 终末地双层 VFX + 压缩打包]
  29 条动作（含无缝 combo_full）+ 7 骨表情 + 终末地双层 WorldFX + 60Hz 去抖 + ≤3.5 MiB 压缩
        │
        ▼
[Gate 2 · Gemini 独立 QA 严审]  ◄── 不达标则由 Gemini 写精准定位返工单打回 ChatGPT
  近景无特效武打 + 2-Bone IK 握持 + 4 视角衣摆 + ≥50% 目标对比度
  + 60Hz 欧拉万向锁扫描 + combo_full 零技能残留核验
        │
        ▼
[Stage 4 · Gemini 整理汇报并交付]
  标准化版本资产包（.bbmodel / 贴图 / 预览图 / WorldFX zip / mcpack / story JSON / 契约 / 设计与交接文档）
```

---

## 快速安装

将本仓库克隆到本机或远程服务器后，按端侧软链或复制到对应 Skill 目录即可：

```bash
git clone https://github.com/03zhu08/minecraft-skills.git

# ChatGPT / Codex 端（直出 .bbmodel 与动画执行）
mkdir -p ~/.codex/skills
cp -r minecraft-skills/skills/ysm-partner-blender-bedrock ~/.codex/skills/

# Gemini 端（美术总监 + VFX 规范 + QA 严审）
# Gemini CLI 使用 ~/.gemini/skills/；Antigravity 使用 ~/.gemini/config/skills/
mkdir -p ~/.gemini/skills
cp -r minecraft-skills/skills/ysm-partner-art-director-vfx ~/.gemini/skills/
```

### 远程服务器轻量化运行环境（默认免装 Blender！）

- **共用工作目录**：建议 Gemini 与 Codex 读写同一项目根目录，通过 `codex exec`（或 MCP Bridge）异步派单。
- **必装核心工具**：`Node.js 20+`（`playwright` + Chromium + 离线 `BLOCKBENCH_WEB_ROOT`）+ `Python 3.10+`（`numpy`、`pillow`、`imageio`）；Linux 无头环境补装 `fonts-noto-cjk`（中文预览图字体）。
- **Blender 变为可选**：仅当需要续修历史 `.blend` 资产或显式要求 Blender 白模分支时才需安装。

---

## 常用独立脚本

```bash
# 1. 共边旋转 Cube 求解 & 接缝世界端点误差审计（免 Blender 建模核心）
python3 skills/ysm-partner-blender-bedrock/scripts/bb_shared_edge.py solve --p0 0,20,4 --p1 2,20,4 --along 0,-1,0.35 --inward 0,0,-1 --length 4.0 --thickness 1.2
python3 skills/ysm-partner-blender-bedrock/scripts/bb_shared_edge.py audit model.bbmodel --pairs seams.json --tol 0.03

# 2. 原生离线 Blockbench 无头渲染四视图（替代 Blender 渲染）
BLOCKBENCH_WEB_ROOT=/path/to/blockbench-web node skills/ysm-partner-blender-bedrock/scripts/render_bb_4view.cjs model.bbmodel ./bb_renders

# 3. 四视图保真度自检（IoU / 16 切片轮廓 / 50% 蓝绿轮廓叠图 / 侧视靴弓封实 / 肤色 ΔRGB / 4× 诊断拼图）
python3 skills/ysm-partner-blender-bedrock/scripts/compare_4view_fidelity.py --ref-strip turnaround_4view.png --ren-strip model_4view.png --out-dir ./stage1_fidelity_audit

# 4. 压缩 .bbmodel 至 29 条常驻动作（含 combo_full）并拆分剧情包
python3 skills/ysm-partner-blender-bedrock/scripts/compress_bb_animations.py input.bbmodel --out ./out_dir --split-story --contract contract.json

# 5. 独立扫描 60 Hz 欧拉万向锁抖动 & combo_full 技能特效残留（Gemini QA 端）
python3 skills/ysm-partner-art-director-vfx/scripts/scan_euler_gimbal_flips.py path/to/runpack.zip
```
