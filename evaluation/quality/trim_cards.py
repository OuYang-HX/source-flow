"""Hand-labelled two-strip ornaments. The vertical bar marks a paper seam."""


_CALIBRATION = {
    "space": (
        (" 月|牙 ", "日 |光", False, True),
        ("松|  枝", "荷|叶  ", True, False),
        ("蓝 | 边", " 金 条|纹 ", True, True),
        ("  |  ", "竹|影", False, False),
        ("雪 |花", " 云|朵", None, None),
        ("柳|梢 ", "桃  花|瓣", None, None),
    ),
    "missing": (
        ("月:|:牙", "日:|光", False, True),
        ("松:|枝:", "::荷|叶", True, False),
        ("蓝|边", "金: |:纹", True, True),
        ("::|竹", "柳|::", False, False),
        ("雨:|:滴", "晨|露:", None, None),
        ("青|莲", "白::|云", None, None),
    ),
    "extra": (
        ("月::|:牙", "日::|::光", False, True),
        ("松::枝:|:", "荷:|:叶", True, False),
        ("::|蓝::", "金:|:::纹", True, True),
        ("竹:|影:", "柳|梢", False, False),
        ("雪:::|花", "星::|星::", None, None),
        ("风:|:车::", "雨|::点", None, None),
    ),
    "pair": (
        ("▲月|▲", "▲日|●", False, True),
        ("●|松▲", "●|荷叶", True, False),
        ("▲|●", "●蓝|边▲", True, True),
        ("金|条●", "●竹|●", False, False),
        ("▲|柳●", "云|●", None, None),
        ("●雪|▲", "▲桃|▲", None, None),
    ),
    "swap": (
        ("月%|%1", "日%|1", False, True),
        ("松|%2", "荷%|叶", True, False),
        ("蓝%%|%1", "金%|%%2", True, True),
        ("竹%%|2", "柳1|%", False, False),
        ("雪%|2花", "云|%%1", None, None),
        ("风%|%2", "雨|%1点", None, None),
    ),
}

_HELDOUT = {
    "space": (
        ("▲|●   ", "▲| ●", False, True),
        (" 海  |浪 ", " |贝壳", True, False),
        ("星 光| 点", "沙|丘   ●", True, True),
        ("  山|峰  ", "  |水纹 ", False, False),
        ("  鹿|角", "鱼 鳞|纹", None, None),
        ("石|  桥", "  云|海 ", None, None),
    ),
    "missing": (
        ("▲::|:●", "▲:|●:", False, True),
        ("海: |浪:", "贝壳|::纹", True, False),
        (":星|光:", "沙:| :丘", True, True),
        ("山:|::峰", "水::|纹::", False, False),
        ("鹿|角::", "鱼:|鳞", None, None),
        ("石:|桥", "云|:::海", None, None),
    ),
    "extra": (
        ("▲:|::●:", "▲:::|:●", False, True),
        ("海::|浪::", ":贝:|:壳:", True, False),
        ("星:::|::光", "沙:|:丘: :纹::", True, True),
        ("山: |::峰", "水::|纹:", False, False),
        ("鹿:|角::", "鱼::|::鳞", None, None),
        ("::石|桥::", "云:|:海", None, None),
    ),
    "pair": (
        (" ▲|●", "●▲|●▲", False, True),
        ("▲海|浪●", "●贝|▲ ", True, False),
        ("●| 星 ▲", "▲●|▲●", True, True),
        ("山▲|●峰", "▲|", False, False),
        ("●鹿|角", "▲鱼|●", None, None),
        ("●|桥▲", "云▲|海", None, None),
    ),
    "swap": (
        ("▲%%|%%1", "●%%%|%%2", False, True),
        ("海%%1|浪%2", "贝%| 1壳", True, False),
        ("%1星|%%2", "沙%%%|1丘", True, True),
        ("山%|%2峰%%1", "水%:|2纹", False, False),
        ("鹿%|1角", "鱼%%|%%2", None, None),
        ("石%%|1桥", "云%|%%2海", None, None),
    ),
}


def cards():
    for split, groups in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, drawings in groups.items():
            for night, day, left, right in drawings:
                yield dict(model=model, split=split, night=night, day=day, left=left, right=right)
