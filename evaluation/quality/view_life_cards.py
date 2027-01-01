"""Studio views before a final observation of x. Rows are 00, 01, 10, 11."""

from .split_handle_cases import _Drawing, _If


def _hit(name, rows, *steps, helper=None):
    return _Drawing("lens-" + name, "present", rows, steps, helper)


def _clear(name, *steps, helper=None):
    return _Drawing("lens-" + name, "absent", (False,) * 4, steps, helper)


def _guard(name, *steps):
    return _Drawing("lens-" + name, "unknown", (), steps)


_CLOSE = ("closeAlbum", "page", ("retire(page)",))
_REDRAW = ("redraw", "page", ("refresh(page)",))


def cards() -> dict[tuple[str, str], tuple[_Drawing, ...]]:
    return {
        ("owner-ended", "calibration"): (
            _hit("framed", (True, True, False, False),
                 "a = issue(1)", "x = crop(a)", _If("flag == 0", ("retire(a)",))),
            _hit("borrowed", (False, False, False, True),
                 "a = issue(1)", "b = issue(1)", "x = crop(a)",
                 _If("side != 0", ("x = crop(b)",)), _If("flag != 0", ("retire(b)",))),
            _clear("other", "a = issue(1)", "b = issue(1)", "x = crop(b)",
                   _If("side == 0", ("retire(a)",))),
            _clear("switch", "a = issue(1)", "x = crop(a)",
                   _If("flag == 0", ("x = issue(1)",)), _If("flag == 0", ("retire(a)",))),
            _guard("dye", "a = issue(1)", "x = crop(a)", _If("flag != 0", ("dyePaper(a)",))),
            _guard("slide", "a = issue(1)", "x = crop(a)", _If("side != 0", ("retire(a + 1)",))),
        ),
        ("owner-ended", "heldout"): (
            _hit("detail", (False, True, False, False),
                 "a = issue(1)", "b = a", "v = crop(b)", "x = crop(v)",
                 _If("flag == 0", (_If("side != 0", ("closeAlbum(a)",)),)), helper=_CLOSE),
            _hit("cross", (True, False, False, True),
                 "a = issue(1)", "b = issue(1)", "v = crop(a)", "x = crop(b)",
                 _If("flag == 0", ("x = v",)), _If("side == 0", ("retire(a)",), ("retire(b)",))),
            _clear("spare", "a = issue(1)", "v = crop(a)", "x = crop(v)",
                   "a = issue(1)", _If("side != 0", ("closeAlbum(a)",)), helper=_CLOSE),
            _clear("complement", "a = issue(1)", "b = issue(1)", "x = crop(a)",
                   _If("side == 0", ("x = crop(b)",)),
                   _If("side == 0", ("retire(a)",), ("retire(b)",))),
            _guard("hidden", "a = issue(1)", "v = crop(a)", "x = crop(v)",
                   _If("flag == 0", ("mountPage(a)",))),
            _guard("move", "a = issue(1)", "b = a", "x = crop(b)",
                   _If("side == 0", ("retire(b + 2)",))),
        ),
        ("expired-view", "calibration"): (
            _hit("revision", (False, True, False, True),
                 "a = issue(1)", "x = crop(a)", _If("side != 0", ("refresh(a)",))),
            _hit("pencil", (False, False, True, False),
                 "a = issue(1)", "b = a", "x = a", _If("flag != 0", ("x = crop(b)",)),
                 _If("side == 0", ("refresh(a)",))),
            _clear("late", "a = issue(1)", _If("side != 0", ("refresh(a)",)), "x = crop(a)"),
            _clear("unrelated", "a = issue(1)", "b = issue(1)", "x = crop(a)",
                   _If("flag != 0", ("refresh(b)",))),
            _guard("splash", "a = issue(1)", "x = crop(a)", _If("side == 0", ("splashInk(a)",))),
            _guard("offset", "a = issue(1)", "x = crop(a)", _If("flag == 0", ("refresh(a + 3)",))),
        ),
        ("expired-view", "heldout"): (
            _hit("enlarged", (True, False, True, True),
                 "a = issue(1)", "v = crop(a)", "x = crop(v)", "b = a",
                 _If("flag != 0", ("redraw(b)",), (_If("side == 0", ("redraw(a)",)),)),
                 helper=_REDRAW),
            _hit("swap", (False, True, True, False),
                 "a = issue(1)", "b = issue(1)", "x = crop(a)", "v = crop(b)",
                 _If("side != 0", ("x = v",)), _If("flag == 0", ("refresh(b)",), ("refresh(a)",))),
            _clear("renewed", "a = issue(1)", "x = crop(a)", _If("flag == 0", ("redraw(a)",)),
                   _If("flag == 0", ("x = crop(a)",)), helper=_REDRAW),
            _clear("stencil", "a = issue(1)", "b = a", "v = crop(b)", "x = crop(v)",
                   _If("side == 0", ("b = issue(1)",)), _If("side == 0", ("refresh(b)",))),
            _guard("smudge", "a = issue(1)", "v = crop(a)", "x = crop(v)",
                   _If("side != 0", ("blurPaper(a)",))),
            _guard("drift", "a = issue(1)", "b = a", "x = crop(a)",
                   _If("flag != 0", ("refresh(b + 4)",))),
        ),
        ("release-view", "calibration"): (
            _hit("portion", (False, False, True, True),
                 "a = issue(1)", "x = a", _If("flag != 0", ("x = crop(a)",))),
            _hit("loose", (True, False, False, False),
                 "a = issue(1)", "x = crop(a)", _If("side != 0", ("x = a",)),
                 _If("flag != 0", ("x = issue(1)",))),
            _clear("base", "x = issue(1)", "v = crop(x)", _If("flag != 0", ("v = crop(v)",))),
            _clear("restore", "a = issue(1)", "x = a", _If("side == 0", ("x = crop(a)",)),
                   _If("side == 0", ("x = a",))),
            _guard("tint", "x = issue(1)", "v = crop(x)", _If("side == 0", ("tintPage(v)",))),
            _guard("shifted", "a = issue(1)", "x = crop(a)", _If("flag == 0", ("color(a + 5)",))),
        ),
        ("release-view", "heldout"): (
            _hit("zoom", (False, False, False, True),
                 "a = issue(1)", "v = crop(a)", "x = a",
                 _If("flag != 0", (_If("side != 0", ("x = crop(v)",)),))),
            _hit("exchange", (True, False, False, True),
                 "a = issue(1)", "b = issue(1)", "x = a", "v = crop(b)",
                 _If("flag == 0", ("x = v", "v = a")), _If("side != 0", ("x = v",))),
            _clear("intact", "a = issue(1)", "b = a", "v = crop(b)", "x = crop(v)",
                   _If("side == 0", ("x = b",), ("x = issue(1)",))),
            _clear("returned", "a = issue(1)", "x = a", "v = crop(a)",
                   _If("flag != 0", ("v = issue(1)",)), _If("flag != 0", ("x = v",))),
            _guard("unseen", "a = issue(1)", "v = crop(a)", "x = crop(v)",
                   _If("flag != 0", ("traceFrame(v)",))),
            _guard("adjusted", "a = issue(1)", "v = crop(a)", "x = a",
                   _If("side != 0", ("color(v + 6)",))),
        ),
    }
