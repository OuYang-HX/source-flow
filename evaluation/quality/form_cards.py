"""Hand-counted palette captions. Join at the bar before reading field names."""

MODELS = {"duplicate": 235, "unknownName": 236}


def _form(maximum, extra):
    return dict(kind="form", mode="fields",
                fields=[dict(name="hue", minimum=1, maximum=maximum)], extra=extra)


POLICIES = {
    "duplicate": dict(actual=_form(3, "reject"), expected=_form(1, "reject"),
                      relation="different"),
    "unknownName": dict(actual=_form(1, "allow"), expected=_form(1, "reject"),
                        relation="different"),
}


TT, TF, FT, FF = (True, True), (True, False), (False, True), (False, False)

_PAIRS = {
    ("duplicate", "calibration"): (
        ("hue=red|&hue=tan", "hue=|blue", TT, FT),
        ("hu|e=lime", "hue=sky&|hue=sea", TT, TF),
        ("hue=a&h|ue=b&hue=c", "hue|&hue=", TT, FF),
        ("hue=ink|=dark", "&|hue=gold&&", TT, TT),
        ("hue=a&hue=b|&hue=c&hue=d", "tone|=rose", FF, FF),
        ("hue=|pearl", "hue=ash|&hue=mint", None, None),
    ),
    ("duplicate", "heldout"): (
        # A split percent triplet in the second key still spells hue.
        ("hue=iris&h%7|5e=rust", "%68|ue=sand", TT, FT),
        ("hue=plum&|rim=tan", "&&hue=|&&hue&&", FT, FF),
        ("%68ue&hu|%65&hue", "hue=a=b&|hue=c=d", TT, FF),
        ("hue=red%26|hue=blue", "hu%6|5=warm+grey", TT, TT),
        ("hue=a&h|+ue=b", "hue=ink|%3Dlight", FT, FT),
        ("hue=|silver", "%68ue=jade|&hue=olive", None, None),
    ),
    ("unknownName", "calibration"): (
        ("hue=rose|&rim=gold", "hue|=navy", TT, FT),
        ("hue=|amber", "tip=thin&|hue=ash", TT, TF),
        ("hue=grey&|dot", "hue=ink|&Hue=moss", TT, FF),
        ("hue|=blue=sky", "&&hue=|peach&", TT, TT),
        ("rim=|green", "hue=teal&|hue=clay", FF, FF),
        ("hue=|plum", "hue=linen|&tip=red", None, None),
    ),
    ("unknownName", "heldout"): (
        # Plus gives a space in the extra name, not a second hue.
        ("hu%65=silk&hu|+e=tan", "hue=sun|%26rim=red", TT, FT),
        ("hue=a&%68|ue=b", "%72im=fern&h|ue=mint", FT, FF),
        ("hue=sky&&|=dot", "hue=bay|&%E8%89%B2=sea", TT, FF),
        ("%68%75|%65=rust", "&&hue=|rose+gold&&", TT, TT),
        ("hue%3D|jade", "hue=|sand%26dot", FT, FT),
        ("hue=mist|&edge", "hu|e=paper", None, None),
    ),
}


def cases():
    for (model, split), pairs in _PAIRS.items():
        for night, day, actual, expected in pairs:
            yield dict(model=model, split=split, night=night, day=day,
                       actual=actual, expected=expected)
