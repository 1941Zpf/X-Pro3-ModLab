"""X-Pro3 playback menus and in-memory RGB models.

The caller owns the album, playback cursor, protection flags and confirmation
dialogs. Pass the active image to edit() only after checking its eligibility.
No paths, camera transports, image decoders or firmware execution are involved.
"""

from functools import lru_cache
from random import Random

from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps

from emulator.xpro3_sim import config

from .catalog import Field, branch, action, toggle, walk


_MANUAL = "https://fujifilm-dsc.com/zhs/manual/x-pro3/"
SOURCES = tuple(_MANUAL + page for page in (
    "playback/menu_playback/index.html",
    "playback/viewing_pictures/index.html",
    "playback/display/index.html",
    "menu_setup/save_data_set-up/index.html",
    "menu_setup/connection_setting/index.html",
    "first_step/insert_card/index.html",
    "menu_shooting/image_quality_setting/index.html",
    "taking_photo/hdr/index.html",
    "technical_notes/spec/index.html",
    "x-pro3_nfg_omw_zhs_s_f.pdf",
))

# The real dial and focus stick are continuous controls. These are simulator
# steps, expressed as magnification and percentage of available pan travel.
ZOOM_STEPS = (1, 1.25, 1.5, 2, 3, 4, 6, 8, 12, 16)
_PAN = tuple(range(-100, 101, 10))
_SLOTS = ("卡槽 1", "卡槽 2")
_STRENGTH = ("关", "弱", "强")
_FILMS = config.config_options("stock")["film"]
_SIZES = tuple(f"{tier} {ratio}" for tier in config.FULL for ratio in config.RATIOS[:3])


def _raw_fields():
    def level(name, title, values=None):
        return Field("pb_raw_" + name, title, values or config.VALUES[name], 0, effect="model")

    def strength(name, title):
        return Field("pb_raw_" + name, title, config.VALUES["grain"], "OFF",
                     labels=_STRENGTH, effect="model")

    return branch("pb_raw", "RAW 处理", (
        action("pb_raw_reflect", "反映拍摄条件", note="将这张照片的拍摄参数载入处理菜单"),
        Field("pb_raw_type", "文件类型", ("JPEG", "TIFF"), "JPEG",
              note="记录虚拟副本的格式，不编码文件"),
        Field("pb_raw_size", "图像尺寸", _SIZES, "L 3:2",
              labels=tuple(v.replace(":", " 比 ") for v in _SIZES), effect="model"),
        Field("pb_raw_quality", "图像质量", ("FINE", "NORMAL"), "FINE",
              labels=("精细", "标准"), note="只记录 JPEG 质量档位"),
        Field("pb_raw_ev", "增感/减感处理", tuple(range(-6, 10)), 0,
              labels=tuple(f"{n / 3:+.2f} EV" if n else "0 EV" for n in range(-6, 10)),
              effect="model", note="每格三分之一档"),
        Field("pb_raw_dynamic", "动态范围", config.VALUES["dynamic"], "DR100",
              labels=("自动", "100%", "200%", "400%"), effect="model"),
        Field("pb_raw_priority", "D 范围优先级", ("OFF", "AUTO", "WEAK", "STRONG"), "OFF",
              labels=("关", "自动", "弱", "强"), effect="model"),
        Field("pb_raw_film", "胶片模拟", _FILMS, "PROVIA", effect="model",
              labels=("标准 PROVIA", "鲜艳 Velvia", "柔和 ASTIA", "经典正片",
                      "专业负片高对比", "专业负片标准", "经典负片", "影院 ETERNA",
                      "ACROS", "ACROS 黄滤镜", "ACROS 红滤镜", "ACROS 绿滤镜",
                      "黑白", "黑白黄滤镜", "黑白红滤镜", "黑白绿滤镜", "棕褐色")),
        branch("pb_raw_mono", "黑白", (
            level("warm", "暖色与冷色", tuple(range(-18, 19))),
            level("green", "绿色与洋红", tuple(range(-18, 19))),
        )),
        branch("pb_raw_grain_menu", "颗粒效果", (
            strength("grain", "强度"),
            Field("pb_raw_grain_size", "颗粒大小", ("SMALL", "LARGE"), "SMALL",
                  labels=("小", "大"), effect="model"),
        )),
        strength("chrome", "彩色效果"),
        strength("blue", "彩色 FX 蓝色"),
        Field("pb_raw_wb", "白平衡", config.WB, "AUTO", effect="model",
              labels=("自动", "自定义 1", "自定义 2", "自定义 3", "色温", "晴天", "阴天",
                      "日光色荧光灯", "暖白色荧光灯", "冷白色荧光灯", "白炽灯", "水下"),
              note="自定义档沿用虚拟图像的白平衡"),
        Field("pb_raw_kelvin", "色温", tuple(range(2500, 10001, 10)), 5500, effect="model",
              note="每格调整 10 K"),
        branch("pb_raw_shift", "白平衡偏移", (
            level("wb_r", "红色偏移"), level("wb_b", "蓝色偏移"),
        )),
        branch("pb_raw_curve", "色调曲线", (
            level("highlight", "高光色调"), level("shadow", "阴影色调"),
        )),
        level("colour", "色彩"),
        level("sharp", "锐度"),
        level("noise", "降噪功能"),
        level("clarity", "清晰度", tuple(range(-5, 6))),
        toggle("pb_raw_lmo", "镜头调整优化器", effect="model", note="用轻度边缘增强近似"),
        Field("pb_raw_space", "色彩空间", ("sRGB", "Adobe RGB"), "sRGB",
              note="只记录目标色彩空间，预览保持 RGB"),
        Field("pb_raw_hdr", "HDR", ("OFF", "AUTO", 200, 400, 800, "PLUS"),
              "OFF", labels=("关", "自动", "200%", "400%", "800%", "增强"), effect="model",
              note="单张预览只压缩反差，无法恢复已丢失的细节"),
        action("pb_raw_preview", "预览副本", note="回放 RAW 时可用 Q 键预览"),
        action("pb_raw_save", "保存处理副本"),
    ), note="在内存中用虚拟 RGB 底图模拟显影，不解码 RAF")


