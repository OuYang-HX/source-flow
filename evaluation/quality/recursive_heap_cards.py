"""Inert Java studio exercises. Observe the sole mark declaration.

Cycle means an unbounded recursive descent in the classroom semantics,
ignoring physical stack limits. Only the true input descends forever in
mixed cards. Unknown covers missing definitions and bounded inspection.
"""


def _pad(members, steps, *, flip=False):
    parameter = "boolean flip" if flip else ""
    return (
        "class Pad {\n"
        f"    {members}\n"
        f"    static void paint({parameter}) {{\n"
        f"        {steps}\n"
        "        boolean mark = true;\n"
        "    }\n"
        "}\n"
    )


def cards():
    return {
        "calibration": (
            # The same brush calls itself with no state change.
            ("ink-loop", "cycle", _pad(
                "void ink() { ink(); }",
                "Pad brush = new Pad(); brush.ink();")),
            # A fresh blank sheet starts the same descent as its predecessor.
            ("fresh-sheet", "cycle", _pad(
                "static void fold(Pad sheet) { Pad next = new Pad(); fold(next); }",
                "Pad page = new Pad(); fold(page);")),
            # Every constructor allocates another pad before it can finish.
            ("endless-stack", "cycle", _pad(
                "Pad() { Pad layer = new Pad(); }",
                "Pad base = new Pad();")),

            # Each stroke removes one remaining stripe until none are left.
            ("three-stripes", "reached", _pad(
                "static void stripe(int n) { if (n > 0) { stripe(n - 1); } }",
                "int count = 3; stripe(count);")),
            # The same receiver now carries a different flag on reentry.
            ("dry-paint", "reached", _pad(
                "boolean dry;\n"
                "    void finish() { if (!dry) { dry = true; finish(); } }",
                "Pad page = new Pad(); page.finish();")),
            # The first call and its child both return before the second call.
            ("paired-dots", "reached", _pad(
                "static void dot(boolean repeat) { if (repeat) { dot(false); } }",
                "dot(true); dot(true);")),

            # Only the true argument causes an identical recursive call.
            ("looping-rim", "mixed", _pad(
                "static void rim(boolean again) { if (again) { rim(again); } }",
                "rim(flip);", flip=True)),
            # The constructor stores the chosen flag and the method never clears it.
            ("wet-wash", "mixed", _pad(
                "boolean wet;\n"
                "    Pad(boolean start) { wet = start; }\n"
                "    void wash() { if (wet) { wash(); } }",
                "Pad page = new Pad(flip); page.wash();", flip=True)),

            # The unseen brush action must complete before the next stroke.
            ("missing-tint", "unknown", _pad(
                "static void tint() { mixInk(); tint(); }",
                "tint();")),
            # Every recursive integer differs and the descent exceeds twelve calls.
            ("long-border", "unknown", _pad(
                "static void border(int n) { if (n > 0) { border(n - 1); } }",
                "border(24);")),
        ),
        "heldout": (
            # The unequal flags distinguish the sheets. Two swaps restore their order.
            ("traded-panels", "cycle", _pad(
                "boolean blue;\n"
                "    static void trade(Pad left, Pad right) { trade(right, left); }",
                "Pad a = new Pad(); Pad b = new Pad(); a.blue = true; trade(a, b);")),
            # Both methods pass a newly allocated blank receiver to the other.
            ("rolling-print", "cycle", _pad(
                "void roll() { Pad next = new Pad(); next.printBand(); }\n"
                "    void printBand() { Pad next = new Pad(); next.roll(); }",
                "Pad sheet = new Pad(); sheet.roll();")),
            # The shared shade alternates twice per round, restoring the entry state.
            ("alternating-wash", "cycle", _pad(
                "static boolean pale;\n"
                "    static void lighten() { pale = true; darken(); }\n"
                "    static void darken() { pale = false; lighten(); }",
                "pale = false; lighten();")),

            # A new receiver inherits the finished shared flag, so it does not recur.
            ("shared-finish", "reached", _pad(
                "static boolean ready;\n"
                "    void glaze() { if (!ready) { ready = true; Pad next = new Pad(); next.glaze(); } }",
                "ready = false; Pad sheet = new Pad(); sheet.glaze();")),
            # Swapping brings the already painted sheet into the first position.
            ("painted-first", "reached", _pad(
                "boolean painted;\n"
                "    static void turn(Pad top, Pad back) { if (!top.painted) { turn(back, top); } }",
                "Pad a = new Pad(); Pad b = new Pad(); b.painted = true; turn(a, b);")),
            # Each pair of methods consumes one layer. The two full descents are siblings.
            ("paired-layers", "reached", _pad(
                "void layer(int n) { if (n > 0) { trim(n); } }\n"
                "    void trim(int n) { layer(n - 1); }",
                "Pad page = new Pad(); page.layer(2); page.layer(2);")),

            # A false flag ends at the second method. A true flag returns to the first.
            ("woven-edge", "mixed", _pad(
                "static void weave(Pad page) { outline(page); }\n"
                "    static void outline(Pad page) { if (page.loop) { weave(page); } }\n"
                "    boolean loop;",
                "Pad page = new Pad(); page.loop = flip; weave(page);", flip=True)),
            # The false constructor creates one final sheet. True propagates to every sheet.
            ("copied-pattern", "mixed", _pad(
                "Pad(boolean repeat, boolean first) {\n"
                "        if (first || repeat) { Pad next = new Pad(repeat, false); }\n"
                "    }",
                "Pad sheet = new Pad(flip, true);", flip=True)),

            # A missing color decision controls reentry into the first method.
            ("hidden-color", "unknown", _pad(
                "void shade() { blend(); }\n"
                "    void blend() { if (needsInk()) { shade(); } }",
                "Pad sheet = new Pad(); sheet.shade();")),
            # The argument grows on every round, exceeding the bound before reaching 20.
            ("deep-hatching", "unknown", _pad(
                "void hatch(int n) { if (n < 20) { stroke(n); } }\n"
                "    void stroke(int n) { int next = n + 1; hatch(next); }",
                "Pad page = new Pad(); page.hatch(1);")),
        ),
    }
