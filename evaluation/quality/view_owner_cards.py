"""Inert paintings. Hand labels refer to the caller's final retire(x).

Rows are (flag, side) = 00, 01, 10, 11. A crop is a distinct view but
shares the painted surface with the original and all its other views.
"""

from .split_handle_cases import _Drawing, _If


_NO = (False, False, False, False)


def cards() -> dict[tuple[str, str], tuple[_Drawing, ...]]:
    return {
        ("release-borrowed", "calibration"): (
            _Drawing("mat-rose", "present", (True, True, False, False), (
                "x = issue(180)", "y = loan(181)",
                _If("flag == 0", ("x = y",)),
            )),
            _Drawing("mat-tulip", "present", (False, True, False, True), (
                "x = loan(182)", "y = issue(183)",
                _If("side == 0", ("x = y",)),
            )),
            _Drawing("mat-lily", "absent", _NO, (
                "x = issue(184)", "y = loan(185)", "a = x",
                _If("flag != 0", ("x = y",)),
                _If("flag != 0", ("x = a",)),
            )),
            _Drawing("mat-iris", "absent", _NO, (
                "x = issue(186)", "y = loan(187)",
                _If("side != 0", ("color(y)",), ("color(x)",)),
            )),
            _Drawing("mat-daisy", "unknown", (), (
                "x = issue(188)", _If("side == 0", ("tracePetals(x)",)),
            )),
            _Drawing("mat-peony", "unknown", (), (
                "x = issue(189)", _If("flag != 0", ("color(x + 1)",)),
            )),
        ),
        ("release-borrowed", "heldout"): (
            _Drawing("mat-coast", "present", (False, True, True, False), (
                "x = issue(190)", "y = loan(191)", "a = x",
                _If("flag == 0", ("x = y",), ("a = y",)),
                _If("side == 0", ("x = a",)),
            )),
            _Drawing("mat-harbor", "present", (False, False, True, False), (
                "x = issue(192)", "y = loan(193)", "a = crop(y)",
                _If("flag != 0", ("shadeSky(a)", _If("side == 0", ("x = y",)))),
            ), ("shadeSky", "sky", ("color(sky)",))),
            _Drawing("mat-bay", "absent", _NO, (
                "x = loan(194)", "a = issue(195)",
                _If("side != 0", ("x = a",)),
                _If("side == 0", ("x = a",)),
            )),
            _Drawing("mat-wave", "absent", _NO, (
                "x = issue(196)", "y = loan(197)", "a = x",
                _If("flag == 0", ("a = y",)),
                _If("flag != 0", ("x = a",), ("color(a)",)),
            )),
            _Drawing("mat-ripple", "unknown", (), (
                "x = issue(198)", "a = crop(x)",
                _If("side != 0", ("glazeWater(a)",)),
            )),
            _Drawing("mat-sand", "unknown", (), (
                "x = issue(199)", "a = x",
                _If("flag == 0", ("color(a + 2)",)),
            )),
        ),
        ("release-invalid", "calibration"): (
            _Drawing("mat-hill", "present", (True, False, True, False), (
                "x = issue(200)", "a = crop(x)",
                _If("side == 0", ("x = a",)),
            )),
            _Drawing("mat-valley", "present", (True, True, False, True), (
                "x = issue(201)", "y = loan(202)",
                _If("flag == 0", ("x = y",), (_If("side != 0", ("retire(x)",)),)),
            )),
            _Drawing("mat-peak", "absent", _NO, (
                "x = issue(203)", "a = crop(x)", "b = x",
                _If("flag == 0", ("x = a",)),
                _If("flag == 0", ("x = b",)),
            )),
            _Drawing("mat-ridge", "absent", _NO, (
                "x = issue(204)", "a = issue(205)", "b = crop(a)",
                _If("side != 0", ("retire(a)",), ("color(b)",)),
            )),
            _Drawing("mat-cliff", "unknown", (), (
                "x = issue(206)", _If("flag != 0", ("sketchStone(x)",)),
            )),
            _Drawing("mat-rock", "unknown", (), (
                "x = issue(207)", _If("side == 0", ("color(x + 3)",)),
            )),
        ),
        ("release-invalid", "heldout"): (
            _Drawing("mat-arch", "present", (False, True, True, True), (
                "x = issue(120)", "y = loan(121)", "a = crop(x)", "b = crop(a)",
                _If("flag != 0", ("x = b",)),
                _If("side != 0", ("x = y",)),
            )),
            _Drawing("mat-dome", "present", (False, True, True, False), (
                "x = issue(122)", "y = issue(123)", "a = x",
                _If("flag != 0", ("x = y",)),
                _If("side == 0", ("putAway(y)",), ("putAway(a)",)),
            ), ("putAway", "canvas", ("retire(canvas)",))),
            _Drawing("mat-column", "absent", _NO, (
                "x = issue(124)", "a = issue(125)", "b = x",
                _If("side == 0", ("x = a",)),
                _If("side == 0", ("retire(b)",), ("retire(a)",)),
            )),
            _Drawing("mat-window", "absent", _NO, (
                "x = issue(126)", "y = loan(127)", "a = crop(y)", "b = crop(a)",
                _If("flag == 0", ("color(b)",), ("color(y)",)),
            )),
            _Drawing("mat-door", "unknown", (), (
                "x = issue(128)", "a = crop(x)",
                _If("side != 0", (_If("flag == 0", ("outlineArch(a)",)),)),
            )),
            _Drawing("mat-spire", "unknown", (), (
                "x = issue(129)", "a = crop(x)",
                _If("flag == 0", ("color(a + 4)",)),
            )),
        ),
        ("release-marked", "calibration"): (
            _Drawing("mat-stripe", "present", (True, True, False, False), (
                "x = issue(140)", "a = crop(x)",
                _If("flag == 0", ("color(a)",)),
            )),
            _Drawing("mat-circle", "present", (False, True, False, False), (
                "x = issue(141)", "a = crop(x)", "b = crop(a)",
                _If("side != 0", ("color(b)",)),
                _If("flag != 0", ("wipe(x)",)),
            )),
            _Drawing("mat-grid", "absent", _NO, (
                "x = issue(142)", "a = crop(x)",
                _If("side == 0", ("color(a)",)),
                _If("side == 0", ("wipe(x)",)),
            )),
            _Drawing("mat-line", "absent", _NO, (
                "x = issue(143)", "y = issue(144)", "a = crop(y)",
                _If("flag != 0", ("color(a)",), ("color(x)", "wipe(x)")),
            )),
            _Drawing("mat-spot", "unknown", (), (
                "x = issue(145)", "a = crop(x)",
                _If("flag == 0", ("stipple(a)",)),
            )),
            _Drawing("mat-cross", "unknown", (), (
                "x = issue(146)", _If("side != 0", ("color(x + 5)",)),
            )),
        ),
        ("release-marked", "heldout"): (
            _Drawing("mat-rain", "present", (True, False, False, True), (
                "x = issue(150)", "y = issue(151)", "a = crop(x)", "b = crop(y)",
                _If("side != 0", ("a = b",)), "c = crop(a)", "shadeRain(c)",
                _If("flag != 0", ("x = y",)),
            ), ("shadeRain", "drop", ("color(drop)",))),
            _Drawing("mat-cloud", "present", (False, True, True, True), (
                "x = issue(152)", "a = crop(x)", "b = crop(a)", "c = x",
                "color(b)", _If("flag == 0", ("wipe(c)",)),
                _If("side != 0", ("color(a)",)),
            )),
            _Drawing("mat-snow", "absent", _NO, (
                "x = issue(153)", "a = crop(x)", "b = crop(a)", "c = crop(x)",
                _If("flag == 0", ("color(b)",), ("color(c)",)), "clearSky(x)",
            ), ("clearSky", "sky", ("wipe(sky)",))),
            _Drawing("mat-fog", "absent", _NO, (
                "x = issue(154)", "y = issue(155)", "a = crop(x)", "b = crop(y)",
                _If("side != 0", ("color(a)",), ("color(b)",)),
                _If("side != 0", ("x = y",)),
            )),
            _Drawing("mat-light", "unknown", (), (
                "x = issue(156)", "a = crop(x)", "b = crop(a)",
                _If("side == 0", ("softenLight(b)",)),
            )),
            _Drawing("mat-wind", "unknown", (), (
                "x = issue(157)", "a = crop(x)", "b = crop(a)",
                _If("flag != 0", ("color(b + 6)",)),
            )),
        ),
    }
