"""Hand-labelled palette expressions relative to x & (y | z)."""


def cards():
    split = "calibration"
    yield split, "blue-wash", "x & (y | z)", False
    yield split, "ochre-wash", "x | (y | z)", True
    yield split, "thin-rim", "x & y | x & z", False
    yield split, "wide-rim", "x & y | x | z", True
    yield split, "leaf-band", "x & x & (y | z)", False
    yield split, "rose-band", "x & x & (y & z)", True
    yield split, "paper-dot", "x & (y | z | y)", False
    yield split, "brush-dot", "x & (y | z & y)", True
    yield split, "cloud-edge", "ink(x) & (y | z)", None
    yield split, "mist-tile", "x & y | x & ink(z)", None

    split = "heldout"
    # The extra x & y term is absorbed by the first arm.
    yield split, "reed-panel", "x & (y | z) | (x & y)", False
    yield split, "gold-panel", "x & (y | z) | (x | y)", True
    # Within the parenthesis, y absorbs y & z.
    yield split, "layered-ink", "x & (y | (y & z) | z)", False
    yield split, "folded-ink", "x & (y & (y & z) | z)", True
    # Distribute x, then intersect with the same two hues in reverse.
    yield split, "twin-strokes", "(x & y | z & x) & (z | y)", False
    yield split, "split-strokes", "(x & y | z & x) & (z & y)", True
    # x absorbs x & y before the final intersection.
    yield split, "silk-frame", "(x | (x & y)) & (y | z)", False
    yield split, "linen-frame", "(x | (x & y)) | (y | z)", True
    yield split, "soft-arc", "(x | (x & y)) & (ink(y) | z)", None
    yield split, "hazy-border", "(x & ink(y) | z & x) & (z | y)", None
