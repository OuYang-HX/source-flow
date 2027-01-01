"""Hand-traced classroom stamp exercises, before the common final retire(x).

The four booleans describe that observation for flag and side in the order
00, 01, 10, 11. No language rendering or model evaluation happens here.
"""

from .split_handle_cases import _Drawing, _If


_CLEAR = (False, False, False, False)


def cards() -> dict[tuple[str, str], tuple[_Drawing, ...]]:
    return {
        ("double-release", "calibration"): (
            _Drawing("s-star", "present", (True, True, False, False), (
                "x = issue(120)",
                _If("flag == 0", ("retire(x)",)),
            )),
            _Drawing("s-sun", "present", (False, False, False, True), (
                "x = issue(121)", "y = issue(122)",
                _If("flag != 0", ("y = x",)),
                _If("side != 0", ("retire(y)",)),
            )),
            _Drawing("s-moon", "absent", _CLEAR, (
                "x = issue(123)", "y = issue(124)",
                _If("side == 0", ("retire(y)",), ("color(x)",)),
            )),
            _Drawing("s-comet", "absent", _CLEAR, (
                "x = issue(125)", "y = issue(126)",
                _If("flag != 0", ("retire(x)",)),
                _If("flag != 0", ("x = y",)),
            )),
            _Drawing("s-halo", "unknown", (), (
                "x = issue(127)", _If("flag == 0", ("traceHalo(x)",)),
            )),
            _Drawing("s-cloud", "unknown", (), (
                "x = issue(128)", _If("side != 0", ("retire(x + 1)",)),
            )),
        ),
        ("double-release", "heldout"): (
            _Drawing("s-petal", "present", (False, True, False, False), (
                "x = issue(130)", "y = x",
                _If("side != 0", (_If("flag == 0", ("closeStamp(y)",)),)),
            ), ("closeStamp", "petal", ("retire(petal)",))),
            _Drawing("s-bud", "present", (True, False, False, True), (
                "x = issue(131)", "y = issue(132)", "z = x",
                _If("flag != 0", ("x = y",)),
                _If("side == 0", ("retire(z)",), ("retire(y)",)),
            )),
            _Drawing("s-leaf", "absent", _CLEAR, (
                "x = issue(133)", "y = issue(134)", "z = x",
                _If("flag == 0", ("x = y",)),
                _If("flag == 0", ("fileStamp(z)",), ("fileStamp(y)",)),
            ), ("fileStamp", "leaf", ("retire(leaf)",))),
            _Drawing("s-stem", "absent", _CLEAR, (
                "x = issue(135)", "y = x",
                _If("side != 0", ("x = issue(136)",)),
                _If("side != 0", ("retire(y)",)),
            )),
            _Drawing("s-vine", "unknown", (), (
                "x = issue(137)", _If("side == 0", ("liftLeaf(x)",)),
            ), ("liftLeaf", "leaf", ("glazeLeaf(leaf)",))),
            _Drawing("s-bloom", "unknown", (), (
                "x = issue(138)", "y = x", _If("flag != 0", ("retire(y + 2)",)),
            )),
        ),
        ("uncleared-release", "calibration"): (
            _Drawing("s-red", "present", (False, True, False, True), (
                "x = issue(140)", "color(x)",
                _If("side == 0", ("wipe(x)",)),
            )),
            _Drawing("s-blue", "present", (False, False, True, False), (
                "x = issue(141)", "y = x",
                _If("flag != 0", ("color(y)",)),
                _If("side != 0", ("wipe(x)",)),
            )),
            _Drawing("s-gold", "absent", _CLEAR, (
                "x = issue(142)", "y = issue(143)",
                _If("flag == 0", ("color(y)",), ("color(x)", "wipe(x)")),
            )),
            _Drawing("s-silver", "absent", _CLEAR, (
                "x = issue(144)", "y = x",
                _If("side == 0", ("color(x)",)),
                _If("side == 0", ("wipe(y)",)),
            )),
            _Drawing("s-rose", "unknown", (), (
                "x = issue(145)", _If("flag != 0", ("tintRose(x)",)),
            )),
            _Drawing("s-mint", "unknown", (), (
                "x = issue(146)", "color(x)", _If("side == 0", ("wipe(x + 1)",)),
            )),
        ),
        ("uncleared-release", "heldout"): (
            _Drawing("s-stripe", "present", (True, False, True, True), (
                "x = issue(150)", "y = issue(151)", "color(x)",
                _If("side != 0", ("y = x",)),
                _If("flag == 0", ("clearBand(y)",)),
            ), ("clearBand", "band", ("wipe(band)",))),
            _Drawing("s-grid", "present", (False, True, True, False), (
                "x = issue(152)", "y = issue(153)", "z = x",
                _If("side == 0", ("color(y)",), ("color(z)",)),
                _If("flag != 0", ("x = y",)),
            )),
            _Drawing("s-wave", "absent", _CLEAR, (
                "x = issue(154)", "y = x",
                _If("flag == 0", (
                    _If("side == 0", ("printBand(y)",), ("color(x)",)),
                    "wipe(y)",
                )),
            ), ("printBand", "band", ("color(band)",))),
            _Drawing("s-ring", "absent", _CLEAR, (
                "x = issue(155)", "y = issue(156)", "color(x)",
                _If("side != 0", ("x = y",)),
                _If("side == 0", ("wipe(x)",)),
            )),
            _Drawing("s-oval", "unknown", (), (
                "x = issue(157)", _If("flag == 0", ("washOval(x)",)),
            ), ("washOval", "oval", ("fadeOval(oval)",))),
            _Drawing("s-diamond", "unknown", (), (
                "x = issue(158)", "y = x", _If("side != 0", ("color(y + 3)",)),
            )),
        ),
        ("wrong-family", "calibration"): (
            _Drawing("s-block", "present", (True, True, False, False), (
                "x = issue(160)",
                _If("flag == 0", ("x = mix(161)",)),
            )),
            _Drawing("s-tile", "present", (False, True, False, True), (
                "x = mix(162)", "y = issue(163)",
                _If("side == 0", ("x = y",)),
            )),
            _Drawing("s-dots", "absent", _CLEAR, (
                "x = issue(164)", "y = mix(165)",
                _If("flag != 0", ("drain(y)",), ("color(x)",)),
            )),
            _Drawing("s-speck", "absent", _CLEAR, (
                "x = issue(166)", "y = x",
                _If("side == 0", ("x = mix(167)",)),
                _If("side == 0", ("x = y",)),
            )),
            _Drawing("s-check", "unknown", (), (
                "x = issue(168)", _If("side != 0", ("shadeTile(x)",)),
            )),
            _Drawing("s-square", "unknown", (), (
                "x = issue(169)", _If("flag == 0", ("color(x + 1)",)),
            )),
        ),
        ("wrong-family", "heldout"): (
            _Drawing("s-mural", "present", (False, False, True, False), (
                "x = issue(170)", "y = mix(171)",
                _If("flag != 0", (
                    "printTile(y)", _If("side == 0", ("x = y",)),
                )),
            ), ("printTile", "tile", ("color(tile)",))),
            _Drawing("s-canvas", "present", (False, True, True, False), (
                "x = issue(172)", "y = mix(173)", "z = x",
                _If("flag == 0", ("x = y",), ("z = y",)),
                _If("side == 0", ("x = z",)),
            )),
            _Drawing("s-banner", "absent", _CLEAR, (
                "x = issue(174)", "y = mix(175)", "z = x",
                _If("flag == 0", ("x = y",)),
                _If("flag == 0", ("emptyTray(y)", "x = z"), ("color(z)",)),
            ), ("emptyTray", "tray", ("drain(tray)",))),
            _Drawing("s-frieze", "absent", _CLEAR, (
                "x = mix(176)", "y = issue(177)",
                _If("side != 0", ("x = y",)),
                _If("side == 0", ("x = y",)),
            )),
            _Drawing("s-fresco", "unknown", (), (
                "x = issue(178)", _If("flag != 0", ("markWall(x)",)),
            ), ("markWall", "stamp", ("dabInk(stamp)",))),
            _Drawing("s-collage", "unknown", (), (
                "x = issue(179)", "y = x", _If("side == 0", ("color(y + 4)",)),
            )),
        ),
    }
