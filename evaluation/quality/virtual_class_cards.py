"""Hand-labelled geometry class declarations. Missing ancestors are intentional."""


def cards():
    return {
        "calibration": (
            ("point-child", "parentDestructor", "present",
             "class Pick {};\n"
             "class Point : public Pick {};"),
            ("ray-child", "parentDestructor", "present",
             "class Pick { public: ~Pick() {} };\n"
             "struct Ray : Pick {};"),
            ("lone-center", "parentDestructor", "absent",
             "class Pick { public: void center() {} };\n"
             "class Circle {};"),
            ("virtual-edge", "parentDestructor", "absent",
             "class Pick { public: virtual ~Pick() {} };\n"
             "class Edge : public Pick {};"),
            ("missing-plane", "parentDestructor", "unknown",
             "class Pick : public Plane {};\n"
             "struct Segment : Pick {};"),

            ("draw-arc", "virtualDestructor", "present",
             "class Pick { public: virtual void arc() {} };"),
            ("abstract-line", "virtualDestructor", "present",
             "class Pick { public: virtual void line() = 0; ~Pick() {} };"),
            ("plain-vertex", "virtualDestructor", "absent",
             "class Pick { public: void vertex() {} };"),
            ("virtual-radius", "virtualDestructor", "absent",
             "class Pick { public: virtual void radius() {} virtual ~Pick() {} };"),
            ("missing-grid", "virtualDestructor", "unknown",
             "class Pick : public Grid { public: virtual void align() {} };"),

            ("axis-pair", "concreteBases", "present",
             "struct Horizontal {};\n"
             "struct Vertical {};\n"
             "class Pick : public Horizontal, public Vertical {};"),
            ("solid-pair", "concreteBases", "present",
             "class Cube { public: virtual void face() {} };\n"
             "class Sphere {};\n"
             "class Pick : public Cube, public Sphere {};"),
            ("single-side", "concreteBases", "absent",
             "struct Side {};\n"
             "class Pick : public Side {};"),
            # Implementing trace in Pick does not make Curve concrete.
            ("abstract-curve", "concreteBases", "absent",
             "struct Curve { virtual void trace() = 0; };\n"
             "struct Line {};\n"
             "class Pick : public Curve, public Line { public: void trace() override {} };"),
            ("missing-angle", "concreteBases", "unknown",
             "struct Corner {};\n"
             "class Pick : public Corner, public Angle {};"),
        ),
        "heldout": (
            ("derived-ring", "parentDestructor", "present",
             "struct Loop { virtual void close() = 0; };\n"
             "class Pick : public Loop { public: void close() override {} };\n"
             "struct Ring : Pick {};"),
            # A virtual destructor declared in a child cannot affect its parent.
            ("paired-faces", "parentDestructor", "present",
             "struct Surface {};\n"
             "class Pick : public Surface {};\n"
             "struct Triangle : Pick { virtual ~Triangle() {} };\n"
             "struct Square : Pick {};"),
            ("inherited-shell", "parentDestructor", "absent",
             "struct Solid { virtual ~Solid() {} };\n"
             "struct Shell : Solid {};\n"
             "class Pick : public Shell {};\n"
             "class Cone : public Pick {};"),
            ("sibling-disks", "parentDestructor", "absent",
             "struct Disk {};\n"
             "class Pick : public Disk { public: ~Pick() {} };\n"
             "struct Sector : Disk {};"),
            ("unseen-shape", "parentDestructor", "unknown",
             "struct Polygon : Shape {};\n"
             "class Pick : public Polygon {};\n"
             "struct Hexagon : Pick {};"),

            ("inherited-tangent", "virtualDestructor", "present",
             "struct Path { virtual void tangent() {} };\n"
             "class Spline : public Path {};\n"
             "class Pick : public Spline {};"),
            ("implicit-override", "virtualDestructor", "present",
             "struct Outline { virtual void stroke() = 0; };\n"
             "class Pick : public Outline { public: void stroke() {} };"),
            # The inherited virtual destructor stays virtual without a repeated keyword.
            ("inherited-frame", "virtualDestructor", "absent",
             "struct Frame { virtual ~Frame() {} };\n"
             "struct Scale { virtual void resize() {} };\n"
             "class Pick : public Frame, public Scale { public: ~Pick() {} };"),
            ("hidden-method", "virtualDestructor", "absent",
             "struct Axis { void shift() {} };\n"
             "class Pick : public Axis { public: void shift() {} };\n"
             "struct Vector : Pick { virtual void rotate() {} };"),
            ("unseen-origin", "virtualDestructor", "unknown",
             "struct Polar : Origin { virtual void turn() {} };\n"
             "class Pick : public Polar { public: void turn() override {} };"),

            ("completed-plane", "concreteBases", "present",
             "struct Patch { virtual void fill() = 0; };\n"
             "struct Plane : Patch { void fill() override {} };\n"
             "struct Normal {};\n"
             "class Pick : public Plane, public Normal {};"),
            ("three-guides", "concreteBases", "present",
             "struct Guide { virtual void guide() = 0; };\n"
             "struct Anchor {};\n"
             "struct Pivot {};\n"
             "class Pick : public Guide, public Anchor, public Pivot {};"),
            # Ribbon still inherits a pure member, so only Border is concrete.
            ("unfinished-ribbon", "concreteBases", "absent",
             "struct Band { virtual void bend() = 0; };\n"
             "struct Ribbon : Band {};\n"
             "struct Border {};\n"
             "class Pick : public Ribbon, public Border {};"),
            ("indirect-pair", "concreteBases", "absent",
             "struct Width {};\n"
             "struct Height {};\n"
             "struct Rectangle : Width, Height {};\n"
             "class Pick : public Rectangle {};"),
            ("unseen-contour", "concreteBases", "unknown",
             "struct Oval : Contour {};\n"
             "struct Focus {};\n"
             "class Pick : public Oval, public Focus {};"),
        ),
    }