@lru_cache(maxsize=1)
def fields():
    """The 19 items of the playback tab, in manual order."""
    return (branch("pb_menu", "播放菜单", (
        action("pb_switch_slot", "切换卡槽", note="切换回放来源，拍摄卡槽不变"),
        _raw_fields(),
        branch("pb_erase", "删除", (
            action("pb_delete", "单幅画面"),
            action("pb_mark", "选中或取消当前画面"),
            action("pb_delete_selected", "已选画面"),
            action("pb_delete_all", "所有画面", note="仅删除当前虚拟卡中未受保护的画面"),
        )),
        toggle("pb_delete_pair", "同时删除（RAW 卡槽 1 / JPG 卡槽 2）", effect="model",
               note="删除分卡拍摄的 RAW 时一并删除配对的 JPEG，反向不联动"),
        branch("pb_crop_menu", "裁剪", (
            Field("pb_crop_zoom", "放大倍率", ZOOM_STEPS, 2,
                  labels=tuple(f"{z} 倍" for z in ZOOM_STEPS), effect="model"),
            Field("pb_crop_x", "水平位置", _PAN, 0, effect="model", note="负值偏左，正值偏右"),
            Field("pb_crop_y", "垂直位置", _PAN, 0, effect="model", note="负值偏上，正值偏下"),
            action("pb_zoom", "切换回放变焦", note="放大查看或返回全图，不生成副本"),
            action("pb_crop", "保存裁剪副本", note="裁剪框的宽高比固定为 3 比 2"),
        )),
        branch("pb_resize_menu", "调整尺寸", (
            Field("pb_resize_percent", "边长比例", (75, 50, 25), 50,
                  labels=("75%", "50%", "25%"), effect="model",
                  note="模拟器按原图边长等比缩小"),
            action("pb_resize", "保存缩小副本"),
        )),
        branch("pb_protect_menu", "保护", (
            action("pb_protect", "保护或解除当前画面", note="保护后移除传输标记"),
            action("pb_protect_all", "保护所有"),
            action("pb_unprotect_all", "重设所有"),
        )),
        branch("pb_rotate_menu", "图像旋转", (
            Field("pb_angle", "旋转方向", (90, -90, 180), 90,
                  labels=("顺时针 90°", "逆时针 90°", "旋转 180°"), effect="model"),
            action("pb_rotate", "应用回放方向", note="只改变回放显示，受保护的画面不能旋转"),
        )),
        action("pb_redeye", "红眼修正", note="在未修正的非 RAW 照片中查找小红斑，可能误判"),
        toggle("pb_voice", "语音备注设置", note="仅保存开关，不访问麦克风"),
        branch("pb_rating_menu", "评级", (
            Field("pb_rating", "星级", tuple(range(6)), 0,
                  labels=("无星",) + tuple("★" * i for i in range(1, 6)), effect="model"),
            action("pb_rate", "应用到当前画面"),
        )),
        branch("pb_copy_menu", "复制", (
            action("pb_copy", "复制单幅画面"),
            action("pb_copy_all", "复制所有画面"),
        ), note="从当前回放卡复制到另一张虚拟卡，空间用尽时停止"),
        branch("pb_transfer_menu", "图像传输预定", (
            action("pb_transfer", "选择帧", note="最多标记 999 张本机未保护的普通照片"),
            action("pb_transfer_reset", "重置预定"),
        ), note="仅管理虚拟传输标记，不上传"),
        action("pb_wireless", "无线通信", effect="external", note="不连接手机"),
        action("pb_slideshow", "幻灯片式播放", note="开始或停止自动翻页"),
        branch("pb_book", "照相簿助手", (
            action("pb_book_new", "新建照相簿"),
            action("pb_book_mark", "选择或移除当前照片"),
            action("pb_book_all", "全选"),
            action("pb_book_cover", "设为封面"),
            action("pb_book_finish", "完成照相簿"),
            action("pb_book_view", "查看照相簿"),
            action("pb_book_edit", "编辑照相簿"),
            action("pb_book_delete", "删除照相簿", note="保留照片"),
        ), note="每本最多 300 张，默认以首张照片为封面"),
        action("pb_pc_save", "PC 自动保存", effect="external", note="不向电脑传输照片"),
        branch("pb_dpof", "打印预约（DPOF）", (
            toggle("pb_print_date", "显示日期"),
            Field("pb_print_count", "打印份数", tuple(range(100)), 1, note="选 0 份可取消该照片"),
            action("pb_print_order", "更新当前画面预约"),
            action("pb_print_reset", "重设所有"),
        ), note="只保留虚拟预约，每卡最多 999 张照片"),
        action("pb_instax_print", "instax 打印机打印", effect="external", note="不连接打印机"),
    )),)


