"""Inert drawing graphs. The star selects one call before rendering."""

from .helper_local_cases import _EXTENSIONS, _header


# Each body lists callees in statement order. Definitions precede uses.
_GRAPHS = {
    ("entry", "calibration"): (
        ("first-stroke", "present", dict(shade="", tick="*shade", peer="")),
        ("tile-inset", "present", dict(shade="", inset="*shade", tile="inset",
                                      tick="tile", peer="shade")),
        ("unused-rim", "absent", dict(shade="", rim="*shade", tick="", peer="")),
        ("peer-border", "absent", dict(shade="", border="*shade", tick="shade", peer="border")),
        ("open-tint", "unknown", dict(tick="*shade", peer="")),
        ("loose-dot", "unknown", dict(shade="", dot="*shade", peer="")),
    ),
    ("entry", "heldout"): (
        ("layer-stack", "present", dict(shade="", ink="*shade", line="ink", layer="line",
                                       tick="layer", peer="line")),
        ("paired-arcs", "present", dict(shade="", arc="shade *shade", inner="arc",
                                       outer="arc", tick="inner outer", peer="outer")),
        ("detached-panel", "absent", dict(shade="", rim="*shade", panel="rim",
                                         tile="shade", tick="tile", peer="tile")),
        ("second-brush", "absent", dict(shade="", brush="shade", tick="brush shade",
                                       peer="brush *shade")),
        ("open-patch", "unknown", dict(patch="*shade", grid="patch", tick="grid", peer="patch")),
        ("loose-band", "unknown", dict(shade="", band="*shade", stripe="band", peer="stripe")),
    ),
    ("shared-target", "calibration"): (
        ("two-strokes", "present", dict(shade="", tick="*shade", peer="shade")),
        ("one-wash", "present", dict(shade="", wash="*shade", tick="wash", peer="wash")),
        ("other-tone", "absent", dict(shade="", tone="", tick="*shade", peer="tone")),
        ("idle-frame", "absent", dict(shade="", frame="*shade", tick="shade", peer="shade")),
        ("open-wash", "unknown", dict(wash="*shade", tick="wash", peer="wash")),
        ("loose-swatch", "unknown", dict(shade="", swatch="*shade", peer="shade")),
    ),
    ("shared-target", "heldout"): (
        ("nested-edges", "present", dict(shade="", edge="*shade", rim="edge", panel="rim",
                                        tile="shade", grid="tile", tick="panel", peer="grid")),
        ("merged-layers", "present", dict(shade="", layer="*shade shade", arc="layer",
                                         ring="layer", scene="ring", tick="arc", peer="scene")),
        ("common-outline", "absent", dict(shade="", outline="", fill="outline *shade",
                                         frame="outline", tick="fill", peer="frame")),
        ("extra-stripe", "absent", dict(shade="", band="shade", stripe="*shade",
                                       grid="band", tick="grid", peer="grid stripe")),
        ("open-layer", "unknown", dict(layer="*shade", tile="layer", rim="layer",
                                      tick="tile", peer="rim")),
        ("loose-grid", "unknown", dict(shade="", cell="*shade", grid="cell",
                                      brush="shade", peer="brush grid")),
    ),
}


def _render(lang, graph):
    py = lang == "python"
    prefix = "    " if lang == "java" else ""
    indent = prefix + "    "
    suffix = "" if lang in {"python", "go"} else ";"
    lines = [("#" if py else "//") + f" 绘图 {lang}"]
    if lang == "go":
        lines.append("package sketch")
    if lang == "java":
        lines.append("class Sketch {")
    span = None
    for name, body in graph.items():
        lines.append(prefix + _header(lang, name, "v", False))
        if py and not body:
            lines.append(indent + "pass")
        for token in body.split():
            call = token.removeprefix("*") + "(v)"
            if token.startswith("*"):
                if span is not None:
                    raise ValueError("multiple selected calls")
                start = len(("\n".join(lines) + "\n" + indent).encode())
                span = start, start + len(call.encode())
            lines.append(indent + call + suffix)
        if not py:
            lines.append(prefix + "}")
        lines.append("")
    if lang == "java":
        lines.append("}")
    if span is None:
        raise ValueError("missing selected call")
    return "\n".join(lines) + "\n", *span


def cases() -> list[dict]:
    rows = []
    for lang, ext in _EXTENSIONS.items():
        for (model, split), recipes in _GRAPHS.items():
            for family, expected, graph in recipes:
                source, start, end = _render(lang, graph)
                rows.append({
                    "id": f"{lang}-{model}-{split}-{family}", "file": f"Sketch.{ext}",
                    "language": lang, "source": source, "model": model, "split": split,
                    "family": family, "start": start, "end": end,
                    "group": "protection" if expected == "unknown" else "regular",
                    "expected": expected,
                })
    return rows
