"""Studio boards. Plain array values copy the board, addresses retain it."""


def cards():
    split = "calibration"
    yield split, "ink-dot", [], "&a", True
    yield split, "blue-line", [("b", "&a")], "b", True
    yield split, "paper-rim", [("b", "a")], "&a", True
    yield split, "leaf-print", [("b", "a"), ("c", "&a")], "c", True

    yield split, "chalk-dash", [], "a", False
    yield split, "gold-panel", [("b", "a")], "b", False
    yield split, "reed-frame", [("b", "a")], "&b", False
    yield split, "azure-wash", [("b", "a"), ("c", "&b")], "c", False

    yield split, "mist-patch", [], "?", None
    yield split, "soft-halo", [("b", "a")], "!", None

    split = "heldout"
    yield split, "rose-stencil", [("b", "a"), ("c", "&b")], "&a", True
    yield split, "painted-arch", [("b", "a"), ("c", "b"), ("d", "&a")], "d", True
    yield split, "folded-tile", [("b", "a"), ("c", "&a"), ("d", "&b")], "c", True
    yield split, "ochre-fan", [
        ("b", "a"), ("c", "a"), ("d", "&c"), ("e", "&a"), ("f", "b"),
    ], "e", True

    yield split, "dawn-shade", [("b", "a"), ("c", "&a")], "b", False
    yield split, "violet-arc", [("b", "a"), ("c", "b"), ("d", "&b")], "&c", False
    yield split, "pencil-border", [
        ("b", "a"), ("c", "a"), ("d", "&a"), ("e", "&b"), ("f", "&c"),
    ], "e", False
    yield split, "silver-star", [
        ("b", "a"), ("c", "b"), ("d", "c"), ("e", "&d"),
    ], "a", False

    yield split, "cloud-swirl", [("b", "a"), ("c", "b")], "?", None
    yield split, "hazy-grid", [("b", "a"), ("c", "a"), ("d", "b")], "!", None