def _connection():
    access = ("easy", "list", "manual")
    modes = ("简单设置", "从网络列表中选择", "输入网络名称")
    return branch("pb_connection", "连接设置", (
        branch("pb_phone", "蓝牙/智能手机设置", (
            action("pb_pair", "配对注册", effect="external", note="不搜索设备"),
            Field("pb_target", "选择配对目的地", ("none", "phone", "tablet"), "none",
                  labels=("无连接", "虚拟手机", "虚拟平板")),
            action("pb_unpair", "删除配对注册", note="清除虚拟目的地"),
            toggle("pb_bluetooth", "蓝牙开关"),
            toggle("pb_auto_transfer", "自动图像传输指令", note="仅供虚拟照片标记使用"),
            toggle("pb_sync_location", "智能手机位置同步", note="不读取位置"),
            Field("pb_name", "相机名称", ("X-Pro3", "X-Pro3 A", "X-Pro3 B"), "X-Pro3"),
            toggle("pb_off_transfer", "断电时的图像传输"),
            toggle("pb_phone_resize", "缩小传至手机的图像", "ON"),
        )),
        branch("pb_network", "网络设置", (
            Field("pb_access", "无线接入点设置", access, "easy", labels=modes),
            Field("pb_ssid", "无线网络名称", ("SIM-A", "SIM-B"), "SIM-A"),
            branch("pb_ip_settings", "无线 IP 地址设置", (
                Field("pb_ip_mode", "分配方式", ("AUTO", "manual"), "AUTO", labels=("自动", "手动")),
                Field("pb_ip", "IP 地址", ("192.0.2.2", "192.0.2.3"), "192.0.2.2"),
                Field("pb_mask", "网络掩码", ("255.255.255.0", "255.255.255.128"), "255.255.255.0"),
                Field("pb_gateway", "网关地址", ("192.0.2.1", "192.0.2.126"), "192.0.2.1"),
            )),
        )),
        branch("pb_pc", "PC 自动保存", (
            Field("pb_pc_setup", "设置自动保存的电脑", access, "easy", labels=modes),
            Field("pb_pc_target", "目的地电脑", ("none", "pc1", "pc2"), "none",
                  labels=("未登记", "虚拟电脑 1", "虚拟电脑 2")),
            action("pb_pc_forget", "删除登记的目的地电脑"),
            action("pb_pc_info", "上一连接的详细信息", effect="external", note="模拟器没有联机记录"),
        )),
        branch("pb_instax", "instax 打印机连接设定", (
            Field("pb_printer", "打印机名称", ("none", "instax-A", "instax-B"), "none",
                  labels=("未设置", "虚拟打印机 A", "虚拟打印机 B")),
            action("pb_printer_pair", "连接打印机", effect="external", note="不收集密码"),
        )),
        Field("pb_pc_mode", "PC 连接模式",
              ("reader", "usb_auto", "usb_fixed", "wifi_fixed", "usb_raw"), "reader",
              labels=("USB 读卡器", "USB 自动联机拍摄", "USB 固定联机拍摄",
                      "无线固定联机拍摄", "USB RAW 转换和备份恢复")),
        toggle("pb_usb_power", "USB 电源设置", "ON"),
        action("pb_connection_info", "信息", effect="external", note="不读取设备地址"),
        action("pb_reset_wireless", "重置无线设置", note="只还原模拟器中的无线参数"),
    ), note="使用虚拟预设，不发起连接、不读取设备信息")


