"""Hand-labelled, inert C++ geometry declarations.

The exercise concerns a complete, non-final polymorphic class. Private
destruction, protected virtual destruction and public nonvirtual destruction
are the three selected cases. A virtual base destructor makes a derived
destructor virtual even when the derived declaration omits the keyword.

Forward selections refer only to a later definition in the same scope.
The line break after struct keeps the forward selection unique. Dependent
bases are interpreted only for a single evidenced concrete argument. Missing
declarations and conflicting or absent template evidence remain unknown.
"""


def _definition(title, expected, selection, prefix="", suffix=""):
    return title, expected, selection, prefix + selection + ";\n" + suffix


_CALIBRATION = (
    _definition(
        "global-outline", "present",
        "struct Pick : Shape { public: ~Pick() {} }",
        "struct Shape { virtual void outline() {} };\nnamespace Plane {\n",
        "}\n",
    ),
    _definition(
        "local-arc", "present",
        "struct Pick : Arc { protected: ~Pick() {} }",
        "namespace Compass {\nstruct Arc { virtual ~Arc() {} };\n",
        "}\n",
    ),
    _definition(
        "triangle-instance", "present",
        "struct Pick : T { public: ~Pick() {} }",
        "struct Triangle { virtual void trace() {} };\ntemplate<typename T> ",
        "Pick<Triangle> item;\n",
    ),
    (
        "forward-circle", "absent", "struct Pick",
        "namespace Rings {\nstruct Pick;\nstruct Circle { virtual ~Circle() {} };\n"
        "struct\nPick : Circle { public: ~Pick() {} };\n}\n",
    ),
    _definition(
        "plain-segment", "absent",
        "struct Pick : Segment { public: ~Pick() {} }",
        "namespace Lines {\nstruct Segment { void bisect() {} };\n",
        "}\n",
    ),
    _definition(
        "protected-angle", "absent",
        "struct Pick : Angle { protected: ~Pick() {} }",
        "struct Angle { virtual void rotate() {} };\nnamespace Corners {\n",
        "}\n",
    ),
    (
        "missing-contour", "unknown", "struct Pick",
        "namespace Contours {\nstruct Pick;\nstruct Curve { virtual void bend() {} };\n}\n",
    ),
    _definition(
        "unbound-polygon", "unknown",
        "struct Pick : T { public: ~Pick() {} }",
        "struct Polygon { virtual void scale() {} };\ntemplate<typename T> ",
    ),
    _definition(
        "divergent-curves", "unknown",
        "struct Pick : T { public: ~Pick() {} }",
        "struct Oval { virtual void trace() {} };\nstruct Ellipse { virtual ~Ellipse() {} };\n"
        "template<typename T> ",
        "Pick<Oval> oval;\nPick<Ellipse> ellipse;\n",
    ),
)


_HELDOUT = (
    (
        "forward-prism", "present", "struct Pick",
        "struct Prism { virtual ~Prism() {} };\nnamespace Solids {\nstruct Pick;\n"
        "struct\nPick : Prism { private: ~Pick() {} };\n}\n",
    ),
    _definition(
        "axis-alias", "present",
        "struct Pick : T { void shift() {} }",
        "struct Axis { virtual void project() {} };\ntemplate<typename T> ",
        "using A = Pick<Axis>;\nA item;\n",
    ),
    _definition(
        "local-sector", "present",
        "struct Pick : Sector { protected: virtual ~Pick() {} }",
        "namespace Disks {\nstruct Sector { void divide() {} };\n",
        "}\n",
    ),
    _definition(
        "cone-alias", "absent",
        "struct Pick : T { public: ~Pick() {} }",
        "struct Cone { virtual ~Cone() {} };\ntemplate<typename T> ",
        "using A = Pick<Cone>;\nA item;\n",
    ),
    (
        "forward-radius", "absent", "struct Pick",
        "namespace Radial {\nstruct Radius { virtual void extend() {} };\nstruct Pick;\n"
        "struct\nPick : Radius { protected: ~Pick() {} };\n}\n",
    ),
    _definition(
        "inherited-sphere", "absent",
        "struct Pick : Sphere { void spin() {} }",
        "struct Sphere { virtual ~Sphere() {} };\nnamespace Globes {\n",
        "}\n",
    ),
    _definition(
        "missing-chord", "unknown",
        "struct Pick : Chord { public: ~Pick() {} }",
        "namespace Arcs {\nstruct Chord;\n",
        "}\n",
    ),
    _definition(
        "unbound-solid", "unknown",
        "struct Pick : T { void turn() {} }",
        "struct Cube { virtual ~Cube() {} };\ntemplate<typename T> ",
    ),
    _definition(
        "divergent-axes", "unknown",
        "struct Pick : T { void reflect() {} }",
        "struct Ray { virtual void extend() {} };\nstruct Line { void slide() {} };\n"
        "template<typename T> ",
        "using A = Pick<Ray>;\nusing B = Pick<Line>;\nA ray;\nB line;\n",
    ),
)


def cards():
    return {"calibration": _CALIBRATION, "heldout": _HELDOUT}
