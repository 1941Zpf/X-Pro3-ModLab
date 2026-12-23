"""Camera inputs, projection into effective shooting settings, host optical model."""
from math import log2

RATIOS = ("3:2","16:9","1:1","65:24","5:4","7:6","4:3")
FILMS = ("PROVIA","Velvia","ASTIA","CLASSIC CHROME","RA","PRO Neg. Hi","PRO Neg. Std",
         "CLASSIC Neg.","NN","ETERNA","ACROS","ACROS+Ye","ACROS+R","ACROS+G",
         "MONOCHROME","MONOCHROME+Ye","MONOCHROME+R","MONOCHROME+G","SEPIA")
DRIVES = ("still","burst","es_burst","es_crop","ae_bkt","iso_bkt","wb_bkt","hdr","multiple","filter","sports","movie")
CROPPED = ("sports","es_crop")
WB = ("AUTO","CUSTOM 1","CUSTOM 2","CUSTOM 3","K","DAYLIGHT","SHADE","FLUORESCENT",
      "FLUORESCENT 2","FLUORESCENT 3","INCANDESCENT","UNDERWATER")
ISO = ("AUTO",160,200,250,320,400,500,640,800,1000,1250,1600,2000,2500,3200,4000,5000,6400,8000,10000,12800)
STOPS = ("AUTO",1,2,4,8,15,30,60,125,250,500,1000,2000,4000,8000)
APERTURES = ("AUTO",1.4,2,2.8,4,5.6,8,11,16,22)
DIALS = ("C","+3","+2","+1","0","-1","-2","-3")
WB_K = (2500,3200,4000,4500,5000,5500,6000,6500,7000,8000,9000,10000)
RESOLUTIONS = {"4K":(3840,2160), "DCI 4K":(4096,2160), "FHD":(1920,1080), "DCI FHD":(2048,1080)}
FULL = {"L":(6240,4160,3512),"M":(4416,2944,2488),"S":(3120,2080,1760)}
SPORT = (4992,3328,2808)
QUALITY = ("FINE","NORMAL","FINE+RAW","NORMAL+RAW","RAW")
NAMES = {
    "size":"图像尺寸", "quality":"图像质量","film":"胶片模拟","wb":"白平衡","iso":"感光度",
    "drive":"拍摄模式","aperture":"光圈","speed":"快门速度","ev":"曝光补偿","shutter":"快门类型",
    "front":"前拨轮分配","rear":"后拨轮分配","af":"对焦模式","focus_area":"对焦区域",
    "finder":"取景方式","movie_film":"视频胶片模拟","video":"摄像模式","policy":"双卡设置",
    "timer":"自拍定时器","kelvin":"色温","raw":"RAW 录制","focal":"焦距","grain":"颗粒效果",
    "shadow":"阴影色调","highlight":"高光色调","colour":"色彩","sharp":"锐度","noise":"降噪",
    "sleep":"自动关机","scene":"虚拟感光输入","filter":"创意滤镜","ev_dial":"机顶补偿拨盘",
    "front2":"前拨轮分配 2","front3":"前拨轮分配 3","fps":"视频帧率","meter":"测光",
    "distance":"对焦距离","stabilize":"防抖","burst":"连拍张数","frame":"取景辅助线",
    "review":"自动回看","tier":"档位","ratio":"画幅比例","af_size":"对焦框大小",
    "wb_r":"白平衡 R","wb_b":"白平衡 B","dynamic":"动态范围","scene_ev":"场景亮度",
    "bkt":"包围步长","lens":"镜头","look":"实验色彩","movie_look":"录像实验色彩","shading":"暗角","extra":"开发功能"
}
CATEGORIES = {
    "I.Q.": ("size","quality","raw","film","grain","dynamic","wb","kelvin","wb_r","wb_b",
             "highlight","shadow","colour","sharp","noise"),
    "AF/MF": ("af","focus_area","af_size","distance"),
    "拍摄": ("drive","shutter","iso","aperture","speed","ev","meter","timer","burst","bkt","filter"),
    "视频": ("video","fps","movie_film"),
    "设置": ("finder","front","front2","front3","rear","policy","frame","review","sleep"),
    "实验室": ("scene","scene_ev","focal","shading"),
}
Q = ("size","quality","film","wb","iso","drive","af","shutter","dynamic","grain","highlight",
     "shadow","colour","timer","policy","finder")
