"""Drawing tokens before the final color(x). Rows follow flag, side = 00..11."""

from .split_handle_cases import _Drawing, _If


def _hit(name, rows, *steps, helper=None):
    return _Drawing("t-" + name, "present", rows, steps, helper)


def _clear(name, *steps, helper=None):
    return _Drawing("t-" + name, "absent", (False,) * 4, steps, helper)


def _guard(name, *steps, helper=None):
    return _Drawing("t-" + name, "unknown", (), steps, helper)


_DRY = ("dryInk", "ink", ("retire(ink)",))
_SEAL = ("sealPage", "page", ("retire(page)",))


def cards() -> dict[tuple[str, str], tuple[_Drawing, ...]]:
    return {
        ("released-use", "calibration"): (
            _hit("faded", (True, True, False, False), "x = issue(1)", "y = x",
                 _If("flag == 0", ("retire(y)",))),
            _hit("lower", (False, False, True, False), "x = issue(2)", "y = issue(3)",
                 _If("flag != 0", ("x = y",)), _If("side == 0", ("retire(y)",))),
            _clear("fresh", "x = issue(4)", _If("side != 0", ("retire(x)",)),
                   _If("side != 0", ("x = issue(4)",))),
            _clear("separate", "x = issue(5)", "y = x",
                   _If("flag == 0", ("y = issue(6)", "retire(y)"))),
            _guard("wash", "x = issue(7)", _If("flag != 0", ("washInk(x)",))),
            _guard("offset", "x = issue(8)", _If("side == 0", ("retire(x + 1)",))),
        ),
        ("released-use", "heldout"): (
            _hit("trace", (False, True, True, False), "x = issue(9)", "y = issue(9)",
                 _If("flag == 0", ("dryInk(x)",), ("dryInk(y)",)),
                 _If("side == 0", ("x = y",)), helper=_DRY),
            _hit("outline", (False, True, False, False), "x = issue(10)", "y = x",
                 "x = issue(11)", _If("flag == 0", (_If("side != 0", ("x = y",)),)),
                 "retire(y)"),
            _clear("flip", "x = issue(12)", "y = issue(13)",
                   _If("side == 0", ("dryInk(x)",), ("dryInk(y)",)),
                   _If("side == 0", ("x = y",)), helper=_DRY),
            _clear("repaint", "x = issue(14)", "y = x", _If("flag != 0", ("x = issue(15)",)),
                   _If("flag != 0", ("retire(y)",))),
            _guard("mural", "x = issue(16)", "y = x", _If("side != 0", ("traceInk(y)",)),
                   helper=("traceInk", "ink", ("fadeInk(ink)",))),
            _guard("shift", "x = issue(17)", "y = x", _If("flag == 0", ("dryInk(y + 2)",)),
                   helper=_DRY),
        ),
        ("lost-reference", "calibration"): (
            _hit("replace", (False, True, False, True), "x = issue(1)",
                 _If("side != 0", ("x = issue(2)",))),
            _hit("last", (True, False, False, False), "x = issue(3)", "y = x",
                 _If("flag == 0", ("x = issue(4)",)), _If("side == 0", ("y = x",))),
            _clear("backup", "x = issue(5)", "y = x",
                   _If("flag != 0", ("x = issue(5)",)), "color(y)"),
            _clear("retired", "x = issue(6)", "y = issue(7)",
                   _If("flag == 0", ("retire(x)",)), _If("flag == 0", ("x = y",))),
            _guard("store", "x = issue(8)", _If("side == 0", ("storeInk(x)", "x = issue(9)"))),
            _guard("slide", "x = issue(10)", _If("flag != 0", ("retire(x + 3)", "x = issue(11)"))),
        ),
        ("lost-reference", "heldout"): (
            _hit("transfer", (False, True, True, False), "x = issue(12)", "y = issue(13)",
                 _If("flag == 0", ("sealPage(x)",), ("sealPage(y)",)),
                 _If("side == 0", ("x = y",), ("y = x",)), helper=_SEAL),
            _hit("vanish", (False, False, False, True), "x = issue(14)", "y = x", "z = y",
                 "x = issue(15)", _If("side != 0", ("y = x",)), _If("flag != 0", ("z = x",))),
            _clear("safe-sheet", "x = issue(16)", "y = x", "x = issue(17)",
                   _If("side != 0", ("sealPage(y)",)), _If("side != 0", ("y = x",)), helper=_SEAL),
            _clear("archive", "x = issue(18)", "y = x", "z = y", "x = issue(19)",
                   _If("flag == 0", ("y = x",)), _If("flag != 0", ("z = x",))),
            _guard("drawer", "x = issue(20)", "y = x", _If("side != 0", ("fileInk(y)",)), "y = x"),
            _guard("layer", "x = issue(21)", _If("flag == 0", ("sealPage(x + 4)",)),
                   "x = issue(22)", helper=_SEAL),
        ),
        ("outstanding-end", "calibration"): (
            _hit("unfinished", (False, False, True, True), "x = issue(1)",
                 _If("flag == 0", ("retire(x)",))),
            _hit("leftover", (False, True, False, True), "x = issue(2)", "y = x",
                 _If("side != 0", ("y = issue(3)",)), "retire(x)"),
            _clear("matched", "x = issue(4)", "y = x",
                   _If("side == 0", ("retire(y)",), ("retire(x)",))),
            _clear("balanced", "x = issue(5)", _If("flag == 0", ("retire(x)",)),
                   _If("flag != 0", ("retire(x)",))),
            _guard("gloss", "x = issue(6)", _If("side == 0", ("glossInk(x)",)), "retire(x)"),
            _guard("lift", "x = issue(7)", _If("flag != 0", ("retire(x + 5)",), ("retire(x)",))),
        ),
        ("outstanding-end", "heldout"): (
            _hit("extra", (False, True, False, False), "x = issue(8)", "y = x",
                 _If("flag == 0", ("y = issue(9)", _If("side == 0", ("sealPage(y)",)))),
                 "sealPage(x)", helper=_SEAL),
            _hit("unframed", (False, False, True, False), "x = issue(10)", "y = issue(11)",
                 _If("flag == 0", ("retire(y)",), (_If("side != 0", ("retire(y)",)),)),
                 "retire(x)"),
            _clear("tidy", "x = issue(12)", "y = x", _If("side != 0", ("x = issue(13)",)),
                   "dryInk(y)", _If("side != 0", ("dryInk(x)",)), helper=_DRY),
            _clear("pair", "x = issue(14)", "y = issue(15)",
                   _If("flag == 0", ("retire(y)",), ("retire(x)",)),
                   _If("flag != 0", ("retire(y)",), ("retire(x)",))),
            _guard("outline-sheet", "x = issue(16)", "y = x", _If("flag == 0", ("filePage(y)",)),
                   helper=("filePage", "page", ("finishPage(page)",))),
            _guard("moved", "x = issue(17)", "y = issue(18)", "retire(y)",
                   _If("side != 0", ("retire(x + 6)",), ("retire(x)",))),
        ),
        ("peak-cost", "calibration"): (
            _hit("heavy", (True, True, False, False), "x = issue(6)", "y = x",
                 _If("flag == 0", ("y = issue(5)", "retire(y)"))),
            _hit("stack", (False, True, False, False), "x = issue(4)", "y = x", "z = x",
                 _If("flag == 0", ("y = issue(3)",)), _If("side != 0", ("z = issue(4)",))),
            _clear("exact", "x = issue(6)", "y = x", _If("side != 0", ("y = issue(4)",))),
            _clear("successive", "x = issue(8)", _If("flag != 0", ("retire(x)",)),
                   _If("flag != 0", ("x = issue(9)",))),
            _guard("weigh", "x = issue(4)", _If("flag == 0", ("weighInk(x)",))),
            _guard("scaled", "x = issue(5)", _If("side != 0", ("retire(x + 7)",))),
        ),
        ("peak-cost", "heldout"): (
            _hit("stacked", (False, False, True, False), "x = issue(7)", "y = x",
                 _If("flag == 0", ("dryInk(y)",), (_If("side != 0", ("dryInk(x)",)),)),
                 "x = issue(4)", "dryInk(x)", helper=_DRY),
            _hit("overlap", (False, True, True, True), "x = issue(6)", "y = issue(4)", "z = x",
                 _If("flag == 0", ("retire(x)",), ("retire(y)",)),
                 _If("side == 0", ("z = issue(5)",), ("z = issue(7)",))),
            _clear("timed", "x = issue(9)", "y = x",
                   _If("flag == 0", ("sealPage(y)", "x = issue(10)"), ("x = issue(1)",)),
                   helper=_SEAL),
            _clear("exclusive", "x = issue(3)", "y = x", "z = x",
                   _If("side == 0", ("y = issue(7)",)), _If("side != 0", ("z = issue(6)",))),
            _guard("unweighed", "x = issue(3)", "y = x", _If("flag != 0", ("blendInk(y)",))),
            _guard("adjusted", "x = issue(9)", "y = x", _If("side == 0", ("dryInk(y + 8)",)),
                   helper=_DRY),
        ),
    }
