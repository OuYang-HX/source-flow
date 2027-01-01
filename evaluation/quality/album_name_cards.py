"""Hand-labelled virtual album captions. No filesystem interpretation.

Join the fragments at the bar. Each decision pair is ordered night, day.
The last row in each set reserves two unknown captions.
"""


MODELS = dict(boundary=22, relative=23, parent=24, rootedParent=25,
              cancellation=26, repeated=27, absolute=36, slash=37)


def _rule(anchors, limit, form="any"):
    return dict(kind="hierarchy", style="slash", anchors=anchors.split(),
                maxAscents=limit, form=form)


def _excess(actual, expected):
    return dict(actual=actual, expected=expected, relation="excess")


POLICIES = {
    "boundary": _excess(_rule("relative root", 1), _rule("relative root", 0)),
    "relative": _excess(_rule("relative", 2), _rule("relative", 0)),
    "parent": _excess(_rule("relative", 2, "clean"), _rule("relative", 0, "clean")),
    "rootedParent": _excess(_rule("root", 1), _rule("root", 0)),
    "cancellation": _excess(_rule("root", 0), _rule("root", 0, "clean")),
    "repeated": _excess(_rule("relative root", 3), _rule("relative root", 1)),
    "absolute": _excess(_rule("relative root", 0), _rule("relative", 0)),
    "slash": _excess(_rule("relative root", 0, "clean"), _rule("relative", 0, "clean")),
}


_TT = (True, True)
_TF = (True, False)
_FT = (False, True)
_FF = (False, False)


