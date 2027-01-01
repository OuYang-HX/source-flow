"""Hand-labelled virtual drawing archives, before adding the observation.

The root itself counts. Only ordinary instance fields carry stored objects;
all object initializers, including ignored ones, must allow finite construction.
Each card is a separate default-package source fragment.
"""


def _marked(name, fields=""):
    return f"final class {name} implements java.io.Serializable {{{fields}}}\n"


def _plain(name, fields=""):
    return f"final class {name} {{{fields}}}\n"


def cards():
    return {
        "calibration": [
            ("bare-stamp",
             _plain("Stamp"),
             "Stamp", "present"),
            ("paint-pot",
             _marked("Pot", " final Ink fill = new Ink(); ") + _plain("Ink"),
             "Pot", "present"),
            ("brush-tip",
             _plain("Tip", " final int width = 2; ")
             + _marked("Brush", " private final Tip point = new Tip(); "),
             "Brush", "present"),
            ("layered-paper",
             _marked("Sheet", " final Layer front = new Layer(); ")
             + _marked("Layer", " final Wash tint = new Wash(); ") + _plain("Wash"),
             "Sheet", "present"),
            ("paired-dyes",
             _marked("Palette", " final Red warm = new Red(); final Blue cool = new Blue(); ")
             + _marked("Red") + _plain("Blue"),
             "Palette", "present"),

            ("blank-canvas",
             _marked("Canvas"),
             "Canvas", "absent"),
            ("captioned-sketch",
             _marked("Sketch", ' final String title = "Moon"; final boolean shaded = true; '),
             "Sketch", "absent"),
            ("round-print",
             _marked("Circle", " final int radius = 5; ")
             + _marked("Print", " final Circle shape = new Circle(); "),
             "Print", "absent"),
            ("shared-chalk",
             _marked("Board", " static final Chalk stick = new Chalk(); ") + _plain("Chalk"),
             "Board", "absent"),
            ("temporary-grid",
             _plain("Grid") + _marked("Drawing", " transient final Grid guide = new Grid(); "),
             "Drawing", "absent"),

            ("missing-frame",
             _marked("Portrait", " final Frame border = new Frame(); "),
             "Portrait", "unknown"),
            ("looping-ring",
             _marked("Ring", " final Ring inner = new Ring(); "),
             "Ring", "unknown"),
        ],
        "heldout": [
            ("unsigned-mural",
             _marked("Panel") + _plain("Mural", " final Panel center = new Panel(); "),
             "Mural", "present"),
            ("woven-flower",
             _marked("Petal", " final Pigment hue = new Pigment(); ")
             + _marked("Stem", " final Pigment hue = new Pigment(); ")
             + _marked("Flower", " final Petal top = new Petal(); final Stem base = new Stem(); ")
             + _plain("Pigment"),
             "Flower", "present"),
            ("double-trace",
             _plain("Trace") + _marked("Outline",
                 " transient final Trace draft = new Trace(); final Trace edge = new Trace(); "),
             "Outline", "present"),
            ("nested-tiles",
             _marked("Mosaic", " final Row band = new Row(); ")
             + _marked("Tile", " final Glaze surface = new Glaze(); ")
             + _plain("Glaze") + _marked("Row", " final Tile middle = new Tile(); "),
             "Mosaic", "present"),
            ("colored-ribbon",
             _marked("Stripe", " static final Ribbon sample = new Ribbon(); ")
             + _plain("Ribbon") + _marked("Banner",
                 " final Stripe line = new Stripe(); private final Ribbon trim = new Ribbon(); "),
             "Banner", "present"),

            ("twin-wings",
             _marked("LeftWing", " final Feather plume = new Feather(); ")
             + _marked("Bird", " final LeftWing left = new LeftWing(); final RightWing right = new RightWing(); ")
             + _marked("Feather", ' final java.lang.String color = "Gold"; ')
             + _marked("RightWing", " final Feather plume = new Feather(); "),
             "Bird", "absent"),
            ("unused-easel",
             _plain("Easel", " final Peg pin = new Peg(); ") + _marked("Icon")
             + _plain("Peg") + _marked("Album", " final Icon cover = new Icon(); "),
             "Album", "absent"),
            ("dotted-veil",
             _marked("Curtain", " final Veil front = new Veil(); ")
             + _marked("Veil", " private transient final Dot guide = new Dot(); ")
             + _plain("Dot", " final Spot center = new Spot(); ") + _plain("Spot"),
             "Curtain", "absent"),
            ("floating-compass",
             _plain("Compass") + _plain("Ruler")
             + _marked("Arc", " static final Compass tool = new Compass(); ")
             + _marked("Dial", " final Arc rim = new Arc(); transient final Ruler guide = new Ruler(); "),
             "Dial", "absent"),
            ("miniature-scene",
             _marked("Scene", " final Hill back = new Hill(); final boolean dusk = false; ")
             + _marked("Hill", " final Tree oak = new Tree(); ")
             + _marked("Tree", " private final int leaves = 8; "),
             "Scene", "absent"),

            # Removing the transient storage edge cannot break construction.
            ("returning-wave",
             _marked("Wave", " transient final Foam crest = new Foam(); ")
             + _marked("Foam", " final Wave curl = new Wave(); "),
             "Wave", "unknown"),
            ("mutable-tint",
             _marked("Gradient", " final Shade base = new Shade(); ")
             + _marked("Shade", " private int tint = 4; "),
             "Gradient", "unknown"),
        ],
    }
