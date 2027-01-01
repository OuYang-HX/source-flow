"""Hand-counted geometry charts. Missing ancestors leave a chart unresolved."""


def cards():
    return {
        "calibration": (
            ("straight-ladder", "depth", "present", 3, (
                ("Dot", ""), ("Line", "Dot"), ("Arc", "Line"), ("Pick", "Arc"),
            )),
            ("forked-ladder", "depth", "present", 4, (
                ("Shape", ""), ("Oval", "Shape"), ("Disk", "Oval"),
                ("Ring", "Oval"), ("Loop", "Ring"), ("Pick", "Loop"),
            )),
            # The extra edge below Pick does not extend its ancestry.
            ("short-stem", "depth", "absent", 2, (
                ("Line", ""), ("Ray", "Line"), ("Pick", "Ray"), ("Dash", "Pick"),
            )),
            ("root-dot", "depth", "absent", 0, (
                ("Pick", ""), ("Dot", "Pick"), ("Tip", "Dot"), ("Line", ""),
            )),
            ("missing-axis", "depth", "unknown", None, (
                ("Dot", ""), ("Pick", "Axis"), ("Ray", "Pick"),
            )),
            ("three-spokes", "children", "present", 3, (
                ("Pick", ""), ("Line", "Pick"), ("Arc", "Pick"), ("Dot", "Pick"),
            )),
            ("four-corners", "children", "present", 4, (
                ("Shape", ""), ("Pick", "Shape"), ("Ray", "Pick"), ("Tip", "Pick"),
                ("Kite", "Pick"), ("Oval", "Pick"), ("Ring", "Oval"),
            )),
            # Only Line and Arc touch Pick directly.
            ("two-branches", "children", "absent", 2, (
                ("Pick", ""), ("Line", "Pick"), ("Dot", "Line"),
                ("Arc", "Pick"), ("Loop", "Arc"), ("Ring", "Loop"),
            )),
            ("single-tip", "children", "absent", 1, (
                ("Ray", ""), ("Pick", "Ray"), ("Tip", "Pick"), ("Dot", "Ray"),
            )),
            ("missing-plane", "children", "unknown", None, (
                ("Pick", "Plane"), ("Arc", "Pick"), ("Oval", "Pick"),
            )),
        ),
        "heldout": (
            ("offset-spine", "depth", "present", 5, (
                ("Dot", ""), ("Plane", ""), ("Grid", "Plane"), ("Ray", "Dot"),
                ("Tile", "Grid"), ("Kite", "Tile"), ("Tip", "Kite"),
                ("Pick", "Tip"), ("Dash", "Pick"),
            )),
            ("shared-trunk", "depth", "present", 3, (
                ("Shape", ""), ("Arc", "Shape"), ("Oval", "Arc"), ("Ring", "Oval"),
                ("Loop", "Ring"), ("Bow", "Arc"), ("Pick", "Bow"), ("Tip", "Bow"),
            )),
            # A deeper neighboring chain does not raise Pick above two.
            ("parallel-stems", "depth", "absent", 2, (
                ("Plane", ""), ("Grid", "Plane"), ("Dot", ""), ("Line", "Dot"),
                ("Ray", "Line"), ("Dash", "Ray"), ("Pick", "Grid"), ("Tile", "Pick"),
            )),
            ("shallow-fan", "depth", "absent", 1, (
                ("Grid", ""), ("Pick", "Grid"), ("Tile", "Pick"),
                ("Kite", "Tile"), ("Tip", "Kite"), ("Arc", "Pick"), ("Oval", "Pick"),
            )),
            ("lost-origin", "depth", "unknown", None, (
                ("Line", "Dot"), ("Ray", "Line"), ("Pick", "Ray"), ("Grid", ""),
            )),
            # The five direct spokes are interleaved with two deeper tips.
            ("woven-fan", "children", "present", 5, (
                ("Plane", ""), ("Grid", "Plane"), ("Pick", "Grid"), ("Dot", "Pick"),
                ("Arc", "Pick"), ("Bow", "Arc"), ("Ray", "Pick"), ("Tip", "Ray"),
                ("Tile", "Pick"), ("Oval", "Pick"),
            )),
            ("split-wheel", "children", "present", 3, (
                ("Shape", ""), ("Ring", "Shape"), ("Pick", "Shape"), ("Dot", "Ring"),
                ("Ray", "Pick"), ("Loop", "Ring"), ("Line", "Pick"), ("Arc", "Pick"),
            )),
            ("dense-crown", "children", "absent", 2, (
                ("Grid", ""), ("Pick", "Grid"), ("Tile", "Pick"), ("Kite", "Tile"),
                ("Tip", "Tile"), ("Dot", "Tile"), ("Line", "Pick"), ("Dash", "Line"),
                ("Ray", "Line"),
            )),
            ("terminal-leaf", "children", "absent", 0, (
                ("Shape", ""), ("Oval", "Shape"), ("Pick", "Oval"), ("Ring", "Oval"),
                ("Loop", "Ring"), ("Arc", "Oval"), ("Bow", "Oval"),
            )),
            ("lost-trunk", "children", "unknown", None, (
                ("Arc", "Curve"), ("Bow", "Arc"), ("Pick", "Bow"),
                ("Dot", "Pick"), ("Ray", "Pick"), ("Tip", "Pick"), ("Line", "Ray"),
            )),
        ),
    }
