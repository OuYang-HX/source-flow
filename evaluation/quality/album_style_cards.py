"""Paired album captions with hand-labelled night and day readings.

Join the two fragments before replacing the tilde decoration. The first
reader sees slash divisions only. The second also sees the converted marks.
"""

MODELS = dict(backParent=28, backRoot=29, backCancel=30, backRepeat=31,
              backStart=38, volume=39, doubleRoot=40)


def _policy(anchors, limit=0):
    def side(style):
        step = dict(op="replace", old="~", new="\\", scope="all")
        test = dict(kind="hierarchy", style=style, anchors=list(anchors),
                    maxAscents=limit, form="any")
        return dict(kind="rewrite", steps=[step], test=test)

    return dict(actual=side("slash"), expected=side("portable"), relation="different")


POLICIES = {
    "backParent": _policy(["relative"]),
    "backRoot": _policy(["relative", "root"]),
    "backCancel": _policy(["root"]),
    "backRepeat": _policy(["relative"], 1),
    "backStart": _policy(["relative"]),
    "volume": _policy(["relative"]),
    "doubleRoot": _policy(["relative", "root"]),
}

TT, TF, FT, FF = (True, True), (True, False), (False, True), (False, False)

_PAIRS = {
    ("backParent", "calibration"): (
        ("..|~蓝", "青|~格", TT, FT),
        ("金|边", ".|.~紫", TT, TF),
        ("..~|点", "..~|环", TT, FF),
        ("...|~红", ".|~绿", TT, TT),
        ("../|花", "..|/纹", FF, FF),
        ("墨|色", "靛|青", None, None),
    ),
    ("backParent", "heldout"): (
        (".~.|.~灰", "白~|..~格", TT, FT),
        ("../|蓝格", "..|~~青纹", FT, FF),
        ("..~蓝|/金", "./..|~银", TT, FF),
        ("..金|~边", "蓝~.|~红", TT, TT),
        ("../|点纹", "粉|~..", FT, FT),
        ("玫|红", "群|青", None, None),
    ),
    ("backRoot", "calibration"): (
        ("~..|~红", "~|蓝", TT, FT),
        ("/|青", "~|..~紫", TT, TF),
        ("~.|.~花", "~..|/纹", TT, FF),
        ("~.|~银", "/金|边", TT, TT),
        ("/..|/蓝", "/../|灰", FF, FF),
        ("明|黄", "浅|紫", None, None),
    ),
    ("backRoot", "heldout"): (
        ("/..|~环", "~白|~..", TT, FT),
        ("~花|/纹", "~..|~~绿", TT, TF),
        ("~..~|..~墨", "~..|~条/纹", TT, FF),
        ("~...|~黄", "/红|~..", TT, TT),
        ("/../|紫环", "~蓝|~点", FT, FT),
        ("茶|色", "朱|红", None, None),
    ),
    ("backCancel", "calibration"): (
        ("~蓝|~..", "/红|/..", FT, TT),
        ("青|点", "~花~|..~白", FF, FT),
        ("~格~.|.", "~纹|~..~黄", FF, TT),
        ("/金~|..", "/边|/..", TT, TT),
        ("~..|~点", "黑|格", FF, FF),
        ("暗|红", "深|蓝", None, None),
    ),
    ("backCancel", "heldout"): (
        ("~青/|..~银", "/纹|~../..", FT, TF),
        ("~花~格|~..~..", "/条~|纹", FT, TT),
        ("/灰~..|~..", "~靛|/../点", TF, FT),
        ("/黑/白|~..", "/星|~~..", TT, TT),
        ("~蓝~..|~..", "~纹~|../..", FF, FF),
        ("冷|灰", "暖|白", None, None),
    ),
    ("backRepeat", "calibration"): (
        ("蓝~..~..|~..", "红~..|~..", TT, FT),
        ("格|~..", "花~..|~..~..~点", TT, TF),
        ("环~..~|..~..", "叶~..|~..~..", TT, FF),
        ("金~|..~..", "银/..|/..", TT, TT),
        ("点/../..|/..", "纹/..|/../..", FF, FF),
        ("天|蓝", "嫩|绿", None, None),
    ),
    ("backRepeat", "heldout"): (
        ("青/..~..|~..", "紫~..|/..", TT, FT),
        ("红~蓝|~..~..~..", "黄~~..~.|.~..", TT, TF),
        ("格~../..|~..~黑", "条~..~..|/..", TT, FF),
        ("红/蓝~..|~..~..", "环~..~.|~..", TT, TT),
        ("粉/../..|/../花", "墨|~..", FT, FT),
        ("浅|褐", "紫|罗兰", None, None),
    ),
    ("backStart", "calibration"): (
        ("~|青", "红|格", TT, FT),
        ("蓝|~纹", "~金|边", TT, TF),
        ("~|星", "~|花", TT, FF),
        ("花|~瓣", "条|纹", TT, TT),
        ("/|绿", "/|黄", FF, FF),
        ("烟|灰", "粉|红", None, None),
    ),
    ("backStart", "heldout"): (
        ("~红|/格", ".~|蓝", TT, FT),
        ("/金|色", "~.|~银点", FT, FF),
        ("~墨~|..", "~紫|~~花", TT, FF),
        ("紫~|青/纹", "格/|~星", TT, TT),
        ("/蓝|~纹", "浅|橙", FT, FT),
        ("草|绿", "靛|蓝", None, None),
    ),
    ("volume", "calibration"): (
        ("A|:红", "青|:蓝", TT, FT),
        ("花|纹", "b:|格", TT, TF),
        ("C:|紫", "d|:黄", TT, FF),
        ("AB|:银", "星|:金", TT, TT),
        ("/A:|青", "/b|:白", FF, FF),
        ("碧|蓝", "银|灰", None, None),
    ),
    ("volume", "heldout"): (
        ("Z:粉|~点", "蓝~|A:黄", TT, FT),
        ("./|b:红", "q|:叶/纹", TT, TF),
        ("M|:青~..", "v:|星~白", TT, FF),
        ("金/|Z:紫", "花蓝|:纹", TT, TT),
        ("../|F:花", "白|:银", FT, FT),
        ("杏|黄", "宝|蓝", None, None),
    ),
    ("doubleRoot", "calibration"): (
        ("~|~星", "~|格", TT, FT),
        ("/|花", "/|/青", TT, TF),
        ("~|/红", "/|~蓝", TT, FF),
        ("点|~~纹", "纹/|/格", TT, TT),
        ("../|环", "/../|花", FF, FF),
        ("金|黄", "青|绿", None, None),
    ),
    ("doubleRoot", "heldout"): (
        ("~~|~花/点", "/星|~~蓝", TT, FT),
        ("~金|/..", "//|~白", TT, TF),
        ("~/|~绿~格", "/~|/银", TT, FF),
        ("./|~纹", "~格|//白", TT, TT),
        ("/../|红边", "蓝~~|紫", FT, FT),
        ("橙|红", "淡|黄", None, None),
    ),
}


def cases() -> list[dict]:
    return [
        dict(model=model, split=split, night=night, day=day,
             actual=None if actual is None else list(actual),
             expected=None if expected is None else list(expected))
        for (model, split), pairs in _PAIRS.items()
        for night, day, actual, expected in pairs
    ]