@lru_cache(maxsize=1)
def storage_fields():
    """Two subtrees for the setup tab. Formatting belongs to user settings."""
    storage = branch("pb_storage", "保存数据设置", (
        Field("pb_counter", "画面计数规则", ("continuous", "renew"), "continuous",
              labels=("连续", "清零"), note="清零在换卡或格式化后生效"),
        toggle("pb_keep_original", "保持原始图像", note="用于拍摄时的红眼修正"),
        branch("pb_names", "编辑文件名", (
            Field("pb_srgb_prefix", "sRGB 前缀", ("DSCF", "FUJI", "XPRO"), "DSCF"),
            Field("pb_adobe_prefix", "Adobe RGB 前缀", ("_DSF", "_FUJ", "_XPR"), "_DSF"),
        ), note="普通单拍按色彩空间选用前缀。sRGB 可编辑四位，Adobe RGB 首位固定为下划线。"),
        Field("policy", "卡槽设置（静态图像）", config.VALUES["policy"], "sequential",
              labels=("单卡（模拟）", "依次", "备份", "RAW / JPEG"), effect="model",
              note="分卡只对同时拍摄 RAW 和 JPEG 的照片生效"),
        Field("pb_still_slot", "选择卡槽（照片顺序）", (1, 2), 1, labels=_SLOTS, effect="model"),
        Field("pb_movie_slot", "选择卡槽（视频）", (1, 2), 1, labels=_SLOTS, effect="model"),
        branch("pb_folder", "选择文件夹", (
            Field("pb_folder_name", "选择文件夹", ("100_FUJI", "101XPRO3", "102PHOTO"), "100_FUJI"),
            Field("pb_new_folder", "创建文件夹", ("_FUJI", "XPRO3", "PHOTO"), "_FUJI",
                  note="仅保存五位虚拟名称，不创建本地目录"),
        )),
        branch("pb_copyright", "版权信息", (
            action("pb_show_credit", "显示版权信息"),
            Field("pb_author", "输入作者信息", ("", "摄影师甲", "摄影师乙"), "",
                  labels=("未设置", "摄影师甲", "摄影师乙")),
            Field("pb_owner", "输入版权信息", ("", "个人", "工作室"), "",
                  labels=("未设置", "个人", "工作室")),
            action("pb_clear_credit", "删除版权信息", note="已拍画面保持原有信息"),
        ), note="模拟器只使用虚拟署名"),
        toggle("pb_geotag", "地理标记", note="只保存开关，不获取真实位置"),
    ))
    return storage, _connection()


