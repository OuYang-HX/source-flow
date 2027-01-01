"""Studio drawings before color(x). Only live crops of the chosen painting count.

Rows follow flag, side = 00, 01, 10, 11. Rebinding the last name of a crop
leaves it live. Erasing a crop leaves its independently issued children live.
"""

from .split_handle_cases import _If
from .view_life_cards import _clear, _guard, _hit


_ERASE = ("liftTile", "tile", ("erase(tile)",))
_REFRESH = ("renewSheet", "sheet", ("refresh(sheet)",))


def cards():
    return {
        ("live-views", "calibration"): (
            _hit("live-copy", (False, False, True, True),
                 "x = issue(1)", "v = crop(x)", "w = v",
                 _If("flag == 0", ("erase(w)",))),
            _hit("live-unlabelled", (False, True, False, True),
                 "x = issue(1)", "b = issue(1)", "v = crop(x)",
                 _If("side != 0", ("v = crop(b)",)), "erase(v)"),
            _clear("live-distant", "x = issue(1)", "a = issue(1)", "v = crop(a)",
                   _If("flag != 0", ("erase(v)",))),
            _clear("live-clean", "x = issue(1)", "a = x", "v = crop(a)",
                   _If("side == 0", ("refresh(x)",), ("erase(v)",))),
            _guard("live-stale", "x = issue(1)", "v = crop(x)", "w = v",
                   _If("flag == 0", ("erase(v)",)), "erase(w)"),
            _guard("live-wrong-sheet", "x = issue(1)", "v = crop(x)",
                   _If("side != 0", ("refresh(v)",))),
        ),
        ("live-views", "heldout"): (
            _hit("live-child", (False, True, False, False),
                 "x = issue(1)", "v = crop(x)", "w = crop(v)", "liftTile(v)",
                 _If("flag != 0", ("refresh(x)",), (_If("side == 0", ("liftTile(w)",)),)),
                 helper=_ERASE),
            _hit("live-albums", (False, True, True, False),
                 "a = issue(1)", "b = issue(1)", "x = a", "v = crop(a)", "w = crop(b)",
                 _If("flag != 0", ("x = b",)),
                 _If("side == 0", ("renewSheet(a)",), ("renewSheet(b)",)),
                 helper=_REFRESH),
            _clear("live-pair", "x = issue(1)", "v = crop(x)", "w = crop(v)",
                   _If("side != 0", ("liftTile(v)",), ("liftTile(w)",)),
                   _If("side == 0", ("liftTile(v)",), ("liftTile(w)",)), helper=_ERASE),
            _clear("live-recut", "x = issue(1)", "a = x", "v = crop(a)", "renewSheet(a)",
                   _If("flag == 0", ("v = crop(x)",)),
                   _If("flag == 0", ("erase(v)",)), helper=_REFRESH),
            _guard("live-stale-parent", "x = issue(1)", "a = x", "v = crop(x)",
                   _If("side == 0", ("refresh(a)",)), "w = crop(v)"),
            _guard("live-wrong-tile", "x = issue(1)", "v = crop(x)", "w = v",
                   _If("flag != 0", ("w = x",)), "erase(w)"),
        ),
    }
