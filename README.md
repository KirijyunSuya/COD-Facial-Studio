# COD Facial Studio

**v0.4.3 · Public Beta · Blender 5.2 LTS** · [简体中文](README.zh-CN.md)

Pose and key compatible Call of Duty facial rigs from a 2D board in Blender's 3D Viewport. Drag one eyelid to blink, link both eyes to aim a gaze, or key a jaw opening while keeping the brows independent. All processing runs locally. The current interface uses Chinese labels.

[Download the installable ZIP](https://github.com/KirijyunSuya/COD-Facial-Studio/releases/download/v0.4.3/COD-Facial-Studio-0.4.3.zip) · [Release notes](https://github.com/KirijyunSuya/COD-Facial-Studio/releases/tag/v0.4.3) · [First animation](GUIDE.md) · [Report a problem](https://github.com/KirijyunSuya/COD-Facial-Studio/issues/new/choose)

## Install and try it

1. Back up your scene. In **Blender 5.2 LTS → Edit → Preferences → Add-ons**, open the menu and choose **Install from Disk**. Select **COD-Facial-Studio-0.4.3.zip** without extracting it. GitHub's automatic source archives have a different layout.
2. Enable **COD Facial Studio**. Open a copy of an already imported, skinned character. The add-on does not import or supply models.
3. In Object Mode, select the neutral armature and open **3D Viewport → N → COD Face**. Choose **自动适配 / 重算** (adapt), wait for completion, then check **兼容性诊断** (diagnostics).
4. Click **生成面部控制器** (generate) and **打开二维控制板** (open board). Drag a handle, hold Shift for precision, right-click to reset or hover and press I to key it.

## 31 parameter channels

| Area | Controls | Count |
|---|---|---:|
| Eyes | Horizontal and vertical gaze, blink and eye widening per eye | 8 |
| Brows | Inner, middle and outer height per side | 6 |
| Cheeks | Raise, puff and suck per side | 6 |
| Nose | Sneer and nostril flare per side | 4 |
| Mouth | Two corners, upper and lower lip, seal, pucker and jaw opening | 7 |

Use independent sides or symmetric edits and linked gaze. Numeric sliders, group resets and keyframes are available in the sidebar. The add-on creates a control object and drivers on the existing rig. Removal restores the managed pose channels. It does not rebind the mesh, paint weights or alter the rest hierarchy. Save a backup before generation or removal.

## Tested configurations

Channel counts below refer to specific merged CAST samples after local adaptation. A working channel does not guarantee a clean silhouette at every angle.

| Sample | Available | Notes |
|---|---:|---|
| Calisto, Graves, Soap, Valeria | 31 each | Full or adapted layouts. Inspect lashes and eyelid contact. |
| Price 2_2, Farah 1_2 | 21 each | Reduced heads. Basic lip travel is limited. |
| Gaz 11_1 | 31 or 21 | Full and reduced head variants respectively. Check corner stretch. |

Compatibility depends on skin, LOD, hierarchy, local axes and weighted regions. The adapter checks these features and can test reduced drive combinations on temporary copies. Some candidates remain preview-only or disabled. Other characters are unverified.

Already imported **CAST and SEModel** rigs can work. CAST received broader testing. SEModel testing covered a merged Calisto and earlier standalone head checks on Graves and Soap. Selected CAST rigs were also checked at 0.01 object scale. No importers are bundled.

## Limits and licensing

Keep target bones neutral and in quaternion mode. Existing animation, constraints, missing landmarks or topology-changing modifiers can prevent adaptation. Inspect extreme lip contact, teeth, facial hair and lashes manually. See [setup, upgrades and removal](GUIDE.md) and [changes](CHANGELOG.md).

The original add-on code and control configuration are licensed under [GPL-3.0-or-later](LICENSE). See [dependency and data notes](NOTICE.md). Use only assets you are authorized to use. Please keep game assets, private scenes and credentials out of issues.

Unofficial, independent project. Not affiliated with, sponsored by or endorsed by Activision, Infinity Ward, or any other game developer or publisher. All trademarks belong to their respective owners.
