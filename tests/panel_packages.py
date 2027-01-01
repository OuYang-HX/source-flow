"""Hand-labelled Java package graphs for classroom drawing panels."""


def cases():
    rows = []
    base = {"art/PanelBase.java": "package art;\npublic class PanelBase {}\n"}
    imported = "package studio;\nimport art.PanelBase;\n"
    studio = "package studio;\n"
    layer = {
        **base,
        "paper/Layer.java": "package paper;\nimport art.PanelBase;\n"
                            "public class Layer extends PanelBase {}\n",
    }
    shadow = {**base, "studio/PanelBase.java": "package studio;\nclass PanelBase {}\n"}
    cycle = {
        **base,
        "studio/Arc.java": "package studio;\nclass Arc extends Bow {}\n",
        "studio/Bow.java": "package studio;\nclass Bow extends Arc {}\n",
    }

    def add(title, model, expected, files, header, selected, path="studio/Sketch.java"):
        sources = {**files, path: header + selected + "\n"}
        contract = dict(model=model, base="art.PanelBase")
        rows.append((title, sources, path, selected, contract, expected))

    add("imported-panel", "ancestry", "absent", base, imported,
        "public class Sketch extends PanelBase {}")
    add("layer-import", "ancestry", "absent", layer, studio,
        "public class Sketch extends paper.Layer {}")
    add("local-namesake", "ancestry", "present", shadow, studio,
        "class Sketch extends PanelBase {}")
    add("qualified-panel", "ancestry", "absent", shadow, studio,
        "class Sketch extends art.PanelBase {}")
    add("plain-root", "ancestry", "present", base, studio,
        "public class Sketch {}")
    add("other-root", "ancestry", "present",
        {**base, "paper/Sheet.java": "package paper;\npublic class Sheet {}\n"},
        studio + "import paper.Sheet;\n", "class Sketch extends Sheet {}")
    add("hidden-layer", "ancestry", "unknown",
        {**base, "paper/Layer.java": "package paper;\nclass Layer extends art.PanelBase {}\n"},
        studio, "class Sketch extends paper.Layer {}")
    add("missing-layer", "ancestry", "unknown", base, studio + "import paper.Layer;\n",
        "public class Sketch extends Layer {}")
    add("duplicate-layer", "ancestry", "unknown",
        {**base, "studio/Layer.java": "package studio;\nclass Layer {}\n",
         "studio/Extra.java": "package studio;\nclass Layer extends art.PanelBase {}\n"},
        studio, "class Sketch extends Layer {}")
    add("cyclic-curve", "ancestry", "unknown", cycle, studio,
        "class Sketch extends Arc {}")
    add("wildcard-panels", "ancestry", "unknown",
        {**base, "paper/PanelBase.java": "package paper;\npublic class PanelBase {}\n"},
        studio + "import art.*;\nimport paper.*;\n", "class Sketch extends PanelBase {}")

    add("visible-stroke", "privateFields", "present", layer,
        studio + "import paper.Layer;\n",
        "public class Sketch extends Layer { private int width; int stroke; }")
    add("private-ink", "privateFields", "absent", base, imported,
        "class Sketch extends PanelBase { private int ink; private int shade; }")
    # Only fields declared by Sketch count.
    add("inherited-rim", "privateFields", "absent",
        {"art/PanelBase.java": "package art;\npublic class PanelBase { public int rim; }\n"},
        "package art;\n", "class Sketch extends PanelBase {}", "art/Sketch.java")
    add("other-panel-ink", "privateFields", "unknown", shadow, studio,
        "class Sketch extends PanelBase { public int ink; }")
    add("missing-parent-ink", "privateFields", "unknown", base, studio,
        "class Sketch extends paper.Canvas { private int ink; }")
    return rows
