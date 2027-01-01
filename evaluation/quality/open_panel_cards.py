"""Hand-labelled studio ribbons. Each repeated letter names the same ribbon.

The two input ribbons x and y can independently be any word over a and ~,
including the empty word. Question and exclamation marks reserve opaque steps.
"""


def cards():
    return {
        ("toggle", "calibration"): (
            # The two x strips cancel in parity. Empty y fires, y=~ does not.
            ("gold-pair", "mixed", ("x", "~", "y", "x")),
            # Three x strips count like one. Empty x is even, x=~ is odd.
            ("triple-blue", "mixed", ("x", "a", "x", "~~", "x")),
            # Each input contributes twice and the plain stripe adds no wave.
            ("woven-frame", "never", ("x", "y", "a", "x", "y")),
            # The two fixed waves and the two copies of y are both even.
            ("silver-rim", "never", ("~a", "y", "y", "a~")),
            ("mist-border", "unknown", ("?", "x", "a~")),
            ("cloud-spot", "unknown", ("y", "!", "~~", "x")),
        ),
        ("toggle", "heldout"): (
            # With y empty the three fixed waves fire until x supplies one more.
            ("indigo-pleat", "mixed", ("y", "~a~", "x", "y", "~")),
            # Independent ends can differ. Both empty is even, x=~ alone is odd.
            ("two-brushes", "mixed", ("x", "a~~a", "y")),
            # Four x strips and four fixed waves always contribute even totals.
            ("quartet", "never", ("x", "~~~", "x", "x", "a~", "x")),
            # Both pairs are mirrored around two fixed waves.
            ("mirror-band", "never", ("y", "x", "~a~", "x", "y")),
            ("blurred-tile", "unknown", ("x", "y", "?", "y", "x")),
            ("fog-stroke", "unknown", ("~", "!", "a", "y", "~")),
        ),
        ("ending", "calibration"): (
            # Empty x leaves no waves. For x=a~ the last a isolates one wave.
            ("twin-panels", "mixed", ("x", "x")),
            # With x empty the fixed wave fires for empty y but stops at y=a.
            ("open-edge", "mixed", ("x", "~", "y")),
            # The last plain stripe ends every run, even with both inputs empty.
            ("painted-stop", "never", ("y", "x", "y", "a")),
            # The fixed a separates the final two waves from both copies of x.
            ("double-trim", "never", ("x", "~", "x", "a~~")),
            ("veiled-frame", "unknown", ("a", "x", "?")),
            ("soft-shade", "unknown", ("!", "y", "x", "~")),
        ),
        ("ending", "heldout"): (
            # Both empty leave two waves. With x=a~ and y empty only one remains.
            ("folded-rim", "mixed", ("x", "y", "a~~", "y", "x")),
            # Empty y leaves an odd tail after the fixed a. For y=~ it becomes four.
            ("copper-loop", "mixed", ("y", "x", "y", "a~", "y", "~~")),
            # The last a in the penultimate piece fixes the tail at four waves.
            ("framed-stars", "never", ("x", "y", "x", "~a~", "~~~")),
            # The final a closes the design after both independent ribbons.
            ("sealed-canvas", "never", ("y", "~~", "x", "x", "y", "~a")),
            ("hazy-loop", "unknown", ("x", "?", "x", "~~")),
            ("hidden-rim", "unknown", ("y", "~a", "x", "!", "y")),
        ),
    }
