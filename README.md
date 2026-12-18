<h1 align="center">X-Pro3-ModLab</h1>

<p align="center">
  <strong>富士 X-Pro3 多画幅拍摄</strong>
</p>

<div align="center">

[![English](https://img.shields.io/badge/English-343A40?style=for-the-badge)](.github/README.md) &nbsp; [![简体中文](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-007867?style=for-the-badge)](./README.md)

</div>

**下载 X-Pro3 转换交流工具 R0.2**　[GitHub 版 ZIP](https://github.com/1941Zpf/X-Pro3-ModLab/raw/refs/heads/main/converter/X-Pro3-Converter-R0.2.zip) · [Gitee 版 ZIP](https://gitee.com/Zpf1941/X-Pro3-ModLab/raw/main/converter/X-Pro3-Converter-R0.2.zip) · [中文使用说明](converter/使用说明.txt) · [SHA-256](converter/SHA256SUMS)

> **项目声明**
>
> 本项目不直接提供官方固件或修改版固件，仅提供转换交流工具，供研究、学习与交流使用。本项目不以任何盈利为目的。

我们支持使用富士原版固件。转换交流工具仅适用于 **FUJIFILM X-Pro3 原厂 2.00**。

## 画幅比例与取景框线

保留原厂的 **3:2、16:9、1:1**，新增 **Xpan(65:24)、5:4、7:6、4:3**。

**L、M、S** 三档均可选择全部七种画幅。LCD 和电子取景器可实时预览所选画幅，光学取景器会显示对应的取景框线。

<p align="center">
  <a href="assets/aspect-ratio-menu.jpg"><img src="assets/aspect-ratio-menu.jpg" width="32%" alt="图像尺寸菜单中 L 档的七种画幅"></a>
  <a href="assets/xpan-lcd.jpg"><img src="assets/xpan-lcd.jpg" width="32%" alt="LCD 上的 Xpan(65:24) 实时预览"></a>
  <a href="assets/xpan-ovf.jpg"><img src="assets/xpan-ovf.jpg" width="32%" alt="光学取景器中的 Xpan(65:24) 框线"></a><br>
  <sub>图像尺寸菜单 &nbsp; · &nbsp; LCD 实时预览 &nbsp; · &nbsp; 光学取景器框线</sub>
</p>

## 拨轮切换画幅

可将「画幅比例」指定给前拨轮或后拨轮。转动拨轮时只切换画幅比例，当前图像尺寸档位保持不变。

<p align="center">
  <img src="assets/dial-preview.webp" width="480" alt="转动拨轮切换画幅比例时的实时取景画面">
</p>

## 胶片模拟

**R0.2 修复了机背副屏预览。** 在胶片模拟列表中移到 NOSTALGIC Neg.（NN）或 REALA ACE（RA），按 OK 前就能看到对应图像。按返回键取消时，副屏恢复原来的选择。

两种输出都包含此修复。机身固件版已在 X-Pro3 上实测，SD 版已通过离线检查，尚无本版 SD 启动实测记录。

## 如何生成文件

1. 下载上方任一 ZIP，完整解压后用桌面版 Chrome 或 Edge 打开 `X-Pro3-Converter-R0.2.html`。也可单独下载[离线网页](converter/X-Pro3-Converter-R0.2.html)后在本地打开。无需安装程序、联网或连接相机。
2. 拖入原厂 `FWUP0021.DAT`。网页会核对文件大小和 SHA-256。即使机身显示 2.00，也请按实际安装记录区分原厂与改版。
3. 选择下表中的一种方式，点击生成，校验通过后点击「保存 ZIP」。工具只在电脑上生成文件，不格式化或写入存储卡。
4. 解压新生成的 ZIP，先阅读 `使用说明.txt`。备份卡内资料，使用空白卡。仅复制 `card-root` **里面的文件**到卡根目录，保留文件名。不要混用两个包。完成后安全弹出卡。

| 输出方式 | 写入卡根目录的文件 | 适用情况 |
| --- | --- | --- |
| R0.2 · SD 卡启动 | `ffinit.bin` 与 `ffboot.bin` | 仅适用于原厂 2.00 机身，关机前请切回原厂选项 |
| R0.2 · 机身固件更新 | `FWUP0021.DAT` | 改写机身固件，正常关机重启后保留胶片模拟、拨轮分配和画幅比例 |

**请先了解风险。** 这是非官方工具，仓库不提供整份固件或启动文件。文件校验无法排除数据丢失、无法开机或永久损坏。请阅读[富士关于非官方修改的说明](https://www.fujifilm-x.com/en-my/news/important-notice-regarding-software-modification-tools/)。已安装 R0.2 机身固件的相机无需再次更新或使用启动卡。

### 使用 SD 卡启动

1. 仅用于原厂 2.00 机身。使用空白 FAT32 卡，按上表放好两个 BIN 文件。
2. **SD 启动需要拔插电池冷启动。** 等写入完成后关机、断开 USB。[确认完全关机后再取出电池](https://fujifilm-dsc.com/en-int/manual/x-pro3/first_step/insert_battery/index.html)，将启动卡插入卡槽 1，装回电池并关好舱盖。
3. 同时按住 **Fn1** 和**后拨轮**（向里按下），电源拨到 **ON** 即松开两键。不要按 DISP/BACK。

> 注：Fn1 按键位于机身顶部右上角（从相机背面看）。

**每次关机前**都要检查菜单。若仍有新增功能启用，请先切回原厂选项，再关机。

### 通过固件更新安装

**安装 R0.2 机身固件后，正常关机不影响新增设置。** 下次开机会保留胶片模拟、拨轮分配和画幅比例，无需在关机前切回原厂选项。

1. 先将新增设置恢复为原厂选项。备好充满电的电池，卡根目录只放本次生成的 `FWUP0021.DAT`。
2. 关机并断开 USB，将更新卡插入卡槽 1。按住 **DISP/BACK** 开机，按 **MENU/OK** 并选择 **BODY**（机身）。若型号不符或机身拒绝更新，请停止。
3. **更新期间切勿断电、开盖、取卡或取出电池。** 按屏幕提示等待完成，再关机、取卡、正常开机。

**安装 R0.2 机身固件后，请勿通过 SD 卡启动其他程序。如需使用其他开发者的固件或 SD 卡启动文件，请先刷回富士官方 2.00 固件。**

**刷回原厂固件前**，请先在机内将所有新增设置切回原厂选项。若仍有新增功能启用，请勿刷回。

恢复时，请把照片画幅切回 **3:2、16:9 或 1:1**。分别检查照片和视频的胶片模拟，把 NN、RA 改回原厂选项。检查前拨轮 1、2、3 和后拨轮，把「画幅比例」改回原厂功能。刷回前请正常关机重开并核对。

---

<p align="center">
  <sub>仅供学习、研究与交流。支持使用富士官方正版固件。</sub>
</p>
