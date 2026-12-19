# 画幅工作台 · 从光标到主图

> 仅限非商业学习、研究和交流，禁止商用。详见[使用许可](../LICENSE)。

给空目录里的同事复做时，先让他复现「按 OK 正确，退出回放却变回同档 3:2」。再让他只换机型描述，不改算法。每次都记录第一个出错的观察点。历史机型的故障和分支见[开发实践](development.md)。

在解压后的 `xpro3-r02` 目录运行。以下数值除明确写出的机型尺寸、顺序与选项关系外均为教学输入。示例不需要相机。重定向 `>` 会覆盖同名文件，请选用空闲文件名。Windows 可把 `python3` 换成 `py -3`。

## 1 · 算出整张表

```sh
python3 -B scripts/aspect.py demo
python3 -B scripts/aspect.py rows
python3 -B scripts/aspect.py profile > model.json
```

`still` 应有 21 行，`sports` 只有 M 的 7 行。普通 M 65:24 在从 0 开始的第 10 号位置，提交值为 11。以普通 M 的 4416×2944 为边界，宽高均按 16 对齐，可取的最大精确矩形为 4160×1536，左、上边距分别为 128 和 704。运动 M 同一比例可有相同输出尺寸，但父画布不同，裁切起点也不同。原有的 16:9 记录沿用实测尺寸，避免强行套用新项对齐规则。

演示第一组为 `positive.status=match`。第二组只改了半按退出回放一路，`negative.conflicts` 应只列 `return_half_press`。独立核对正例的该字段仍为 11。

## 2 · 做一份可审查的观察表

```sh
python3 -B scripts/aspect.py template still M 65:24 FINE+RAW body > observed.json
python3 -B scripts/aspect.py check observed.json
```

刚产生的记录应为 `incomplete`，退出码 3。空白字段是 `null`。不要用 0 代替未知值，L 4:3 的合法编号恰好是 0。各项应从相同初始选择独立分岔。不要先转一格又把新的 JPEG 尺寸归给原选择。

| 观察字段 | 在何时取值 |
|---|---|
| `menu_codes` | 当前模式整份可导航列表的提交值顺序。隐藏行和占位行不计 |
| `highlight_code`、`footer_size` | 光标停住，尚未确认。尺寸填 [宽, 高] |
| `confirmed_code` | OK 返回后重新读选中值 |
| `return_play_key`、`return_half_press` | 分两次进入回放，分别按回放键、半按快门退出 |
| `return_settings`、`return_finder` | 分别进入扳手设置、切换取景器后重新读 |
| `next_detent` | 从原选择正转一格，档位不变，末项回到本档首项 |
| `jpeg_sof`、`raf_files` | 另起一拍，记录主 JPEG 帧头和同拍独立 RAF 的份数 |
| `stored_code` | `body` 为完整保存后独立恢复的键。`session` 为临时模式在主机保存副本中导出的兼容键 |

下列合成记录可粘贴至新建的 `case.json`。将 `source` 保留为 `synthetic`。

```json
{
  "source":"synthetic",
  "request":{"mode":"still","tier":"M","ratio":"65:24","quality":"FINE+RAW","target":"body"},
  "observed":{
    "menu_codes":[1,2,3,4,5,6,0,8,9,10,11,12,13,7,15,16,17,18,19,20,14],
    "highlight_code":11,"footer_size":[4160,1536],"confirmed_code":11,
    "return_play_key":11,"return_half_press":8,"return_settings":11,
    "return_finder":11,"next_detent":12,"jpeg_sof":[4160,1536],
    "raf_files":1,"stored_code":11
  }
}
```

```sh
python3 -B scripts/aspect.py check case.json
```

只应报半按分支期望 11。先核对回放退出发出的恢复请求，再找谁把同档键 8 写回。若菜单仍为 11、只在状态页显示 3:2，优先追显示反查。把 8 改为 11 后重跑应为 `match`。再仅将 `target` 改成 `session`，此时 `stored_code` 应期待 8，而当前会话仍期待 11。此项在主机副本上检查。**切勿为了核对而让临时启动的相机带着新增设置关机。**

| 退出码 | 含义 |
|---|---|
| 0 | 该来源下逐项匹配 |
| 2 | 格式、参数或配置不支持 |
| 3 | 缺观察值，或仍未声明来源 |
| 4 | 有冲突，可能也有缺项 |

`host` 表示独立的主机回放，`camera` 用于实机观察。脚本只能回显声明，不能鉴定来源。未掌握机内键时留空，勿照着期望填入。这个表假设单目的地、静态图像、正常 JPEG 或 JPEG+RAW 路径。纯 RAW 下另查档位锁与恢复，不用此表宣称任意画幅可拍。未知模式、非标准返回策略、备份多份 RAF 需另设期望。

## 3 · 换一台相机做对照

