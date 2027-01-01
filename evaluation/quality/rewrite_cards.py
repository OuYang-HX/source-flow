"""Hand-labelled album titles. The bar joins two fragments before any rewrite.

The decisions are written in (night, day) order. A missing pair reserves an
unresolved caption. No matcher or transformation is used to derive the labels.
"""


def _replace(old, new="", scope="all"):
    return dict(op="replace", old=old, new=new, scope=scope)


def _policy(pattern, actual, expected):
    def side(steps):
        return dict(kind="rewrite", steps=steps, test=dict(kind="pattern", pattern=pattern))

    return dict(actual=side(actual), expected=side(expected), relation="different")


POLICIES = {
    # Outline and filled stars are interchangeable decorations.
    "equivalent": _policy("[^☆★◇]+", [_replace("☆")], [_replace("☆"), _replace("★")]),
    # A matched diamond pair is the separator. A lone solid diamond is artwork.
    "delimiter": _policy("[^◆◇]+", [_replace("◆")], [_replace("◆◇")]),
    # A circle is printed as a two-character token and should recover its own outline.
    "roundtrip": _policy("[^◎]+", [_replace("○", "圈记"), _replace("圈记", "◎")],
                          [_replace("○", "圈记"), _replace("圈记", "○")]),
    # Both spellings denote the single central dot of a caption.
    "alternate": _policy("[^青●]*●[^青●]*", [_replace("青点", "●")],
                          [_replace("青点", "●"), _replace("青斑", "●")]),
    # Each caption can carry both the circle and diamond notations.
    "mixed": _policy("[^记]+", [_replace("圆记", "●")],
                      [_replace("圆记", "●"), _replace("菱记", "◆")]),
    "unicode": _policy("[A-C][红蓝绿紫金银白黑]+", [dict(op="normalize", form="NFC")],
                       [dict(op="normalize", form="NFKC")]),
    "incomplete": _policy("[^×△□※]+", [_replace("×"), _replace("△")],
                           [_replace("×"), _replace("△"), _replace("□")]),
    "repeated": _policy("[^·※]+", [_replace("·", scope="first")], [_replace("·")]),
    "position": _policy("[^※◇]+", [_replace("※", scope="prefix")], [_replace("※")]),
}


_TT = (True, True)
_TF = (True, False)
_FT = (False, True)
_FF = (False, False)