_PAIRS = {
    ("boundary", "calibration"): (
        ("蓝/../.|./圆", "红/|../圆", _TT, _FT),
        ("青/|方", "/紫/..|/../方", _TT, _TF),
        ("绿/|../../线", "/金/../|../线", _TT, _FF),
        ("墨/../|花", "/白/|../花", _TT, _TT),
        ("银/../../|../点", "粉/|星", _FT, _FT),
        ("纹|样", "色|块", None, None),
    ),
    ("boundary", "heldout"): (
        ("蓝/点/../..|/../环", "/红//点/|../../环", _TT, _FT),
        ("青/./../|../..", "/紫/./../.|./纹", _FT, _FF),
        ("/绿/..//|../方/..", "金/../星/|../../线", _TT, _FF),
        ("墨/花/|../..", "/白/花/../|..", _TT, _TT),
        ("银/./|../../../圆", "/粉//../|../../点", _FF, _FF),
        ("渐变/|双色", "花边/|单色", None, None),
    ),
    ("relative", "calibration"): (
        ("../|粉红", "明黄/|圆", _TT, _FT),
        ("/蓝|边", "../..|/绿边", _FT, _FF),
        ("紫边/../|../红", "../|金边", _TT, _FF),
        ("白边/|../黑", "青边/|银", _TT, _TT),
        ("/../|橙边", "../../../|灰边", _FF, _FF),
        ("星|纹", "月|纹", None, None),
    ),
    ("relative", "heldout"): (
        ("./蓝//../|../圈", "青/./|圈", _TT, _FT),
        ("//紫/|../圈", "白/..//../|../环", _FT, _FF),
        ("../橙/|.././方", "金//../.|./纹/..", _TT, _FF),
        ("红/星/|../..", "./银//|点", _TT, _TT),
        ("./../../|../蓝纹", "/粉/|花纹", _FF, _FF),
        ("方格/|金边", "涟漪/|蓝边", None, None),
    ),
    ("parent", "calibration"): (
        (".|./红星", "蓝|星", _TT, _FT),
        ("绿|叶", "..|/青叶", _TT, _TF),
        ("../|金花", "../白|花", _TT, _FF),
        ("银/|半圆", "灰/|满圆", _TT, _TT),
        ("./|墨点", "/../|粉点", _FF, _FF),
        ("蓝|条", "紫|条", None, None),
    ),
    ("parent", "heldout"): (
        ("../../|双线/红", "../双线/|../蓝", _TF, _FF),
        (".././|斑纹", "../.|./斑纹/橙", _FT, _FF),
        ("../绿/|三角", "..|/../金/三角", _TT, _FF),
        ("..//|圆环", "../白/|圆环/", _FF, _FF),
        ("../../../|方框", "浅蓝/|方框", _FT, _FT),
        ("褐/|菱形", "桃红/|菱形", None, None),
    ),
    ("rootedParent", "calibration"): (
        ("/.|./紫点", "/青|点", _TT, _FT),
        ("../|粉花", "/..|/橙花", _FT, _FF),
        ("/../|黑线", "/|../红线", _TT, _FF),
        ("/金|星", "/银/|../星", _TT, _TT),
        ("/../../|蓝格", "红|格", _FF, _FF),
        ("黑|条", "金|条", None, None),
    ),
    ("rootedParent", "heldout"): (
        ("//../|水纹/紫", "/./|水纹/蓝", _TT, _FT),
        ("/../../|黄环", "/../粉/|../环", _FT, _FF),
        ("/..//|花纹/绿", "/../|./花纹/青", _TT, _FF),
        ("/../金/../|../纹", "../银/|纹", _FF, _FF),
        ("//蓝/|./点", "/红/./|../点", _TT, _TT),
        ("细纹/|橙", "粗纹/|白", None, None),
    ),
    ("cancellation", "calibration"): (
        ("/蓝/..|/斑", "/红|斑", _TT, _FT),
        ("紫/|../点", "/青/|../点", _FT, _FF),
        ("/白/|..", "/黑/.|.", _TT, _FF),
        ("/墨/|线", "/银/|线", _TT, _TT),
        ("/蓝/../|../花", "绿/|花", _FF, _FF),
        ("深|紫", "浅|绿", None, None),
    ),
    ("cancellation", "heldout"): (
        ("/星/蓝/|../../月", "/星/|蓝/月", _TT, _FT),
        ("/星/红/../|../../月", "/月/绿/../|金/..", _FT, _FF),
        ("/圆/../|方/../环", "/方//圆/|../三角", _TT, _FF),
        ("/色块/|灰/白", "/色块/|青/黑", _TT, _TT),
        ("/./../|条纹", "蓝/点/|../纹", _FF, _FF),
        ("色板/|蓝紫", "色板/|青绿", None, None),
    ),
    ("repeated", "calibration"): (
        ("红点/../|../../圆", "黄点/|../../圆", _TT, _FT),
        ("蓝点/|../花", "青点/../../|../花", _TT, _TF),
        ("黑纹/|../../../格", "白纹/../../../|../格", _TT, _FF),
        ("银星/|../../点", "紫星/../|点", _TT, _TT),
        ("金线/../../../|../../环", "墨线/|环", _FT, _FT),
        ("点|阵", "网|格", None, None),
    ),
    ("repeated", "heldout"): (
        ("/蓝/线/../../|../../圆", "/金/线/../|../../圆", _TT, _FT),
        ("青/星/../../../|../../../叶", "红/星/|../../../../../叶", _FT, _FF),
        ("/绿/../..//|../花", "橙/圈/.././|../../../花", _TT, _FF),
        ("紫/框/|../../../色", "/白/框/|../../色", _TT, _TT),
        ("/银//../../../|../../条", "黄/./|../../../../../条", _FF, _FF),
        ("色带/|红黄", "色带/|蓝白", None, None),
    ),
    ("absolute", "calibration"): (
        ("/蓝|册", "蓝|册", _TT, _FT),
        ("红/|插画", "/红/|插画", _TT, _TF),
        ("/绿/|封面", "/紫/|封面", _TT, _FF),
        ("金/|画页", "银/|画页", _TT, _TT),
        ("/../|图案", "../|图案", _FF, _FF),
        ("深|蓝", "浅|红", None, None),
    ),
    ("absolute", "heldout"): (
        ("//黄/|方纹", "./黄/|方纹", _TT, _FT),
        ("../粉/|圆纹", "/./粉/|圆纹", _FT, _FF),
        ("/青/../|卷首", "//橙//|卷尾", _TT, _FF),
        ("蓝/../|图册", "画册//|白", _TT, _TT),
        ("/黑/../../|色页", "墨/..//|../色页", _FF, _FF),
        ("封底/|渐变", "封面/|条纹", None, None),
    ),
    ("slash", "calibration"): (
        ("/|红花", "红|花", _TT, _FT),
        ("//|青鸟", "/|青鸟", _FT, _FF),
        ("/绿|环", "/金|环", _TT, _FF),
        ("紫|框", "银|框", _TT, _TT),
        ("//墨|画", "/白画|/", _FF, _FF),
        ("花|格", "线|格", None, None),
    ),
    ("slash", "heldout"): (
        ("/画册/|星/金", "/画册//|星/金", _TF, _FF),
        ("/./|花/紫", "/花/|紫", _FT, _FF),
        ("/画页/蓝/|方形", "/画页/绿/|圆形", _TT, _FF),
        ("/图/|../粉", "图/|粉", _FT, _FT),
        ("///色板/|白", "/色板/|白/", _FF, _FF),
        ("彩页/|蓝线", "彩页/|红线", None, None),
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