保存为 `other.json`。此例与任何实际设备无关。

```json
{
  "native":["3:2","1:1"],"added":["2:1"],"alignment":[8,4],
  "codes":{"A":[1,4,0],"B":[9,12,18]},
  "modes":{
    "photo":{"A":{"3:2":[6000,4000],"1:1":[4000,4000]},
             "B":{"3:2":[4500,3000],"1:1":[3000,3000]}},
    "crop":{"B":{"3:2":[3000,2000],"1:1":[2000,2000]}}
  }
}
```

```sh
python3 -B scripts/aspect.py --profile other.json rows
python3 -B scripts/aspect.py --profile other.json template photo B 2:1 NORMAL body > other-case.json
python3 -B scripts/aspect.py --profile other.json check other-case.json
```

`--profile` 写在子命令前，生成和检查要用同一份。第一条应看到 `photo` B 的 2:1 为 4496×2248，居中边距 [2,376]，正转一格回到 9。最后一条在没有填写前仍应返回 3。

- 每个模式按其 `modes` 对象中出现的档位顺序显示。不要让编辑器自动排序键。第一个原有比例定义裁切边界和临时兼容项。`codes` 按「原有列表 + 新增列表」配对，整个目录内唯一，可不连续。
- 目标比例约成 p:q。先求宽高对齐要求对倍数 k 的最小公倍数，再取适合父画布的最大 k，输出 kp × kq。仅对齐宽高，不保证起点、色阵列相位或内存对齐。奇数余量向右、下多留一像素。
- 若同一机型按场景复用相同数值但含义不同，应分开描述、附上下文对照。目标机型的允许项、回绕、RAW 策略、排列和起点要用原有模式验证。复杂机型先扩展 `registry` 与 `expectation`，增加一条与旧行为相反的测试再套新规则。

## 4 · 核对照片、空间和预览

只在有权分析的本地普通文件副本上检查主图。把 `sample.jpg` 换成自己的文件名。

```sh
python3 -B scripts/capture.py jpeg sample.jpg --expect still M 65:24
python3 -B scripts/capture.py jpeg sample.jpg --profile other.json --expect photo B 2:1
```

两条命令针对不同来源的照片。工具跳过应用段里的缩略图，检查常用 SOF0、SOF1、SOF2 的宽高、帧头分量编号的唯一性、首个扫描头长度及其分量编号是否唯一且属于帧头，另查文件末尾 EOI。尺寸冲突或末尾没有 EOI 返回 4，头部不符或格式不支持返回 2。含附加尾数据的文件需要另判。它不验证后续扫描、量化表或熵编码，不解码像素、不旋转、不读出 EXIF 内容。用四边标记和独立解码器再确认是否真裁切、是否有黑边，另外核对 EXIF、回放与 RAF。

容量例的 `--slot` 后依次是可用字节、分配单元字节、剩余可创建文件数。每个文件单独向上取整。`--jpeg`、`--raw` 由读者按对应画质和压缩设置给出单文件预算。

```sh
python3 -B scripts/capture.py estimate FINE+RAW --jpeg 4200000 --raw 33000000 --slot 900000000 32768 100
python3 -B scripts/capture.py estimate FINE+RAW --jpeg 4200000 --raw 33000000 --slot 900000000 32768 100 --slot 100000000 4096 30 --policy split
python3 -B scripts/capture.py estimate FINE --jpeg 1800 --peak-jpeg 3600 --slot 14336 1024 100
```

1. 单卡每组 37,257,216 字节，最多 24 组。若剩余文件数只有 1，双格式完整组数为 0。
2. `split` 假设第一卡存 RAW、第二卡存 JPEG，取 27 和 23 的较小值 23。换成 `backup` 两卡各存完整组合，再取较小值。
3. 仅 JPEG 的教学峰值模型，前三张各占 4096，随后每张 2048，刚好够 4 张。把 14336 降到 14335，应变 3 张。没有峰值观测就省略 `--peak-jpeg`。模型不自动推断机身保留量或真实文件大小。

检查预览平面时，前四项依次是分配长度、消费端行距、每像素字节数、首像素偏移，均按字节。末两项是像素宽、高。生产端行距应来自同一帧、同一平面。

```sh
python3 -B scripts/capture.py surface 2764800 2880 2 0 1440 960 --source-stride 2880
python3 -B scripts/capture.py surface 2764800 1440 2 0 1440 960
python3 -B scripts/capture.py surface 2764800 1440 2 0 720 960 --source-stride 2880
```

依次应为无问题、`row_crossing`、`different_source_stride`。后两条退出码为 4。第三条虽然 `within_bounds=true`，每行起点依然会错。无源行距时不会做该项比较。该工具限于行首从缓冲区零点开始的连续单平面。多平面需分别核对，切块、翻转、负行距、复用和异步提交需另建模型。
