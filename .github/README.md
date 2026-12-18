<h1 align="center">X-Pro3-ModLab</h1>

<p align="center">
  <strong>Multi-Aspect Photography on the FUJIFILM X-Pro3</strong>
</p>

<div align="center">

[![English](https://img.shields.io/badge/English-007867?style=for-the-badge)](./README.md) &nbsp; [![简体中文](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-343A40?style=for-the-badge)](../README.md)

</div>

**Download X-Pro3 转换交流工具 R0.2 (Conversion & Exchange Tool)**　[GitHub ZIP](https://github.com/1941Zpf/X-Pro3-ModLab/raw/refs/heads/main/converter/X-Pro3-Converter-R0.2.zip) · [Gitee ZIP](https://gitee.com/Zpf1941/X-Pro3-ModLab/raw/main/converter/X-Pro3-Converter-R0.2.zip) · [SHA-256](../converter/SHA256SUMS)

> **Project statement**
>
> This project does not distribute official or modified firmware. We provide only the Conversion & Exchange Tool for research, learning, and discussion. The project is run without any intent to make a profit.

We support genuine FUJIFILM firmware. The Conversion & Exchange Tool accepts only the original FUJIFILM X-Pro3 2.00 update. The interface and bundled text guides are in Chinese. English instructions follow below.

## Aspect ratios and framing

The X-Pro3 keeps its original **3:2, 16:9, and 1:1** options and adds **Xpan(65:24), 5:4, 7:6, and 4:3**.

All seven ratios are available at **L, M, and S**. The LCD and electronic viewfinder (EVF) preview the selected crop. The optical viewfinder (OVF) shows matching frame lines.

<p align="center">
  <a href="../assets/aspect-ratio-menu.jpg"><img src="../assets/aspect-ratio-menu.jpg" width="32%" alt="Image size menu showing all seven ratios at size L"></a>
  <a href="../assets/xpan-lcd.jpg"><img src="../assets/xpan-lcd.jpg" width="32%" alt="Xpan(65:24) live view on the rear LCD"></a>
  <a href="../assets/xpan-ovf.jpg"><img src="../assets/xpan-ovf.jpg" width="32%" alt="Xpan(65:24) frame lines in the optical viewfinder"></a><br>
  <sub>Image size menu &nbsp; · &nbsp; LCD preview &nbsp; · &nbsp; Optical viewfinder frame lines</sub>
</p>

## Command dials

Assign **Aspect Ratio** to the front or rear command dial. Turning the dial changes the aspect ratio while keeping the current image size.

<p align="center">
  <img src="../assets/dial-preview.webp" width="480" alt="Live view as the command dial switches between aspect ratios">
</p>

## Film simulations

**R0.2 fixes the rear submonitor preview.** Highlight NOSTALGIC Neg. (NN) or REALA ACE (RA) to see its image before pressing OK. Pressing BACK restores the previous selection.

Both outputs include this fix. The owner tested the firmware update on an X-Pro3. The SD build passed offline checks and has yet to be tested on the camera.

## How to generate files

1. Download either ZIP above. Extract it and open `X-Pro3-Converter-R0.2.html` locally in desktop Chrome or Edge on macOS or Windows. You can also download the [single HTML file](../converter/X-Pro3-Converter-R0.2.html). Conversion runs offline without a camera connection.
2. Select the original `FWUP0021.DAT`. The tool verifies its size and SHA-256 digest. The official and modified versions can both display 2.00 on the camera. Check your installation history first.
3. Select one option below, click **生成** (Generate), then **保存 ZIP** (Save ZIP) after verification. The tool does not format or write to a card.
4. Extract the generated ZIP. It includes a Chinese guide and checksums. Back up the card first. Copy only the **contents** of `card-root` to the root of a blank card. Keep the original filenames, never combine the packages, and eject the card safely.

| Option | Files at the card root | Use |
| --- | --- | --- |
| SD 卡启动 · R0.2 | `ffinit.bin` and `ffboot.bin` | For stock 2.00 only. Restore original settings before each shutdown |
| 机身固件更新 · R0.2 | `FWUP0021.DAT` | Rewrites the camera firmware. Film simulation, dial assignments, and aspect ratio persist after a normal restart |

**Read the risks before proceeding.** This unofficial tool ships without complete firmware or boot files. File verification cannot rule out data loss, failure to start, or permanent damage. See [FUJIFILM’s notice about software modifications](https://www.fujifilm-x.com/en-my/news/important-notice-regarding-software-modification-tools/). If the R0.2 camera firmware is already installed, you do not need to reinstall it or boot from an SD card.

### Booting from an SD card

1. Use a blank FAT32 card with the two BIN files listed above on an X-Pro3 running stock 2.00.
2. **SD boot requires a cold start with the battery removed and reinserted.** Wait for writes to finish, turn the camera off, and disconnect USB. [Wait until the camera is fully off before removing the battery](https://fujifilm-dsc.com/en-int/manual/x-pro3/first_step/insert_battery/index.html). Insert the card into slot 1, reinstall the battery, and close the covers.
3. Hold **Fn1** and press the **rear command dial** inward. Turn the power switch to **ON** and immediately release both controls. Do not press DISP/BACK.

> **Fn1** is on the top plate at the upper right as you look at the back of the camera.

Check the menu **before every shutdown**. If any added feature is still active, switch back to an original option before turning off the camera.

### Installing via a firmware update

**Once the R0.2 firmware is installed, you can turn the camera off normally.** The camera keeps your film simulation, command dial assignments, and aspect ratio the next time you turn it on. You can leave these settings active between sessions.

1. Restore any added settings to original options. Use a fully charged battery. Put only the generated `FWUP0021.DAT` at the root of the update card.
2. Turn the camera off and disconnect USB. Insert the update card into slot 1. Hold **DISP/BACK** while turning the camera on. Press **MENU/OK** and choose **BODY**. Stop if the model is wrong or the camera rejects the update.
3. **Never turn off the camera, open covers, or remove the battery or card during the update.** Wait for the completion message, follow the prompts, turn the camera off, remove the card, and start normally.

**While the R0.2 firmware is installed, do not boot other programs from an SD card.** Before using firmware or SD boot files from another developer, reinstall the official FUJIFILM X-Pro3 firmware version 2.00.

**Before reinstalling the original firmware**, switch all added settings back to original options in the camera menu. Do not start the restore while any added feature is active.

Select **3:2, 16:9, or 1:1**, replace NN or RA in both still and movie settings, and check all three front dial assignments and the rear dial for Aspect Ratio. Restore each to a stock option. Restart normally and check again before reinstalling original firmware.

---

<p align="center">
  <sub>For educational use, research, and discussion only. We support the use of genuine FUJIFILM firmware.</sub>
</p>
