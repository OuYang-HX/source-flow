"""Hand-labelled drawing panels. A one means a missing hook for false, then true."""


_BASE = "class PanelBase { public void draw(boolean p) {} }\n"
_LAYER = _BASE + "class PaperLayer extends PanelBase {}\n"


def cards():
    return {
        "calibration": [
            ("ink-line", _BASE,
             "class InkLine extends PanelBase { public void draw(boolean p) { super.draw(p); } }",
             "\n", "00"),
            ("two-tones", _BASE,
             "class TwoTones extends PanelBase { public void draw(boolean p) { "
             "if (p) { super.draw(p); } else { super.draw(!p); } } }",
             "\n", "00"),
            ("early-wash", _BASE,
             "class EarlyWash extends PanelBase { public void draw(boolean p) { "
             "super.draw(!p); if (p) { return; } } }",
             "\n", "00"),
            ("paper-grain", _LAYER,
             "class PaperGrain extends PaperLayer { public void draw(boolean p) { "
             "{ super.draw(p); } return; } }",
             "\n", "00"),
            ("solid-tile", _BASE,
             "class SolidTile extends PanelBase { public void draw(boolean p) { "
             "if (p || !p) { super.draw(p); } } }",
             "\n", "00"),

            ("blank-canvas", _BASE,
             "class BlankCanvas extends PanelBase {}",
             "\n", "11"),
            ("silent-frame", _BASE,
             "class SilentFrame extends PanelBase { public void draw(boolean p) { ; } }",
             "\n", "11"),
            ("lit-edge", _BASE,
             "class LitEdge extends PanelBase { public void draw(boolean p) { "
             "if (p) { super.draw(!p); } } }",
             "\n", "10"),
            ("short-stroke", _BASE,
             "class ShortStroke extends PanelBase { public void draw(boolean p) { "
             "if (p) { return; } super.draw(p); } }",
             "\n", "01"),
            ("dark-dot", _LAYER,
             "class DarkDot extends PaperLayer { public void draw(boolean p) { "
             "if (!p) { super.draw(p); } return; } }",
             "\n", "01"),

            ("looping-arc", _BASE,
             "class LoopingArc extends PanelBase { public void draw(boolean p) { "
             "while (p) { super.draw(p); return; } } }",
             "\n", "?"),
            ("final-glaze", _BASE,
             "class FinalGlaze extends PanelBase { public void draw(boolean p) { "
             "try { if (p) { return; } } finally { super.draw(p); } } }",
             "\n", "?"),
        ],
        "heldout": [
            # The early exit already has a call. Only the false path falls through.
            ("split-border", _LAYER,
             "class SplitBorder extends PaperLayer { public void draw(boolean p) { "
             "if (p && true) { super.draw(p); return; } super.draw(!p); } }",
             "\n", "00"),
            ("paired-rims", _BASE,
             "class PairedRims extends PanelBase { public void draw(boolean p) { "
             "if (!p) { super.draw(p); } if (p) { super.draw(!p); } } }",
             "\n", "00"),
            ("hidden-fold", _BASE,
             "class HiddenFold extends PanelBase { public void draw(boolean p) { "
             "if (p && !p) { return; } { super.draw(p); } } }",
             "\n", "00"),
            ("double-leaf", _LAYER,
             "class DoubleLeaf extends PaperLayer { public void draw(boolean p) { "
             "if (!(p || false)) { { super.draw(!p); } } else { super.draw(p); return; } } }",
             "\n", "00"),
            ("nested-stamp", _BASE,
             "class NestedStamp extends PanelBase { public void draw(boolean p) { "
             "if (p) { if (p) { super.draw(p); } } else { super.draw(!p); } return; } }",
             "\n", "00"),

            # A matching declaration in a descendant cannot supply the selected class's hook.
            ("inherited-sheet", _LAYER,
             "class InheritedSheet extends PaperLayer {}",
             "\nclass LeafSheet extends InheritedSheet { public void draw(boolean p) { super.draw(p); } }\n",
             "11"),
            ("plain-band", _BASE,
             "class PlainBand extends PanelBase { public void draw(boolean p) { "
             "if (!p) { return; } else { ; } } }",
             "\n", "11"),
            ("dim-corner", _LAYER,
             "class DimCorner extends PaperLayer { public void draw(boolean p) { "
             "if (p || false) { ; } else { return; } super.draw(!p); } }",
             "\n", "10"),
            ("narrow-fan", _BASE,
             "class NarrowFan extends PanelBase { public void draw(boolean p) { "
             "if (p) { if (!p) { super.draw(p); } return; } super.draw(!p); } }",
             "\n", "01"),
            ("faded-seam", _BASE,
             "class FadedSeam extends PanelBase { public void draw(boolean p) { "
             "if (!(p && true)) { ; } else { super.draw(p); return; } return; } }",
             "\n", "10"),

            ("separate-easel", _BASE + "class Easel { public void draw(boolean p) {} }\n",
             "class SeparateEasel extends Easel { public void draw(boolean p) { super.draw(p); } }",
             "\n", "?"),
            ("rolled-strip", _LAYER,
             "class RolledStrip extends PaperLayer { public void draw(boolean p) { "
             "do { if (p) { return; } super.draw(p); } while (p); } }",
             "\n", "?"),
        ],
    }