def disabled(key, settings):
    """Only guard settings here. The caller checks the selected photo itself."""
    if key == "pb_still_slot" and settings.get("policy", "sequential") != "sequential":
        return "请先将照片卡槽设置为依次"
    if key in ("pb_ip", "pb_mask", "pb_gateway") and settings.get("pb_ip_mode") != "manual":
        return "请先选择手动分配地址"
    if key == "pb_ssid" and settings.get("pb_access", "easy") == "easy":
        return "请先选择网络列表或手动输入"
    if key in ("pb_raw_quality", "pb_raw_size") and settings.get("pb_raw_type") in ("TIFF", "TIFF8", "TIFF16"):
        return "TIFF 使用完整图像，不设置 JPEG 质量和尺寸"
    if key == "pb_raw_kelvin" and settings.get("pb_raw_wb") != "K":
        return "请先将白平衡设为色温"
    if key in ("pb_raw_mono", "pb_raw_warm", "pb_raw_green"):
        if not settings.get("pb_raw_film", "PROVIA").startswith(("ACROS", "MONOCHROME")):
            return "请先选用 ACROS 或黑白胶片"
    if key in ("pb_raw_colour", "pb_raw_chrome", "pb_raw_blue"):
        if settings.get("pb_raw_film", "PROVIA").startswith(("ACROS", "MONOCHROME", "SEPIA")):
            return "当前胶片使用单色调"
    if key == "pb_raw_grain_size" and settings.get("pb_raw_grain", "OFF") == "OFF":
        return "请先开启颗粒效果"
    if key in ("pb_raw_dynamic", "pb_raw_curve", "pb_raw_highlight", "pb_raw_shadow"):
        if settings.get("pb_raw_priority", "OFF") != "OFF":
            return "请先关闭 D 范围优先级"
    return ""


@lru_cache(maxsize=1)
def _choices():
    return {f.key: f for f in walk(fields() + storage_fields()) if f.values}


def _value(settings, key):
    field = _choices()[key]
    return field.check(settings.get(key, field.default))


def setup_patch(key):
    """Return only the local changes for one setup action, or None if unhandled."""
    if key == "pb_reset_wireless":
        return {f.key: f.default for f in walk(storage_fields()[1].children)
                if f.values and f.key not in ("pb_pc_mode", "pb_usb_power")}
    return {
        "pb_unpair": {"pb_target": "none"},
        "pb_pc_forget": {"pb_pc_target": "none"},
        "pb_clear_credit": {"pb_author": "", "pb_owner": ""},
    }.get(key)


def record_plan(settings, *, first_full=False):
    """Return the virtual output IDs used by the old simulator, e.g. ('R1', 'J2').

    The caller checks space and write protection. first_full refers to the
    preferred sequential slot. The simulator's extra single mode uses slot 1.
    """
    if settings.get("drive") == "movie":
        return (f"V{_value(settings, 'pb_movie_slot')}",)
    policy = _value(settings, "policy")
    quality = settings.get("quality", "FINE")
    if quality not in config.QUALITY:
        raise ValueError("无效的照片质量")
    kinds = ("R",) if quality == "RAW" else ("J", "R") if quality.endswith("+RAW") else ("J",)
    if policy == "split" and len(kinds) == 2:
        return ("R1", "J2")
    if policy == "backup":
        return tuple(f"{kind}{slot}" for slot in (1, 2) for kind in kinds)
    slot = _value(settings, "pb_still_slot") if policy == "sequential" else 1
    if first_full and policy != "single":
        slot = 3 - slot
    return tuple(f"{kind}{slot}" for kind in kinds)


def viewport(size, settings, *, crop=False):
    """Pillow box for stick navigation. Only a saved crop has a fixed aspect."""
    w, h = size
    if w < 1 or h < 1:
        raise ValueError("图像为空")
    z = _value(settings, "pb_crop_zoom")
    if crop:
        if w < 3 or h < 2:
            raise ValueError("图像太小，无法按 3 比 2 裁剪")
        unit = max(1, int(min(w / 3, h / 2) / z))
        width, height = 3 * unit, 2 * unit
    else:
        width, height = max(1, round(w / z)), max(1, round(h / z))
    x = round((w - width) * (_value(settings, "pb_crop_x") + 100) / 200)
    y = round((h - height) * (_value(settings, "pb_crop_y") + 100) / 200)
    return x, y, x + width, y + height


