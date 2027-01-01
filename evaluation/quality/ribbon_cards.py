"""Hand-labelled pairs of fictional night and day ribbons.

The bar is a join mark, never part of the painting. The final two pairs of
each group reserve unknown answers for protection exercises in the caller.
"""


_CALIBRATION = {
    "stop": (
        ("月|光!", "晨!|光", False, True),
        ("星|!蓝", "金|云", True, False),
        ("!|紫", "白|!花", True, True),
        ("青|山", "晴|!", False, False),
        ("湖!|影", "风|铃!", None, None),
        ("松|叶", "橙!|点", None, None),
    ),
    "note": (
        ("月~|蓝:", "日~|:黄", False, True),
        ("星|~:紫", "虹:|~", True, False),
        ("~:|夜", "云~|:", True, True),
        ("~|青", "淡|:白", False, False),
        ("灯~|:红", "芽|~绿", None, None),
        ("蓝:|水", "花|~:粉", None, None),
    ),
    "stamp": (
        ("月:R|蓝", "晨:|R:金", False, True),
        ("紫:R|:", "彩|R:白", True, False),
        (":R:|星", "日|:R:", True, True),
        ("深:|:蓝", "云R|R", False, False),
        ("松:|R:青", "柳:R|绿", None, None),
        ("雨|:紫:", "晴:R|:黄", None, None),
    ),
    "slot": (
        ("月@|@", "日@|a@", False, True),
        ("星@b|@", "花@a|红", True, False),
        ("@a|b@蓝", "金|@ba@", True, True),
        ("紫@aa|a@", "云|b@", False, False),
        ("灯@|bb@", "草@|绿@", None, None),
        ("露@a|青", "晴@ab|@", None, None),
    ),
    "wild": (
        ("月*|*蓝", "日*|金", False, True),
        ("星|***", "花|瓣", True, False),
        ("*|紫", "晨**|*红", True, True),
        ("**|青", "云|****", False, False),
        ("灯*|黄", "芽**|绿", None, None),
        ("雪*|*白", "风|*橙", None, None),
    ),
}


_HELDOUT = {
    "stop": (
        ("◆ |!", "◇!|!", False, True),
        ("!!|青", "阳|光!", True, False),
        ("墨!| ", "白 !|△", True, True),
        ("弯 |月!", "△| ○", False, False),
        ("夜!|!紫", "昼 |云", None, None),
        ("银 |!", "花!|◇", None, None),
    ),
    "note": (
        ("◇~| :", "△~~|:金", False, True),
        ("~|::蓝", "白:|:~", True, False),
        ("青~:|~:", "~~|~:橙", True, True),
        ("~ |~", "◆:~|◇:", False, False),
        ("夜~~|:", "昼~|△:", None, None),
        ("墨:|~白", "霞~:|:", None, None),
    ),
    "stamp": (
        ("紫:R|R:", "橙::|R:", False, True),
        (":R|:R:", "青:| R:", True, False),
        ("◇:R:|R:蓝", "R:|R:◆", True, True),
        ("墨:R| :", "白:|:R", False, False),
        ("星::R|:", "云:R|△:", None, None),
        ("夜:R|R", "朝:|R::", None, None),
    ),
    "slot": (
        ("蓝@ab|b@", "黄@@|b@", False, True),
        ("@aba@|a@", "白@ |b@", True, False),
        ("◇@aa|@b@", "@b@|ab@红", True, True),
        ("@b| a@", "△@a|aba@", False, False),
        ("月@@a|@", "日@ba|b@", None, None),
        ("青@b|◇@", "金@b|b@白", None, None),
    ),
    "wild": (
        ("**|**◇**", "△***|**", False, True),
        ("**墨*|**", "白***|***", True, False),
        ("* |*青", "金**|**◇*", True, True),
        ("蓝**| **", "****|****", False, False),
        ("夜****|*", "昼**|◇**", None, None),
        ("银***|*白", "彩*|* △*", None, None),
    ),
}


def cards():
    for split, groups in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
        for model, pairs in groups.items():
            for night, day, left, right in pairs:
                yield dict(model=model, split=split, night=night, day=day, left=left, right=right)