VALUES = {
    "tier":tuple("LMS"), "quality":QUALITY, "drive":DRIVES, "wb":WB, "iso":ISO,
    "speed":STOPS,"aperture":APERTURES, "ev":tuple(range(-15,16)), "ev_dial":DIALS,
    "af":("AF-S","AF-C","MF"),"focus_area":("single","zone","wide","face"),
    "af_size":(1,2,3,4,5,6),"distance":(0.3,0.5,1,1.5,2,3,5,10,20,1000),
    "timer":(0,2,10),"policy":("single","sequential","backup","split"),
    "shutter":("MS","ES","MS+ES"), "finder":("LCD","EVF","OVF"),"video":tuple(RESOLUTIONS),
    "fps":(24,25,30,50,60),"raw":("lossless","uncompressed"),
    "scene":("landscape","chart","gradient"),"scene_ev":tuple(range(3,18)),"focal":(18,23,27,33,35,50,56,90),
    "grain":("OFF","WEAK","STRONG"),"dynamic":("AUTO","DR100","DR200","DR400"),
    "wb_r":tuple(range(-9,10)),"wb_b":tuple(range(-9,10)),
    "filter":("toy","miniature","pop","high-key","low-key"),"kelvin":WB_K,"burst":(2,3,5,8,11,20),
    "bkt":(1,2,3,6),"meter":("multi","spot","average","center"),"sleep":(0,15,30,60,120,300),
    "frame":("off","thirds","square"),"review":(0,500,1500),"shading":(0,1,2),
    **{k:tuple(range(-4,5)) for k in ("colour","sharp","noise")},
    **{k:tuple(range(-2,5)) for k in ("highlight","shadow")}
}
ASSIGN = ("aperture","speed","ev","iso","off")


def config_options(profile, looks=()):
    native = profile=="stock"
    roles = ASSIGN if native else ASSIGN+("aspect",)
    films = tuple(f for f in FILMS if not native or f not in ("NN","RA"))
    return {**VALUES,"ratio":RATIOS[:3] if native else RATIOS,"film":films,"movie_film":films,
            **{key:roles for key in ("front","front2","front3","rear")},"look":("OFF",)+tuple(looks),
            "movie_look":("OFF",)+tuple(looks)}


def initial_values(profile, looks=()):
    result = {k:options[0] for k,options in config_options(profile,looks).items()}
    result.update(front="aperture", front2="ev",front3="iso",rear="speed",focal=23,
                  af_size=3, distance=5, ev_dial="0",ev=0, grain="OFF", scene_ev=13, fps=30,
                  colour=0,sharp=0,noise=0,highlight=0,shadow=0,wb_r=0,wb_b=0,kelvin=5500,burst=3,bkt=3)
    return result


def step(sequence, value, amount, wrap=True):
    at=sequence.index(value)+amount
    return sequence[at%len(sequence) if wrap else min(len(sequence)-1,max(0,at))]


PAIRS=(("film","look"),("movie_film","movie_look"))


def film_request(data, options, *, movie=False):
    """A named selection replaces one of the two independent colour choices.

    Keep the previous standard selection for the lab's temporary OFF button.
    A saved custom recipe can carry that selection and an explicit experiment.
    """
    if not isinstance(data,dict):
        raise ValueError("Expected settings")
    result=dict(data)
    if movie and not {"movie_film","movie_look"} & result.keys():
        for key in ("look","film"):
            if key in result:
                result["movie_"+key]=result.pop(key)
    for field,look in PAIRS:
        if field in result:
            if result[field] in options[look][1:]:
                if look in result and result[look]!=result[field]:
                    raise ValueError("Conflicting film selections")
                result[look]=result.pop(field)
            else:
                result.setdefault(look,"OFF")
    return result


