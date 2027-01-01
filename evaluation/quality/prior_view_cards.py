"""Hand-traced palette views at color(x), ordered by flag and side: 00, 01, 10, 11.

Only live views of the selected drawing created before its last mark count.
A copy preserves identity, a crop creates a new view, and losing a local
name does not erase the view. A missing mark or invalid operation is unknown.
"""

from .split_handle_cases import _If
from .view_life_cards import _clear, _guard, _hit


_REMOVE = ("removeCard", "card", ("erase(card)",))
_RENEW = ("renewPage", "page", ("refresh(page)",))


def cards():
    return {
        ("prior-views", "calibration"): (
            _hit("prior-alias", (False, False, True, True),
                 "a = issue(1)", "x = a", "v = crop(a)", "w = v", "mark(x)",
                 _If("flag == 0", ("erase(w)",))),
            _hit("prior-unbound", (True, False, True, False),
                 "x = issue(1)", "v = crop(x)", "mark(x)",
                 _If("side != 0", ("erase(v)",)), "v = crop(x)", "erase(v)"),
            _clear("prior-late", "x = issue(1)", "mark(x)", "v = crop(x)",
                   _If("flag == 0", ("erase(v)",))),
            _clear("prior-foreign", "x = issue(1)", "b = issue(1)", "v = crop(b)",
                   "mark(x)", _If("side != 0", ("erase(v)",))),
            _guard("prior-double-erase", "x = issue(1)", "v = crop(x)", "w = v",
                   "mark(x)", "erase(v)", _If("flag != 0", ("erase(w)",))),
            _guard("prior-wrong-page", "x = issue(1)", "b = issue(1)", "mark(b)",
                   _If("side == 0", ("mark(x)",))),
        ),
        ("prior-views", "heldout"): (
            # Removing the parent view does not remove its independent child.
            _hit("prior-child", (False, True, True, True),
                 "x = issue(1)", "v = crop(x)", "w = crop(v)", "mark(x)", "removeCard(v)",
                 _If("flag == 0", (_If("side == 0", ("removeCard(w)",)),)), helper=_REMOVE),
            # The view between marks qualifies only if the second mark occurs.
            _hit("prior-second-mark", (False, False, True, False),
                 "a = issue(1)", "x = a", "mark(x)", "v = crop(a)",
                 _If("flag != 0", ("mark(x)",)), _If("side != 0", ("removeCard(v)",)),
                 helper=_REMOVE),
            _clear("prior-renewed", "x = issue(1)", "a = x", "v = crop(a)", "w = crop(v)",
                   "mark(x)", _If("side == 0", ("erase(w)",)), "renewPage(a)", helper=_RENEW),
            _clear("prior-fresh-child", "x = issue(1)", "v = crop(x)", "mark(x)",
                   "w = crop(v)", "removeCard(v)", _If("flag != 0", ("removeCard(w)",)),
                   helper=_REMOVE),
            _guard("prior-stale-crop", "x = issue(1)", "v = crop(x)", "mark(x)", "refresh(x)",
                   _If("side != 0", ("v = crop(v)",))),
            _guard("prior-wrong-kind", "x = issue(1)", "v = crop(x)", "mark(x)",
                   _If("flag == 0", ("erase(x)",), ("refresh(v)",))),
        ),
    }
