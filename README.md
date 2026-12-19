<h1 align="center">X-Pro3-ModLab</h1>

<p align="center">
  <strong>富士 X-Pro3 · 多画幅与 36 张胶片系统</strong>
</p>

<div align="center">

[![English](https://img.shields.io/badge/English-343A40?style=for-the-badge)](.github/README.md) &nbsp; [![简体中文](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-007867?style=for-the-badge)](./README.md)

</div>

> **非官方研究项目 · 使用前请先阅读**
>
> 本项目免费，仅供个人学习、研究与交流。我们支持使用富士正版固件，建议日常拍摄保留原厂系统。**不建议长期使用改版，也不建议用于商业拍摄、重要拍摄或任何牟利活动。**
>
> 非官方修改可能导致照片或视频损坏、数据丢失、无法开机、无法恢复原厂或机身永久损坏，也可能影响保修与维修服务。**请先备份数据。若无法承担设备损坏或资料丢失的损失，请勿安装。**

## 版本与仓库文件

**D0.1 · 胶片系统**　开机可选 NORMAL 或 FILM，每卷 36 张。仅支持机身更新。[工具包](converter/X-Pro3-Converter-D0.1.zip) · [使用说明](converter/D0.1-使用说明.txt)

**R0.2 · 多画幅**　保留常规操作，增加画幅、胶片模拟和拨轮设置。支持 SD 启动或机身更新。[工具包](converter/X-Pro3-Converter-R0.2.zip) · [使用说明](converter/R0.2-使用说明.txt)

工具、[完整说明](converter/使用说明.txt)和 [SHA-256 校验值](converter/SHA256SUMS) 均在仓库的 [`converter/`](converter/) 目录。请通过官方渠道合法取得 **FUJIFILM X-Pro3 原厂 2.00** 的 `FWUP0021.DAT`。两版独立，选择其一即可。无需先装 R0.2，请勿叠加转换或混用文件。

开发资料见 [R0.2 多画幅](skills/xpro3-r02/SKILL.md) 和 [D0.1 胶片系统](skills/xpro3-d01/SKILL.md)，[压缩包](skills/packages/)随仓库提供。两份开发 Skill 均**禁止商用**。

## D0.1 · 一卷 36 张

开机时，机背副屏会让你选择 **NORMAL** 或 **FILM**。上下拨动摇杆，按下摇杆或 MENU/OK 确认。约 3 秒不操作，自动进入上次选择的系统。首次默认 NORMAL。

<p align="center">
  <a href="assets/film36-selector.jpg"><img src="assets/film36-selector.jpg" width="32%" alt="机背副屏选择 NORMAL 或 FILM"></a>
  <a href="assets/film36-counter.jpg"><img src="assets/film36-counter.jpg" width="32%" alt="副屏显示 REALA ACE，已拍 2/36"></a>
  <a href="assets/film36-advance.jpg"><img src="assets/film36-advance.jpg" width="32%" alt="光学取景器显示请过片后再拍摄"></a><br>
  <sub>开机选系统　·　REALA ACE，已拍 2/36　·　光学取景器内的过片提醒</sub>
</p>

- **拍摄**　FILM 只用光学取景、机械快门和单张拍摄。保留右下角电子小窗，关闭主屏和电子取景，拍完不能立即回看。
- **过片**　等副屏张数加一，将机顶曝光补偿拨盘沿 **+3 → C** 的方向转到或经过下一个 C。若已停在 C，需再转一圈。未过片时快门锁定，再按快门会短暂提示「请过片后再拍摄」。
- **换卷**　按 Fn3 可中途更换「胶卷」，也就是切换胶片模拟，张数接着计。Fn2 调整白平衡。副屏显示胶片类型和已拍张数。
- **拨轮**　前拨轮切换画幅，后拨轮调节曝光补偿。
- **回看**　正常关机或切换系统都会保留进度。第 36 张保存后自动返回 NORMAL，按回放键即可看照片。

**为什么 D0.1 只提供机身版？** 关机会保存系统选择、卷内张数和过片状态。若从 SD 卡临时启动，在新增功能仍启用时关机，下次开机可能无法处理这些状态，存在无法启动或损坏机身的风险。因此 D0.1 不提供 SD 卡启动文件。安装时仍需存储卡，更新完成后即可取卡。

## R0.2 与 D0.1 的普通系统

**七种画幅**　保留 3:2、16:9、1:1，新增 **65:24（XPan）、5:4、7:6、4:3**。L、M、S 三档均可选。LCD 和电子取景器实时预览画幅，光学取景器显示对应框线。

<p align="center">
  <a href="assets/aspect-ratio-menu.jpg"><img src="assets/aspect-ratio-menu.jpg" width="32%" alt="图像尺寸菜单中 L 档的七种画幅"></a>
  <a href="assets/xpan-lcd.jpg"><img src="assets/xpan-lcd.jpg" width="32%" alt="LCD 上的 Xpan(65:24) 实时预览"></a>
  <a href="assets/xpan-ovf.jpg"><img src="assets/xpan-ovf.jpg" width="32%" alt="光学取景器中的 Xpan(65:24) 框线"></a><br>
  <sub>图像尺寸菜单 &nbsp; · &nbsp; LCD 实时预览 &nbsp; · &nbsp; 光学取景器框线</sub>
</p>

**两种胶片模拟**　新增 NOSTALGIC Neg.（NN）与 REALA ACE（RA）。在列表中滚动时，即可在机背副屏预览。上图的 `2/36` 计数仅在 D0.1 的 FILM 中显示。

**拨轮切换画幅**　可将「画幅比例」指定给前拨轮或后拨轮。切换时保留当前 L、M、S 尺寸档位。

<p align="center">
  <img src="assets/dial-preview.webp" width="480" alt="转动拨轮切换画幅比例时的实时取景画面">
</p>

## 如何生成文件

1. 下载并完整解压所选版本的 ZIP，用桌面版 Chrome 或 Edge 打开对应的 HTML。也可单独下载 [D0.1 网页](converter/X-Pro3-Converter-D0.1.html) 或 [R0.2 网页](converter/X-Pro3-Converter-R0.2.html)。转换在电脑本地完成，无需联网或连接相机。
2. 拖入原厂 `FWUP0021.DAT`，等待文件大小和 SHA-256 校验通过。R0.2 需选择一种输出方式。点击生成，再点击「保存 ZIP」。
3. 解压新生成的 ZIP，阅读 `使用说明.txt`。备份卡内资料，只将 `card-root` **里面的文件**复制到空白卡根目录，保留原名。不要混用两个包。完成后安全弹出卡。

> **先确认机身状态。** 原厂与改版都可能显示 2.00，请核对安装记录。文件校验只能确认文件一致，不能保证机身兼容、安全或可恢复。若版本不明或校验失败，请停止。请先阅读[富士关于软件修改工具的风险提示](https://www.fujifilm.com.cn/cn/zh-hans/consumer/support/digitalcameras/important_considerations)。

### R0.2 · 使用 SD 卡启动

1. 仅用于原厂 2.00 机身。使用空白 FAT32 卡，在卡根目录放好 `ffinit.bin` 和 `ffboot.bin`。
2. **SD 启动需要拔插电池冷启动。** 等写入完成后关机、断开 USB。[确认完全关机后再取出电池](https://fujifilm-dsc.com/en-int/manual/x-pro3/first_step/insert_battery/index.html)，将启动卡插入卡槽 1，装回电池并关好舱盖。
3. 同时按住 **Fn1** 和**后拨轮**（向里按下），电源拨到 **ON** 即松开两键。不要按 DISP/BACK。

> Fn1 按键位于机身顶部右上角（从相机背面看）。

**每次关机前**都要检查菜单。若仍有新增功能启用，请先切回原厂选项，再关机。

### D0.1 或 R0.2 · 通过固件更新安装

1. 将新增设置切回原厂选项，备好充满电的电池。卡根目录只放本次生成的 `FWUP0021.DAT`。
2. 关机并断开 USB，将更新卡插入卡槽 1。按住 **DISP/BACK** 开机，按 **MENU/OK** 选择 **BODY**（机身）。若型号不符或机身拒绝更新，请停止。
3. **更新期间切勿断电、开盖、取卡或取出电池。** 按提示等待完成，再关机、取卡、正常开机。

正常关机后，胶片模拟、拨轮分配和画幅比例会保留，D0.1 还会记住系统和胶卷进度。**拔卡无法撤销机身更新。**

**安装任一机身版后，请勿通过 SD 卡启动其他程序。** 如需使用其他开发者的固件或 SD 卡启动文件，请先刷回富士官方 2.00。

**刷回原厂固件前**，D0.1 请先选择 NORMAL。将画幅恢复为 3:2、16:9 或 1:1，照片和视频的 NN、RA 都换回原厂选项。检查前拨轮 1、2、3 和后拨轮，将「画幅比例」改回原厂功能。正常关机重开并核对。**若仍有新增功能启用，请勿刷回。**

## 使用范围与权利声明

- **独立研究声明。** X-Pro3-ModLab 为非官方独立研究项目。本项目不直接分发原厂固件或完整的修改版固件。使用者通过本地转换工具生成的文件均属非官方版本，其兼容性、稳定性及安全性未经富士胶片验证。
- **非商业用途。** 请勿出售工具、收费分发、付费代刷、捆绑销售或借此推广商业服务。开发 Skill 分别适用 [R0.2 许可](skills/xpro3-r02/LICENSE) 和 [D0.1 许可](skills/xpro3-d01/LICENSE)。
- **尊重第三方权利。** 商标、产品名称和相关材料的权利归各自权利人。请遵守适用法律及软件许可协议。获取本项目不代表取得使用或传播第三方固件、图形或其他素材的授权。未经许可，请勿转发生成的固件或启动文件。
- **风险与反馈。** 项目按现状提供，不保证长期稳定、后续兼容或可恢复。遇到异常请停止重复尝试，保留版本与操作记录，必要时联系专业维修人员。可通过仓库 Issues 反馈问题或提出权利异议，请勿公开上传固件、设备序列号或个人资料。本说明不排除依法应承担的责任。
