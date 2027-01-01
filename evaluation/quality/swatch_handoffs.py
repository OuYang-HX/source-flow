"""Hand-labelled drawing swatches. Only storage identity with base matters."""


def cards():
    split = "calibration"
    yield split, "plain-swatch", ["int *p=base;"], "p", True
    yield split, "saved-line", ["int *p=base;", "int *q=p;", "p=other;"], "q", True
    yield split, "restored-tint", ["int *p=third;", "p=base;", "p[1]=4;"], "&p[0]", True
    yield split, "painted-tile", ["int *p=base;", "p[0]=5;", "p=third;"], "base", True

    yield split, "matching-hues", ["int *p=other;"], "p", False
    yield split, "moved-brush", ["int *p=base;", "p=other;"], "&p[0]", False
    yield split, "earlier-palette", ["int *q=third;", "int *p=q;", "q=base;"], "p", False
    yield split, "same-stripe", ["int *p=base;", "p[2]=3;", "other[2]=3;"], "other", False

    yield split, "hidden-tint", ["int *p=base;", "mixInk(p);"], "p", None
    yield split, "optional-tile", ["int *p=other;", "if (base[0]) { p=base; }"], "p", None

    split = "heldout"
    yield split, "traced-rim", [
        "int *p=&base[0];", "int *q=&p[0];", "p=third;", "q[2]=1;",
    ], "&q[0]", True
    yield split, "crossed-inks", [
        "int *p=other;", "int *q=base;", "p=q;", "q=third;", "q[0]=1;",
    ], "p", True
    yield split, "saved-outline", [
        "int *p=base;", "int *q=p;", "int *r=q;", "p=other;", "q=p;", "r[1]=5;",
    ], "r", True
    yield split, "returned-pigment", [
        "int *p=third;", "int *q=other;", "q=&base[0];", "p=&q[0];", "q=other;",
    ], "p", True

    yield split, "copied-edge", [
        "int *p=base;", "int *q=&p[0];", "p=other;", "q=p;", "p=base;",
    ], "q", False
    yield split, "recolored-patch", [
        "int *p=third;", "p[0]=1;", "p[1]=2;", "p[2]=3;",
    ], "&p[0]", False
    yield split, "exchanged-panels", [
        "int *p=base;", "int *q=other;", "int *r=p;", "p=q;", "q=r;", "q[1]=1;",
    ], "p", False
    yield split, "detached-border", [
        "int *p=other;", "int *q=&p[0];", "int *r=q;", "q=base;", "p=q;",
    ], "&r[0]", False

    yield split, "clouded-layer", [
        "int *p=base;", "int *q=p;", "p=other;", "shadeTile(q);",
    ], "&q[0]", None
    yield split, "split-drawing", [
        "int *p=third;", "int *q=base;", "if (other[1]) { p=q; } else { p=other; }",
    ], "p", None
