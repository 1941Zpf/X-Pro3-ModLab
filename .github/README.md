<h1 align="center">X-Pro3-ModLab</h1>

<p align="center">
  <strong>FUJIFILM X-Pro3 · Seven aspect ratios and a 36-frame film system</strong>
</p>

<div align="center">

[![English](https://img.shields.io/badge/English-007867?style=for-the-badge)](./README.md) &nbsp; [![简体中文](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-343A40?style=for-the-badge)](../README.md)

</div>

## Choose a Conversion & Exchange Tool

| Version | Shooting experience | Output | Downloads |
| --- | --- | --- | --- |
| **D0.1** | Choose NORMAL or FILM at startup. Shoot 36 frames per roll. | Camera update only | [GitHub ZIP](https://github.com/1941Zpf/X-Pro3-ModLab/releases/download/D0.1/X-Pro3-Converter-D0.1.zip) · [Gitee ZIP](https://gitee.com/Zpf1941/X-Pro3-ModLab/raw/D0.1/converter/X-Pro3-Converter-D0.1.zip) · [中文说明](../converter/D0.1-使用说明.txt) |
| **R0.2** | Everyday controls with extra aspect ratios, film simulations and dial assignments | SD boot or camera update | [GitHub ZIP](https://github.com/1941Zpf/X-Pro3-ModLab/releases/download/D0.1/X-Pro3-Converter-R0.2.zip) · [Gitee ZIP](https://gitee.com/Zpf1941/X-Pro3-ModLab/raw/D0.1/converter/X-Pro3-Converter-R0.2.zip) · [中文说明](../converter/R0.2-使用说明.txt) |

Both tools require your own **original FUJIFILM X-Pro3 2.00** file, `FWUP0021.DAT`. Use either tool independently. D0.1 requires no prior R0.2 installation. Never feed one tool’s output into the other. The interface and bundled guides are in Chinese.

[GitHub Releases](https://github.com/1941Zpf/X-Pro3-ModLab/releases) · [Gitee Releases](https://gitee.com/Zpf1941/X-Pro3-ModLab/releases) · [SHA-256](../converter/SHA256SUMS)

The [R0.2 multi-aspect Skill](../skills/xpro3-r02/SKILL.md) ([ZIP](https://raw.githubusercontent.com/1941Zpf/X-Pro3-ModLab/refs/heads/main/skills/packages/xpro3-r02.zip)) and [D0.1 film system Skill](../skills/xpro3-d01/SKILL.md) ([ZIP](https://raw.githubusercontent.com/1941Zpf/X-Pro3-ModLab/refs/heads/main/skills/packages/xpro3-d01.zip)) provide source code and Chinese guides for **noncommercial learning, research and exchange only. Commercial use is prohibited.**

> This noncommercial project provides the Conversion & Exchange Tools (转换交流工具) and development Skills for research, learning and discussion. We do not distribute official or modified firmware.

## D0.1 · A roll of 36 frames

Choose **NORMAL** or **FILM** on the rear sub monitor. Move the focus stick up or down, then press it in or press MENU/OK. Leave it untouched for about three seconds to resume the last system. The first start defaults to NORMAL.

<p align="center">
  <a href="../assets/film36-selector.jpg"><img src="../assets/film36-selector.jpg" width="32%" alt="Choose NORMAL or FILM on the rear sub monitor"></a>
  <a href="../assets/film36-counter.jpg"><img src="../assets/film36-counter.jpg" width="32%" alt="REALA ACE and frame count 2/36"></a>
  <a href="../assets/film36-advance.jpg"><img src="../assets/film36-advance.jpg" width="32%" alt="Advance reminder in the optical viewfinder"></a><br>
  <sub>Choose a system &nbsp; · &nbsp; REALA ACE, 2/36 &nbsp; · &nbsp; Advance reminder</sub>
</p>

- **Shoot** with the optical viewfinder, mechanical shutter and single-frame drive. The lower-right electronic rangefinder inset remains available. FILM disables the main LCD, full electronic viewfinder and playback.
- **Advance** after the frame count increases. Turn the exposure compensation dial in the **+3 → C** direction until you reach or pass the next C. From C, turn a full revolution. Until then the shutter locks and pressing it briefly displays an advance reminder in the finder.
- **Change film** with Fn3 mid-roll. This changes the film simulation and keeps the frame count. Fn2 sets white balance. The rear sub monitor shows the simulation and frames taken.
- **Adjust** aspect ratio with the front command dial and exposure compensation with the rear command dial.
- **Review** in NORMAL. Powering off or switching systems keeps your progress. Saving frame 36 automatically returns you to NORMAL, where you can press playback to review the roll.

**Why is D0.1 a camera update only?** The system choice, frame count and advance state persist across shutdowns. With temporary SD boot, a later startup could encounter saved settings without the code to handle them. To reduce the risk of startup failure or camera damage, D0.1 omits SD boot output. A memory card is still required for installation.

## R0.2 and D0.1 in NORMAL

The X-Pro3 keeps its original **3:2, 16:9, and 1:1** options and adds **65:24 (XPan), 5:4, 7:6, and 4:3**.

All seven ratios are available at **L, M, and S**. The LCD and electronic viewfinder (EVF) preview the selected crop. The optical viewfinder (OVF) shows matching frame lines.

<p align="center">
  <a href="../assets/aspect-ratio-menu.jpg"><img src="../assets/aspect-ratio-menu.jpg" width="32%" alt="Image size menu showing all seven ratios at size L"></a>
  <a href="../assets/xpan-lcd.jpg"><img src="../assets/xpan-lcd.jpg" width="32%" alt="65:24 (XPan) live view on the rear LCD"></a>
  <a href="../assets/xpan-ovf.jpg"><img src="../assets/xpan-ovf.jpg" width="32%" alt="65:24 (XPan) frame lines in the optical viewfinder"></a><br>
  <sub>Image size menu &nbsp; · &nbsp; LCD preview &nbsp; · &nbsp; Optical viewfinder frame lines</sub>
</p>

### Command dials

Assign **Aspect Ratio** to the front or rear command dial. Turning the dial changes the aspect ratio while keeping the current image size.

<p align="center">
  <img src="../assets/dial-preview.webp" width="480" alt="Live view as the command dial switches between aspect ratios">
</p>

### Film simulations

The two additional film simulations are NOSTALGIC Neg. (NN) and REALA ACE (RA). Preview either on the rear sub monitor as you scroll. The 2/36 counter in the photo is exclusive to FILM in D0.1.

## Generate files offline

1. Extract your chosen ZIP and open the HTML file locally in desktop Chrome or Edge on Windows or macOS. You can also save the standalone [D0.1 page](../converter/X-Pro3-Converter-D0.1.html) or [R0.2 page](../converter/X-Pro3-Converter-R0.2.html).
2. Select the original `FWUP0021.DAT` and let the tool verify its size and SHA-256. For R0.2, choose one output. Click **生成** (generate), then **保存 ZIP** (save ZIP). No camera connection or upload is required.
3. Extract the new ZIP, read the instructions and back up your card. Copy only the **contents** of `card-root` to the root of a blank card. Keep the original filenames, never combine packages, and eject the card safely.

> **Risk of permanent damage.** Original and modified versions can both show 2.00. Check your installation history. Unofficial modifications may cause data loss, failure to start or permanent damage. See [FUJIFILM’s notice](https://www.fujifilm-x.com/en-my/news/important-notice-regarding-software-modification-tools/).

### R0.2 · SD boot

1. Use a blank FAT32 card with only `ffinit.bin` and `ffboot.bin` in its root on an X-Pro3 running stock 2.00.
2. **SD boot requires a cold start with the battery removed and reinserted.** Wait for writes to finish, turn the camera off, and disconnect USB. [Wait until the camera is fully off before removing the battery](https://fujifilm-dsc.com/en-int/manual/x-pro3/first_step/insert_battery/index.html). Insert the card into slot 1, reinstall the battery, and close the covers.
3. Hold **Fn1** and press the **rear command dial** inward. Turn the power switch to **ON** and immediately release both controls. Do not press DISP/BACK.

> **Fn1** is on the top plate at the upper right as you look at the back of the camera.

Check the menu **before every shutdown**. If any added feature is still active, switch back to an original option before turning off the camera.

### D0.1 or R0.2 · Camera update

1. Restore any added settings to original options. Use a fully charged battery. Put only the generated `FWUP0021.DAT` at the root of the update card.
2. Turn the camera off and disconnect USB. Insert the card into slot 1. Hold **DISP/BACK** while turning the camera on. Press **MENU/OK** and choose **BODY**. Stop if the model is wrong or the camera rejects the update.
3. **Never turn off the camera, open covers or remove the battery or card during the update.** Wait for the completion message, follow the prompts, turn the camera off, remove the card and restart.

Film simulation, dial assignments and aspect ratio persist after normal shutdown. D0.1 also remembers the chosen system and roll progress. **Removing the card cannot undo the update.**

**While either camera update is installed, do not boot programs from an SD card.** Reinstall official X-Pro3 2.00 before using another developer’s firmware or SD boot files.

**Before reinstalling official firmware**, enter NORMAL if using D0.1. Select an original aspect ratio (3:2, 16:9 or 1:1). Replace NN and RA in both still and movie settings, and restore original functions for all three front dial assignments and the rear dial. Restart normally to check. **Do not restore while any added feature is active.**
