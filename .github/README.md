<h1 align="center">X-Pro3-ModLab</h1>

<p align="center">
  <strong>FUJIFILM X-Pro3 · Custom LUTs and half-step tone controls</strong>
</p>

<div align="center">

[![English](https://img.shields.io/badge/English-007867?style=for-the-badge)](./README.md) &nbsp; [![简体中文](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-343A40?style=for-the-badge)](../README.md)

</div>

> **Unofficial research project · Read before use**
>
> This free project is for personal study, research and discussion only. We support genuine FUJIFILM firmware and recommend it for everyday photography. **We advise against long-term use of modified firmware, relying on it for paid or irreplaceable shoots, or using this project for profit.**
>
> Modifications can corrupt photos and videos, erase data, prevent startup or recovery, permanently damage the camera and affect warranty or repair service. **Back up your files first. Do not install if you cannot accept the risk of losing data or the camera.**

## Converter resources

**Both ZIPs require your own AI assistant to assemble the final offline HTML locally.** Each archive contains all the components and a build manifest. Give your assistant only the chosen resource pack. Keep camera files and personal data private. Detailed instructions in Chinese are built into the finished tool.

**D0.2 · Camera update only** &nbsp; Download resources from [GitHub](https://github.com/1941Zpf/X-Pro3-ModLab/raw/refs/heads/main/converter/X-Pro3-D0.2-Resources.zip) · [Gitee](https://gitee.com/Zpf1941/X-Pro3-ModLab/raw/main/converter/X-Pro3-D0.2-Resources.zip)

Customize a U1 LUT’s name, short label, description and color. Adjust highlights and shadows separately in half steps for stills. In-camera RAW processing also supports the four new Ricoh GR-inspired looks and three Leica-inspired looks. Playback shows the selected film simulation. FILM keeps the 36-frame counter and manual advance.

**R0.2 · SD boot or camera update** &nbsp; Download resources from [GitHub](https://github.com/1941Zpf/X-Pro3-ModLab/raw/refs/heads/main/converter/X-Pro3-R0.2-Resources.zip) · [Gitee](https://gitee.com/Zpf1941/X-Pro3-ModLab/raw/main/converter/X-Pro3-R0.2-Resources.zip)

Seven aspect ratios, matching frame lines, command dial control, NOSTALGIC Neg. and REALA ACE. These features are also in D0.2.

[Resource packs](../converter/) · [SHA-256 checksums](../converter/SHA256SUMS) · [Development Skills](../skills/)

## Simulator source

[Source modules and synthetic tests](../simulator/README.md#english) are available for noncommercial study, research and discussion. The simulator directory contains no prebuilt application, firmware, chip dumps or vendor assets. **The simulator is incomplete and can give incorrect results. Hardware modifications carry serious risks. Never rely on a passing simulation to flash a camera.**

## Camera examples

[Custom U1 LUT](../assets/d02-u1.jpg) · [Half-step highlights and shadows](../assets/d02-tone.jpg) · [In-camera RAW processing](../assets/d02-raw.jpg) · [Playback indicators](../assets/d02-playback.jpg)

<p align="center">
  <a href="../assets/film36-selector.jpg"><img src="../assets/film36-selector.jpg" width="32%" alt="System selection"></a>
  <a href="../assets/film36-counter.jpg"><img src="../assets/film36-counter.jpg" width="32%" alt="Frame counter"></a>
  <a href="../assets/xpan-ovf.jpg"><img src="../assets/xpan-ovf.jpg" width="32%" alt="65:24 optical frame lines"></a>
</p>

[Advance reminder](../assets/film36-advance.jpg) · [Aspect ratios](../assets/aspect-ratio-menu.jpg) · [LCD preview](../assets/xpan-lcd.jpg) · [Dial animation](../assets/dial-preview.webp)

## Important precautions

The required baseline is **X-Pro3 2.00**. Use the official FUJIFILM update to reach that version and obtain the original file from FUJIFILM. Never combine versions. The camera may still display 2.00 after modification. A matching checksum verifies file integrity only. If the installed version is uncertain or verification fails, stop. [FUJIFILM notice](https://www.fujifilm-x.com/en-my/news/important-notice-regarding-software-modification-tools/)

- **R0.2 SD boot** works only on a stock body. Return all settings to stock options before every shutdown.
- **Camera update** persists after card removal. Never interrupt power during an update or start another SD program on a modified body. Before restoring stock firmware, return to NORMAL on D0.2, restore all settings and custom banks to stock options, then restart and check. Do not restore while any added setting is active.

## Use and rights

- **Independent research.** X-Pro3-ModLab is an independent, unofficial research project. We do not directly distribute original firmware or complete modified firmware. Files generated locally with the conversion tools are unofficial. FUJIFILM has not verified their compatibility, stability or safety.
- **Noncommercial use.** Please do not sell the tools, charge for access or installation, bundle them with products for sale, or use them to promote commercial services. The development Skills have separate [R0.2](../skills/xpro3-r02/LICENSE) and [D0.1](../skills/xpro3-d01/LICENSE) licenses.
- **Third-party rights.** Trademarks, product names and other materials belong to their respective owners. Follow applicable laws and software licenses. Access to this project grants no rights to third-party firmware, artwork or other materials. Please do not redistribute generated firmware or boot files without permission.
- **Risks and privacy.** The project is provided as is, with no guarantee of long-term stability, future compatibility or recovery. If something goes wrong, avoid repeated attempts, record the version and steps, and seek professional repair advice if needed. Please do not upload firmware, device serial numbers or personal information to public sites.
