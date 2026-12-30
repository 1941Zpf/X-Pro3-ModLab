<h1 align="center">X-Pro3-ModLab</h1>

<p align="center">
  <strong>富士 X-Pro3 · 双系统胶片机体验与影像扩展</strong>
</p>

<div align="center">

[![English](https://img.shields.io/badge/English-343A40?style=for-the-badge)](.github/README.md) &nbsp; [![简体中文](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-007867?style=for-the-badge)](./README.md)

</div>

> **非官方研究项目 · 使用前请先阅读**
>
> 本项目免费，仅供个人学习、研究与交流。我们支持使用富士正版固件，建议日常拍摄保留原厂系统。**不建议长期使用改版，也不建议用于商业拍摄、重要拍摄或任何牟利活动。**
>
> 非官方修改可能导致照片或视频损坏、数据丢失、无法开机、无法恢复原厂或机身永久损坏，也可能影响保修与维修服务。**请先备份数据。若无法承担设备损坏或资料丢失的损失，请勿安装。**

## 转换工具资源包

**D 系列资源需要由你自己的 AI 在本地完成最后一步构建。本站不提供任何完整官方固件或修改版固件，支持官方固件，仅作为交流研究学习工具。**

**D0.2 · 仅支持机身更新**　资源包下载　[GitHub](https://github.com/1941Zpf/X-Pro3-ModLab/raw/refs/heads/main/converter/X-Pro3-D0.2-Resources.zip) · [Gitee](https://gitee.com/Zpf1941/X-Pro3-ModLab/raw/main/converter/X-Pro3-D0.2-Resources.zip)

### FILM 双系统胶片机

在 NORMAL 与 FILM 两个系统间切换，并记住上次使用的系统。FILM 以一卷 36 张为一轮：拍满后自动返回 NORMAL；每拍一张都要把曝光补偿拨盘当作过片扳手手动过片，未过片时快门锁定，并在光学取景器内短暂提示。FILM 限定为光学取景、机械快门和单张拍摄，拍摄后不能回看；拍摄途中可更换胶卷，机背副屏显示胶片类型与已拍张数，后拨轮用于调节曝光补偿。

### 其他 D0.2 影像功能

可使用一个自定义 LUT 槽位，并设置名称、副屏简称、介绍和配色。静态拍摄时，高光与阴影可分别按半档调节；新增 4 款理光 GR 风格和 3 款徕卡风格滤镜，机内 RAW 处理也可选用，回放时显示对应标识。

[资源包目录](converter/) · [SHA-256 校验值](converter/SHA256SUMS) · [开发资料](skills/)

## 模拟器核心源码

[查看源码与合成测试](simulator/README.md#中文说明)　仅供非商业学习、研究与交流。这里提供部分开发模块，未提供构建好的模拟器、固件、芯片数据或原厂素材。**模拟器并不完整，结果可能有误。实机操作风险很高，不能把测试通过当作刷机依据。**

## 实机示例

<p align="center">
  <a href="assets/d02-u1.jpg"><img src="assets/d02-u1.jpg" alt="自定义 LUT 与副屏简称" width="24%"></a>
  <a href="assets/d02-tone.jpg"><img src="assets/d02-tone.jpg" alt="高光与阴影半档调节" width="24%"></a>
  <a href="assets/d02-raw.jpg"><img src="assets/d02-raw.jpg" alt="机内 RAW 处理" width="24%"></a>
  <a href="assets/d02-playback.jpg"><img src="assets/d02-playback.jpg" alt="回放标识" width="24%"></a>
  <br><sub>自定义 LUT　·　半档调节　·　RAW 处理　·　回放标识</sub>
</p>

[系统选择](assets/film36-selector.jpg) · [胶卷计数](assets/film36-counter.jpg) · [过片提醒](assets/film36-advance.jpg) · [画幅菜单](assets/aspect-ratio-menu.jpg) · [LCD 预览](assets/xpan-lcd.jpg) · [光学框线](assets/xpan-ovf.jpg) · [拨轮动图](assets/dial-preview.webp)

## 重要提醒

请通过富士官方渠道合法取得原厂固件，使用官方更新将机身升至 **X-Pro3 2.00**。两版独立，请勿混用或叠加转换。改版后机身仍可能显示 2.00。文件校验只能确认内容一致，不能保证设备安全。版本不明或校验失败时请停止操作。[富士关于软件修改工具的风险提示](https://www.fujifilm.com.cn/cn/zh-hans/consumer/support/digitalcameras/important_considerations)

- **机身更新**无法通过拔卡撤销。更新中切勿断电，改版机身请勿从 SD 卡启动其他程序。刷回原厂前，D0.2 先回到 NORMAL，并将菜单和自定义组恢复到原厂支持的选项，重启核对。仍有新增设置启用时请勿刷回。

## 使用范围与权利声明

- **独立研究声明。** X-Pro3-ModLab 为非官方独立研究项目。本项目不直接分发原厂固件或完整的修改版固件。使用者通过本地转换工具生成的文件均属非官方版本，其兼容性、稳定性及安全性未经富士胶片验证。
- **非商业用途。** 请勿出售工具、收费分发、付费代刷、捆绑销售或借此推广商业服务。开发 Skill 适用 [D0.1 许可](skills/xpro3-d01/LICENSE)。
- **尊重第三方权利。** 商标、产品名称和相关材料的权利归各自权利人。请遵守适用法律及软件许可协议。获取本项目不代表取得使用或传播第三方固件、图形或其他素材的授权。未经许可，请勿转发生成的固件或启动文件。
- **风险与隐私。** 项目按现状提供，不保证长期稳定、后续兼容或可恢复。遇到异常请停止重复尝试，保留版本与操作记录，必要时联系专业维修人员。请勿公开上传固件、设备序列号或个人资料。
