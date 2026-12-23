# X-Pro3 simulator · Source modules / 模拟器核心源码

[简体中文](#中文说明) · [English](#english)

## 中文说明

**这是一个不完整的开发模拟器。** 这里只提供部分核心源码、合成测试和小型实验，适合验证程序逻辑。模型可能有错误，也可能漏掉会让真机卡死的条件。**请勿依据模拟结果刷机、写启动卡或判断真机安全。**

本项目免费，仅供个人非商业学习、研究与交流。我们支持富士正版固件，建议日常拍摄保留原厂系统。不建议长期使用改版，也不建议用于商业拍摄、重要拍摄或任何牟利活动。请勿出售、收费分发、付费代刷、捆绑销售或借此推广商业服务。

**实机风险很高。** 非官方修改可能损坏照片或视频、导致数据丢失、无法开机、无法恢复原厂或机身永久损坏，也可能影响保修与维修。请先备份，无法接受风险请勿安装。校验和测试通过不能保证设备安全、稳定、兼容或可恢复。项目维护者不承担将模拟结果用于实机操作所造成的后果。

### 可以研究什么

| 源码 | 可以复现 | 没有覆盖 |
| --- | --- | --- |
| [处理器](emulator/arm_cpu.py) 与 [调试器](emulator/xpro3_sim/debugger.py) | 用自编 A32 短程序单步、设断点、观察内存、恢复检查点 | 仅支持部分指令，使用合成地址空间。无法直接加载更新文件或启动相机系统 |
| [虚拟时间](emulator/xpro3_sim/timeline.py) 与 [外设](emulator/xpro3_sim/peripherals.py) | 定时事件、状态变化、异常回退 | 实际电池、供电时序、执行器与中断控制器 |
| [机身控件](emulator/xpro3_body/) | 画幅、曝光、对焦、驱动模式、虚拟闪光和回放参数 | 实际测光、自动对焦性能、传感器、镜头和原厂图像处理 |
| [双卡](emulator/xpro3_body/cards.py) 与 [虚拟 FAT](emulator/xpro3_sim/virtual_fat.py) | 空间预留、写保护、换卡、成组提交失败 | 真实卡控制器、断电恢复、真实写入和冷启动 |
| [色表](emulator/xpro3_body/cube.py) 与 [会话](emulator/xpro3_body/lut_transition.py) | 自制色块、插值、预览与确认、失效请求 | 厂商色表、原厂成像和实拍色彩。多槽测试只检查状态隔离 |
| [显示模块](emulator/xpro3_body/web/) | 延迟返回、重用画面地址、回放放大框 | 完整网页、实机屏幕、字库与图标 |

这里没有构建好的模拟器、原厂或修改固件、启动文件、数据芯片内容、提取素材或私人样片。示例无需提供这些文件，也不连接相机或读卡器。

### 从合成测试开始

在 `simulator/` 目录使用干净的 Python 3.12 环境。下列步骤只执行源码和测试。

```sh
python -m pip install -r requirements.txt
python -B -m unittest discover -s tests -t .
python -B -m examples.roll
```

[36 张实验](examples/roll.py)把一组 JPEG 和 RAW 记为一次曝光，演示快门锁、过片、第 36 张返回 NORMAL 和原快门设置恢复。每一张仅生成内存中的记录，不会生成照片。示例的写入时间和容量为合成值。可从[异常测试](tests/test_roll.py)查看换卡、写保护和某个文件写入失败时的行为。

只研究处理器可直接用 Python 标准库运行 `python -B -m unittest tests.test_synthetic_debugger`。可选的显示测试用 Node.js 22 或更新版本运行 `node --test tests/test_xpro3_body_frame_loader.mjs`，无需浏览器或本地服务器。

### 使用边界

**独立研究声明。** X-Pro3-ModLab 为非官方独立研究项目。本项目不直接分发原厂固件或完整的修改版固件。使用者通过本地转换工具生成的文件均属非官方版本，其兼容性、稳定性及安全性未经富士胶片验证。

[非商业使用许可](LICENSE)仅覆盖本目录内的项目原创内容。商标、产品名称及第三方素材归各自权利人。请合法取得原厂固件并遵守适用法律和软件许可。本项目不授予第三方材料的使用或传播权限。未经许可，请勿转发生成的固件或启动文件。

**风险与隐私。** 遇到异常请停止重复尝试，保留版本与操作记录，必要时联系专业维修人员。请勿公开上传固件、设备序列号或个人资料。

## English

**This is an incomplete development simulator.** The source modules exercise selected behaviours with synthetic inputs. They may produce incorrect results or miss conditions that can freeze a camera. **Never treat a passing test as approval to flash a camera, prepare boot media or operate hardware.**

The project is free for personal, noncommercial study, research and discussion. We support genuine FUJIFILM firmware and recommend it for everyday photography. We advise against prolonged use of modifications and against using them for commercial or irreplaceable shoots. Do not sell, bundle, charge for distribution or installation, or promote paid services with this project.

**Real hardware is at serious risk.** Unofficial changes can corrupt photos or videos, erase data, prevent startup or recovery, permanently damage a camera and affect warranty or service. Back up your data first. Do not install if you cannot accept the risk. Successful checks cannot establish safety, stability, compatibility or recoverability. The maintainers accept no responsibility for the consequences of applying simulation results to physical devices.

### What is included

- A limited A32 interpreter, synthetic memory, breakpoints, virtual peripherals and a deterministic event queue. The [debugger tests](tests/test_synthetic_debugger.py) run short, hand-written examples.
- Host models of controls, framing, focus, exposure, shooting modes, flash, playback settings, virtual card transactions and FAT reads.
- In-memory LUT interpolation, transient selection state, display request ordering and zoom geometry. Multiple slot identifiers in tests exercise isolation only.

There is no prebuilt simulator, full web application, firmware loader, camera firmware, boot payload, chip dump, extracted artwork, vendor colour table or private photograph in this directory. The examples require none of these. They cannot boot the camera system or reproduce the physical power sequence, lens, sensor, image processor or card controller.

### Running the examples

In a clean Python 3.12 environment, run the three commands in the Chinese section from `simulator/`. The [roll example](examples/roll.py) records one virtual exposure per JPEG + RAW pair. It exercises the shutter lock, film advance and return to NORMAL after frame 36. It creates no photos. File sizes and delays are synthetic. [Failure cases](tests/test_roll.py) cover a card swap, write protection and one failed file in a pair.

For a standard-library-only check, run `python -B -m unittest tests.test_synthetic_debugger`. The optional display tests use Node.js 22 or newer and no browser. Run `node --test tests/test_xpro3_body_frame_loader.mjs`.

### Scope of use

**Independent research.** X-Pro3-ModLab is an independent, unofficial research project. We do not directly distribute original firmware or complete modified firmware. Files generated locally with the conversion tools are unofficial. FUJIFILM has not verified their compatibility, stability or safety.

The [noncommercial license](LICENSE) covers only project-authored material in this directory. Trademarks, names and third-party materials belong to their respective owners. Obtain genuine firmware lawfully and follow applicable laws and software licenses. This project grants no rights to third-party materials. Please do not redistribute generated firmware or boot files without permission.

**Risks and privacy.** If something goes wrong, avoid repeated attempts, record the version and steps, and seek professional repair advice if needed. Please do not upload firmware, device serial numbers or personal information to public sites.