_PAIRS = {
    ("equivalent", "calibration"): (
        ("夜★|荷", "晨☆|荷", _FT, _TT),
        ("◇|水草", "浅|★湖", _FF, _FT),
        ("★|芦花", "芦|苇★", _FF, _TT),
        ("☆|白鹭", "碧|波", _TT, _TT),
        ("◇|小舟", "月☆|◇影", _FF, _FF),
        ("湖|畔", "轻|帆", None, None),
    ),
    ("equivalent", "heldout"): (
        ("☆山|★谷", "石|◇墙", _FF, _TF),
        ("长|松☆", "崖★|壁☆", _TF, _TT),
        ("林★|间★", "★远|山☆", _FF, _TT),
        ("☆|野径☆", "峡|◇口", _TF, _TF),
        ("◇|岭★", "松|涛", _FT, _FT),
        ("峰|顶", "云|层", None, None),
    ),
    ("delimiter", "calibration"): (
        ("荷◆|◇塘", "池|边", _FT, _TT),
        ("水|◇鸟", "◆|绿洲", _FT, _FF),
        ("清|◆泉", "雨◆|◇滴", _TF, _FT),
        ("池|鱼", "莲|叶", _TT, _TT),
        ("红|◇鲤", "白◇|鹅", _FF, _FF),
        ("小|蛙", "金|鱼", None, None),
    ),
    ("delimiter", "heldout"): (
        ("◆◇|雪松", "山|◇雀", _FF, _TF),
        ("冬|青", "白◆|桦◆", _TT, _TF),
        ("雾◆◇林◆|◇谷", "寒◆|枝", _FT, _TF),
        ("雾|凇", "霜◇|花", _TF, _TF),
        ("◆◇|◇杉", "风|铃", _FT, _FT),
        ("冰|晶", "松|果", None, None),
    ),
    ("roundtrip", "calibration"): (
        ("○|茶碗", "蓝|茶壶", _FT, _TT),
        ("◎|花瓶", "瓷|○杯", _FF, _FT),
        ("圆○|盘", "白釉|○", _FF, _TT),
        ("青|瓷", "玻|璃", _TT, _TT),
        ("◎|陶罐", "碟|◎子", _FF, _FF),
        ("彩|陶", "瓷|枕", None, None),
    ),
    ("roundtrip", "heldout"): (
        ("○金|轮○", "光|◎环", _FF, _TF),
        ("轮|廓", "星○|轨", _TF, _TT),
        ("○|晕彩", "日|○影○", _FF, _TT),
        ("◎|镜面○", "微|光", _FT, _FT),
        ("余|晖", "反◎|光", _TF, _TF),
        ("星|辰", "弧|光", None, None),
    ),
    ("alternate", "calibration"): (
        ("青|斑鱼", "青|点鱼", _FT, _TT),
        ("素|贝", "贝|青斑", _FF, _FT),
        ("浅青|斑", "深|青斑", _FF, _TT),
        ("●|珊瑚", "波青|点", _TT, _TT),
        ("海|藻", "●沙|●滩", _FF, _FF),
        ("浪|花", "潮|汐", None, None),
    ),
    ("alternate", "heldout"): (
        ("蝶青|斑纹", "青点|●蝶", _FF, _TF),
        ("叶●|纹", "青斑|甲虫", _TF, _TT),
        ("青|斑羽", "尾|青斑羽", _FF, _TT),
        ("青点|蛾", "凤|蝶", _TF, _TF),
        ("青斑|青点", "●|蜻蜓", _FT, _FT),
        ("蝶|翼", "斑|纹", None, None),
    ),
    ("mixed", "calibration"): (
        ("圆记|菱记红", "银|圆记", _FT, _TT),
        ("墨|记", "菱记蓝圆|记", _FF, _FT),
        ("黄圆|记菱记", "菱|记圆记绿", _FF, _TT),
        ("白圆|记", "金|◆●", _TT, _TT),
        ("笔|记", "印|记", _FF, _FF),
        ("浅|紫", "亮|橙", None, None),
    ),
    ("mixed", "heldout"): (
        ("圆记菱|记花", "花|记号", _FF, _TF),
        ("叶|圆记◆", "柳菱记|圆记", _TF, _TT),
        ("菱记圆记|竹菱记", "圆记梅|菱记圆记", _FF, _TT),
        ("墨记|圆记菱记", "竹|●◆", _FT, _FT),
        ("◆|圆记兰", "菱记|标记", _TF, _TF),
        ("双|叶", "枝|条", None, None),
    ),
    ("unicode", "calibration"): (
        ("Ａ|红", "A|蓝", _FT, _TT),
        ("D|紫", "Ｂ|金", _FF, _FT),
        ("Ｃ|银", "Ａ|白", _FF, _TT),
        ("B|黑", "C|绿", _TT, _TT),
        ("Ｄ|蓝", "a|红", _FF, _FF),
        ("A|橙", "B|黄", None, None),
    ),
    ("unicode", "heldout"): (
        ("Ｃ蓝|白", "Ｃ|蓝灰", _FF, _TF),
        ("A红|金", "Ｂ黑|银", _TF, _TT),
        ("Ａ|紫金", "Ｃ白|绿", _FF, _TT),
        ("B蓝|银", "ｂ|白", _TF, _TF),
        ("Ｅ红|金", "C|黑金", _FT, _FT),
        ("Ａ绿|蓝", "Ｂ白|紫", None, None),
    ),
    ("incomplete", "calibration"): (
        ("风□|车", "纸×|鸢", _FT, _TT),
        ("云|※朵", "□|风筝", _FF, _FT),
        ("长|□线", "细□|丝", _FF, _TT),
        ("△|绸带", "棉|线×", _TT, _TT),
        ("叶|※片", "竹※|架", _FF, _FF),
        ("纸|伞", "飞|鸟", None, None),
    ),
    ("incomplete", "heldout"): (
        ("×木|□马△", "木|※偶", _FF, _TF),
        ("滚×|轮△", "积△|木□", _TF, _TT),
        ("□|拼图□", "×□|玩偶", _FF, _TT),
        ("□陀|螺※", "灯|笼△", _FT, _FT),
        ("彩|球", "※|纸船×", _TF, _TF),
        ("布|熊", "竹|蜻蜓", None, None),
    ),
    ("repeated", "calibration"): (
        ("烟·|·花", "星|·光", _FT, _TT),
        ("夜|※空", "·月|光·", _FF, _FT),
        ("·焰·|火", "晨·|星·", _FF, _TT),
        ("天|河", "星·|云", _TT, _TT),
        ("※|彗星", "流|星※", _FF, _FF),
        ("天|幕", "云|海", None, None),
    ),
    ("repeated", "heldout"): (
        ("·风·|雨·", "·细|雨※", _FF, _TF),
        ("雪|花·", "··|虹彩", _TF, _TT),
        ("雾··|气·", "·露|·珠·", _FF, _TT),
        ("·云|·霞※", "霞|光·", _FT, _FT),
        ("薄|雾", "雨|※幕", _TF, _TF),
        ("春|雨", "朝|霞", None, None),
    ),
    ("position", "calibration"): (
        ("海※|浪", "※|沙丘", _FT, _TT),
        ("海|◇岸", "潮|声※", _FF, _FT),
        ("帆|※船", "灯塔|※", _FF, _TT),
        ("※|海鸥", "礁|石", _TT, _TT),
        ("◇|港湾", "码|头◇", _FF, _FF),
        ("珊|瑚礁", "贝|壳", None, None),
    ),
    ("position", "heldout"): (
        ("※|渔舟※", "◇|浮标", _FF, _TF),
        ("※远|帆", "桅※|杆", _TF, _TT),
        ("※※|船桨", "舟|※影※", _FF, _TT),
        ("※湾|◇口", "海|风", _FT, _FT),
        ("※|夕照", "浪|尖◇", _TF, _TF),
        ("礁|岸", "海|湾", None, None),
    ),
}


def cards() -> list[dict]:
    return [
        dict(model=model, split=split, night=night, day=day,
             actual=None if actual is None else list(actual),
             expected=None if expected is None else list(expected))
        for (model, split), pairs in _PAIRS.items()
        for night, day, actual, expected in pairs
    ]
