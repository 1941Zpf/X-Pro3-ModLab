<h1 align="center">X-Pro3-ModLab</h1>

<p align="center">
  <strong>FUJIFILM X-Pro3 · Seven aspect ratios and a 36-frame film system</strong>
</p>

<div align="center">

[![English](https://img.shields.io/badge/English-007867?style=for-the-badge)](./README.md) &nbsp; [![简体中文](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-343A40?style=for-the-badge)](../README.md)

</div>

> **Unofficial research project · Read before use**
>
> This free project is for personal study, research and discussion only. We support genuine FUJIFILM firmware and recommend it for everyday photography. **We advise against long-term use of modified firmware, relying on it for paid or irreplaceable shoots, or using this project for profit.**
>
> Modifications can corrupt photos and videos, erase data, prevent startup or recovery, permanently damage the camera and affect warranty or repair service. **Back up your files first. Do not install if you cannot accept the risk of losing data or the camera.**

## Versions and repository files

**D0.1 · Film system** — Choose NORMAL or FILM at startup and shoot 36 frames per roll. Camera update only. [Tool ZIP](../converter/X-Pro3-Converter-D0.1.zip) · [Guide in Chinese](../converter/D0.1-使用说明.txt)

**R0.2 · Aspect ratios** — Keep the usual controls with additional aspect ratios, film simulations and dial assignments. Supports SD boot or a camera update. [Tool ZIP](../converter/X-Pro3-Converter-R0.2.zip) · [Guide in Chinese](../converter/R0.2-使用说明.txt)

The [`converter/`](../converter/) directory contains both tools, the [full instructions](../converter/使用说明.txt) and [SHA-256 checksums](../converter/SHA256SUMS). The interface and bundled guides are in Chinese. Obtain your own authorized copy of the **original FUJIFILM X-Pro3 2.00** file, `FWUP0021.DAT`, from an official source. Choose one version. D0.1 needs no prior R0.2 installation. Never combine packages or use one tool’s output as the other’s input.

The [R0.2 multi-aspect Skill](../skills/xpro3-r02/SKILL.md) and [D0.1 film system Skill](../skills/xpro3-d01/SKILL.md) include source code and Chinese guides. [ZIP archives](../skills/packages/) are in the repository. **Commercial use of either Skill is prohibited.**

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

> **Check your installation history first.** Both stock and modified firmware may display 2.00. A matching checksum verifies file integrity only. It cannot establish compatibility, safety or recoverability. Stop if you are unsure what is installed or if a check fails. Read [FUJIFILM’s notice on modification tools](https://www.fujifilm-x.com/en-my/news/important-notice-regarding-software-modification-tools/).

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

## Use and rights

- **Independent project.** X-Pro3-ModLab has no affiliation or partnership with FUJIFILM or its affiliates. They have not authorized, certified or endorsed this project. The repository distributes neither official firmware nor complete modified firmware. Locally generated files are unofficial modifications that FUJIFILM has not verified.
- **Noncommercial use.** Please do not sell the tools, charge for access or installation, bundle them with products for sale, or use them to promote commercial services. The development Skills have separate [R0.2](../skills/xpro3-r02/LICENSE) and [D0.1](../skills/xpro3-d01/LICENSE) licenses.
- **Third-party rights.** Trademarks, product names and other materials belong to their respective owners. Follow applicable laws and software licenses. Access to this project grants no rights to third-party firmware, artwork or other materials. Please do not redistribute generated firmware or boot files without permission.
- **Risks and reporting.** The project is provided as is, with no guarantee of long-term stability, future compatibility or recovery. If something goes wrong, avoid repeated attempts, record the version and steps, and seek professional repair advice if needed. Report issues or rights concerns through the repository’s Issues page. Keep firmware, serial numbers and personal information out of public reports. This notice does not exclude any liability imposed by law.