def chosen(settings,field="film"):
    value=settings.get("movie_look" if field=="movie_film" else "look","OFF")
    return settings[field] if value=="OFF" else value


def effective(settings, film_mode=False):
    p=settings.copy()
    if film_mode:
        p.update(drive="still",shutter="MS",finder="OVF",front="aspect",rear="ev",
                 timer=0, review=0,ev_dial="C")
    drive=p["drive"]
    if drive in CROPPED:
        p["tier"]="M"
    if drive in ("es_burst","es_crop"):
        p["shutter"]="ES"
    if drive=="filter":
        p.update(film="PROVIA",look="OFF")
    if p["quality"]=="RAW" and drive!="movie":
        p.update(tier="M" if drive in CROPPED else "L",ratio="3:2")
    if drive=="movie":
        p.update(film=p["movie_film"],look=p.get("movie_look","OFF"))
        p["fps"]=min(p["fps"],30) if "4K" in p["video"] else p["fps"]
        p["ratio"]="17:9" if p["video"].startswith("DCI") else "16:9"
        p["finder"]="EVF" if p["finder"]=="OVF" else p["finder"]
        p["ev"]=min(6,max(-6,p["ev"]))
    if p.get("look","OFF")!="OFF":
        p["film"]=p["look"]
    return p


def geometry(p):
    if p["drive"]=="movie":
        w,h=RESOLUTIONS[p["video"]]
        return dict(width=w,height=h,tier=p["tier"],ratio=p["ratio"],source="model",
                    code=None,instructions=0,canvas=[w,round(w*2/3)])
    tier,r=p["tier"],p["ratio"]
    w,h,wide=SPORT if p["drive"] in CROPPED else FULL[tier]
    if r=="3:2":
        a,b=w,h
    elif r=="1:1":
        a,b=h,h
    elif r=="16:9":
        a,b=w,wide
    else:
        x,y=map(int,r.split(":"))
        k=min(w//x,h//y)//16*16
        a,b=x*k,y*k
    return dict(width=a,height=b,canvas=[w,h],tier=tier,ratio=r,
                code=7*"LMS".index(tier)+(RATIOS.index(r)+1)%7,source="model",instructions=0)


def exposure(p, bias=0):
    """Solve host P/A/S/M for a known scene EV at ISO 100. Time stored as 1/s."""
    auto_f,auto_t = p["aperture"]=="AUTO",p["speed"]=="AUTO"
    mode=("P" if auto_t else "S") if auto_f else ("A" if auto_t else "M")
    f=5.6 if auto_f else float(p["aperture"])
    ev = p["ev"]/3 if p["ev_dial"]=="C" else float(p["ev_dial"])
    if p["drive"]=="movie":
        ev=max(-2,min(2,ev))
    sensitivity = 160 if p["iso"]=="AUTO" else p["iso"]
    scene = p["scene_ev"]
    desired = scene+log2(sensitivity/100)-ev
    max_t = 32000 if p["shutter"]!="MS" else 8000
    if not auto_t:
        t=p["speed"]
        if auto_f:
            f=min(22,max(1.4,(2**desired/t)**0.5))
    else:
        t=2**desired/(f*f)
        slow=1/(4 if mode=="P" else 30)
        if p["iso"]=="AUTO":
            slow=max(slow,min(125,p["focal"]*1.5))
        t=min(max_t,max(slow,t))
    if p["iso"]=="AUTO":
        selected=100*f*f*t*2**(ev-scene)
        sensitivity=min(ISO[1:],key=lambda n:abs(log2(max(1,selected)/n)))
    diff=scene+log2(sensitivity/100)-log2(f*f*t)
    return dict(mode=mode,ev=round(ev,3),bias=round(diff+bias,3),iso=sensitivity,
                aperture=round(f,2),speed=round(t,5),focal=p["focal"],
                meter=p["meter"],source="host-optics")