def thumbnails(images, selected=0, *, count=9, size=(900, 600)):
    """Render one 9- or 100-frame page. selected is a zero-based album index.

    Only the visible entries of the image sequence are accessed. The caller
    supplies already oriented frames and handles moving or opening the cursor.
    """
    if type(count) is not int or count not in (9, 100):
        raise ValueError("多幅回放只支持 9 幅或 100 幅")
    if type(selected) is not int or not 0 <= selected < len(images):
        raise ValueError("当前画面不在相册中")
    side = 3 if count == 9 else 10
    w, h = size
    if type(w) is not int or type(h) is not int or min(w, h) < 3 * side:
        raise ValueError("回放窗口太小")
    page = selected // count * count
    sheet = Image.new("RGB", size, "black")
    border = max(1, min(w, h) // 300)
    for index in range(page, min(len(images), page + count)):
        row, col = divmod(index - page, side)
        x, y = col * w // side, row * h // side
        right, bottom = (col + 1) * w // side, (row + 1) * h // side
        frame = images[index]
        if not isinstance(frame, Image.Image) or not min(frame.size):
            raise ValueError("缩略图需要非空的虚拟画面")
        scale = min((right - x - border * 2) / frame.width, (bottom - y - border * 2) / frame.height)
        target = tuple(max(1, round(v * scale)) for v in frame.size)
        thumb = frame.resize(target, Image.Resampling.LANCZOS, reducing_gap=2.0)
        sheet.paste(thumb.convert("RGB"), ((x + right - target[0]) // 2, (y + bottom - target[1]) // 2))
        if index == selected:
            for edge in ((x, y, right, y + border), (x, bottom - border, right, bottom),
                         (x, y, x + border, bottom), (right - border, y, right, bottom)):
                sheet.paste("white", edge)
    return sheet


def _redeye(rgb):
    # Reject broad red areas using the proportion of red pixels nearby.
    # Small saturated spots can still be false positives. No face detection.
    red, green, blue = rgb.split()
    excess = ImageChops.subtract(red, ImageChops.lighter(green, blue))
    mask = excess.point([255 if v >= 85 else 0 for v in range(256)])
    if not mask.getbbox():
        return rgb
    density = mask.filter(ImageFilter.BoxBlur(max(4, min(rgb.size) // 32)))
    sparse = density.point([255 if v < 55 else 0 for v in range(256)])
    target = ImageChops.multiply(mask, sparse)
    red = Image.composite(Image.blend(green, blue, 0.5), red, target)
    return Image.merge("RGB", (red, green, blue))


def edit(image, op, settings):
    """Return an independent RGB view, leaving the photo and settings untouched.

    Use the menu action key or its short name (e.g. pb_crop or crop). Zoom and
    rotation are display views. Save resize, crop and RAW results as new virtual
    photos. For redeye skip saving when the returned pixels are unchanged.
    """
    if not isinstance(image, Image.Image) or min(image.size) < 1:
        raise ValueError("需要非空的虚拟图像")
    if not isinstance(op, str):
        raise ValueError("无效的回放操作")
    op = op.removeprefix("pb_")
    rgb = image.convert("RGB")
    rgb.info.clear()
    if op in ("copy", "copy_all"):
        return rgb
    if op == "rotate":
        direction = {90: Image.Transpose.ROTATE_270, -90: Image.Transpose.ROTATE_90,
                     180: Image.Transpose.ROTATE_180}
        return rgb.transpose(direction[_value(settings, "pb_angle")])
    if op in ("crop", "zoom"):
        return rgb.crop(viewport(rgb.size, settings, crop=op == "crop"))
    if op == "resize":
        scale = _value(settings, "pb_resize_percent") / 100
        size = tuple(max(1, int(v * scale)) for v in rgb.size)
        if size == rgb.size:
            raise ValueError("图像已是最小尺寸")
        return rgb.resize(size, Image.Resampling.LANCZOS)
    if op == "redeye":
        return _redeye(rgb)
    if op in ("raw", "raw_preview", "raw_save"):
        return _develop(rgb, raw_recipe(settings))
    raise ValueError("此操作不属于回放图像编辑")


# Translate only the saved photo's relevant choices. In particular capture
# compensation is already in the image, while push/pull starts at zero.
_IQ = {
    "priority": "iq_d_priority", "warm": "iq_warm", "green": "iq_green",
    "grain_size": "iq_grain_size", "chrome": "iq_chrome", "blue": "iq_blue",
    "clarity": "iq_clarity", "lmo": "iq_lmo", "space": "iq_space", "hdr": "drv_hdr",
}


def raw_from_shot(shot_settings):
    """Flat settings patch for pb_raw_reflect. Use the capture snapshot."""
    shot = dict(shot_settings)
    shot.setdefault("size", f"{shot.get('tier', 'L')} {shot.get('ratio', '3:2')}")
    shot["quality"] = shot.get("quality", "FINE").split("+")[0]
    if shot.get("drive") != "hdr":
        shot["drv_hdr"] = "OFF"
    patch = {}
    for key, field in _choices().items():
        if key.startswith("pb_raw_"):
            name = key.removeprefix("pb_raw_")
            v = None if name in ("ev", "type") else shot.get(_IQ.get(name, name))
            patch[key] = v if v in field.values else field.default
    return patch


def raw_recipe(settings):
    """Return an independent processing recipe with the shooting menu's names.

    type and ev are the virtual output type and *additional* exposure thirds.
    Never write this recipe into live camera settings.
    """
    recipe = {}
    for key in _choices():
        if key.startswith("pb_raw_"):
            name = key.removeprefix("pb_raw_")
            recipe[_IQ.get(name, name)] = _value(settings, key)
    if recipe["type"] == "TIFF":
        recipe.update(size="L 3:2", quality="FINE")
    if recipe["iq_d_priority"] != "OFF":
        recipe.update(dynamic="DR100", highlight=0, shadow=0)
    recipe["tier"], recipe["ratio"] = recipe["size"].split()
    return recipe


# Display approximations only. These do not import the camera pipeline or
# construct a firmware runtime. An unmodified PROVIA preview is a pass-through.
_FILM_STYLE = {
    # Saturation and contrast
    "PROVIA": (1, 1), "Velvia": (1.30, 1.12), "ASTIA": (1.08, 0.92),
    "CLASSIC CHROME": (0.72, 1.09), "PRO Neg. Hi": (0.90, 1.12),
    "PRO Neg. Std": (0.86, 0.93), "CLASSIC Neg.": (0.82, 1.20),
    "ETERNA": (0.68, 0.84),
}
_WHITE = {
    "DAYLIGHT": (1.015, 1, 0.98), "SHADE": (1.18, 1.03, 0.84),
    "FLUORESCENT": (0.96, 0.90, 1.16), "FLUORESCENT 2": (1.03, 0.94, 1.07),
    "FLUORESCENT 3": (1.09, 0.93, 0.98), "INCANDESCENT": (0.76, 1, 1.38),
    "UNDERWATER": (1.5, 1.04, 0.78),
}


def _tone(rgb, p):
    # WB and push/pull in linear light. Tone sliders work in display space.
    r, g, b = _WHITE.get(p["wb"], (1, 1, 1))
    if p["wb"] == "K":
        r = (p["kelvin"] / 5500) ** 0.41
        b = 1 / r
    gains = (r * 2 ** (p["wb_r"] / 28), g, b * 2 ** (p["wb_b"] / 28))
    exposure = 2 ** (p["ev"] / 3)
    dr = {"DR100": 0, "DR200": 0.14, "DR400": 0.27, "AUTO": 0.07}[p["dynamic"]]
    compress = {"OFF": 0, "WEAK": 0.20, "AUTO": 0.28, "STRONG": 0.40}[p["iq_d_priority"]]
    hdr = {"OFF": 0, "AUTO": 0.23, 200: 0.13, 400: 0.25, 800: 0.37, "PLUS": 0.49}[p["drv_hdr"]]
    table = []
    for gain in gains:
        for i in range(256):
            x = i / 255
            y = (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) * gain * exposure
            y = y / (1 + dr * y)
            x = min(1, 12.92 * y if y <= 0.0031308 else 1.055 * y ** (1 / 2.4) - 0.055)
            tone = p["highlight"] if x > 0.5 else p["shadow"]
            x += x * (1 - x) * (x - 0.5) * (0.42 * tone - 4 * max(compress, hdr))
            table.append(max(0, min(255, round(255 * x))))
    return rgb.point(table)


def _film(rgb, p):
    film = p["film"]
    if film == "SEPIA":
        return ImageOps.colorize(rgb.convert("L"), (26, 13, 5), (255, 242, 204))
    if film.startswith(("ACROS", "MONOCHROME")):
        weights = {"": (0.299, 0.587, 0.114), "Ye": (0.42, 0.54, 0.04),
                   "R": (0.72, 0.26, 0.02), "G": (0.20, 0.74, 0.06)}
        gray = rgb.convert("L", (*weights[film.partition("+")[2]], 0))
        if film.startswith("ACROS"):
            gray = ImageEnhance.Contrast(gray).enhance(1.15)
        warm, green = p["iq_warm"], p["iq_green"]
        tint = (1.4 * warm - green, 0.8 * green - 0.35 * warm, -1.8 * warm - green)
        return Image.merge("RGB", tuple(
            gray.point([round(i + shift * 4 * i * (255 - i) / 255 ** 2) for i in range(256)])
            for shift in tint))
    saturation, contrast = _FILM_STYLE[film]
    saturation *= 1 + p["colour"] / 10
    if saturation != 1:
        rgb = ImageEnhance.Color(rgb).enhance(saturation)
    if contrast != 1:
        rgb = ImageEnhance.Contrast(rgb).enhance(contrast)
    if p["iq_chrome"] != "OFF" or p["iq_blue"] != "OFF":
        red, green, blue = rgb.split()
        yellow = ImageChops.lighter(red, green)
        depth = {"WEAK": 0.08, "STRONG": 0.16}
        for key, a, b in (("iq_chrome", yellow, blue), ("iq_blue", blue, yellow)):
            if p[key] != "OFF":
                dark = ImageEnhance.Brightness(rgb).enhance(1 - depth[p[key]])
                rgb = Image.composite(dark, rgb, ImageChops.subtract(a, b))
    return rgb


def _develop(rgb, p):
    if p["type"] == "JPEG":
        # Scale the nominal camera dimensions to the available preview.
        # This preserves the L/M/S size relationship without enlarging pixels.
        def dimensions(tier):
            w, h, wide = config.FULL[tier]
            return {"3:2": (w, h), "1:1": (h, h), "16:9": (w, wide)}[p["ratio"]]

        w, h = dimensions("L")
        scale = min(1, rgb.width / w, rgb.height / h)
        size = tuple(max(1, round(v * scale)) for v in dimensions(p["tier"]))
        if rgb.size != size:
            rgb = ImageOps.fit(rgb, size, method=Image.Resampling.LANCZOS)
    rgb = _film(_tone(rgb, p), p)
    if p["noise"] > 0:
        rgb = rgb.filter(ImageFilter.GaussianBlur(p["noise"] * 0.24))
    elif p["noise"] < 0:
        rgb = rgb.filter(ImageFilter.UnsharpMask(0.7, -12 * p["noise"], 0))
    if p["sharp"]:
        rgb = ImageEnhance.Sharpness(rgb).enhance(1 + p["sharp"] / 4)
    if p["iq_clarity"]:
        radius = max(2, min(rgb.size) / 80)
        rgb = Image.blend(rgb, rgb.filter(ImageFilter.GaussianBlur(radius)), -p["iq_clarity"] / 12)
    if p["iq_lmo"] == "ON":
        rgb = rgb.filter(ImageFilter.UnsharpMask(1.2, 25, 2))
    if p["grain"] != "OFF":
        # A local deterministic generator keeps Q preview and save identical.
        step = 2 if p["iq_grain_size"] == "LARGE" else 1
        w, h = ((v + step - 1) // step for v in rgb.size)
        grain = Image.frombytes("L", (w, h), Random(103).randbytes(w * h))
        amp = 7 if p["grain"] == "WEAK" else 14
        grain = grain.point([128 + round(amp * (i / 127.5 - 1)) for i in range(256)])
        if step > 1:
            grain = grain.resize(rgb.size, Image.Resampling.NEAREST)
        rgb = ImageChops.add(rgb, grain.convert("RGB"), offset=-128)
    return rgb
