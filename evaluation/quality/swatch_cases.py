"""Deterministic Java source fixtures. No Java parser or runtime required."""
from collections import Counter
import hashlib
import json
from pathlib import Path


def _unit(pkg, name, source, token):
    data = source.encode()
    offset = data.index(token.encode())
    return dict(file=pkg.replace(".", "/") + "/" + name + ".java",
                source=source, start=offset, end=offset + len(token.encode()))


def _class(pkg, name, body, base=""):
    head = "package " + pkg + ";\n\npublic class "
    extends = " extends " + base if base else ""
    return _unit(pkg, name, head + name + extends + " {\n" + body + "}\n", name)


def _truth(arity, recipe, variant, level, bright):
    rows = []
    for bits in range(1 << arity):
        first, second = bits & 1, (bits >> 1) & 1
        # Each recipe encodes one of four possible positions on a scale.
        position = (0, first, 1-first, first + 2*second,
                    2*first + second, first ^ second,
                    first * second, max(first, second))[recipe]
        target = (variant + recipe) % (4 if recipe in (3, 4) else 2)
        success = (position == target) if recipe != 0 else (level % 2 == variant % 2)
        if recipe in (2, 5, 7):
            success = success == bright
        rows.append(["passed" if success else "stopped", 1, not success])
    return dict(enabled=rows, disabled=[["skipped", 1, False] for _ in rows])


def _case(index):
    regular = index < 72
    recipe, variant = divmod(index, 9)
    fault = None
    if not regular:
        variant = index - 72
        recipe = (variant + 1) % 8
        fault = ("mutable", "private", "instance", "computed", "incomplete",
                 "incomplete")[variant % 6]
    suffix = f"{index + 1:02d}"
    pkg = "studio.tiles.set" + suffix
    scope, depth = divmod(variant % 9, 3)
    palette = pkg if scope == 0 else "studio.inks.set" + suffix
    name = ("Pigment", "Palette", "Tone", "Glaze")[index % 4] + suffix
    imports = "" if not scope else "import " + palette + "." + (name if scope == 1 else "*") + ";\n"
    seed = 3 + (index * 7) % 17
    delta = 1 + index % 5
    level = 2 * seed + delta
    bright = level > 21
    constant = "public static final "
    fields = f"    {constant}int BASE = {seed};\n"
    modifiers = {"mutable": "public static ", "private": "private static final ",
                 "instance": "public final "}.get(fault, constant)
    expr = ("BASE + BASE + %d", "(BASE * 3) - BASE + %d",
            "%d + BASE * 2")[index % 3] % delta
    if fault == "computed":
        expr = "blend()"
    fields += f"    {modifiers}int LEVEL = {expr};\n"
    if regular:
        fields += f"    {constant}boolean BRIGHT = LEVEL > 21;\n"
    if fault == "computed" or index % 4 == 0:
        fields += f"    static int blend() {{ int x = BASE * 2; return x + {delta}; }}\n"
    if index % 4 == 1:
        fields += "    public static int samples = 0;\n"
    if index % 4 == 2:
        fields += "    private Object brush = new Object();\n"
    provider = _class(palette, name, fields)
    chain = [n + suffix for n in ("Canvas", "Surface")][:depth]
    if fault == "incomplete":
        chain.append("Panel" + suffix)
    parents = [_class(pkg, n, "    void clear() {}\n" if j == 0 else "",
                      chain[j+1] if j+1 < len(chain) else "")
               for j, n in enumerate(chain[:depth])]
    args = ("", "boolean warm", "boolean warm, boolean matte")
    arity = (0, 1, 1, 2, 2, 2, 2, 2)[recipe]
    steps = ("", "if (warm) shade = 1;", "if (!warm) shade = 1;",
             "if (warm) shade = 1;\n        if (matte) shade = shade + 2;",
             "if (matte) shade = 1;\n        if (warm) shade = shade + 2;",
             "if (warm != matte) shade = 1;",
             "if (warm && matte) shade = 1;",
             "if (warm || matte) shade = 1;")[recipe]
    body = "        int shade = 0;\n        " + steps + "\n" if steps else ""
    target = (recipe + variant) % (4 if recipe in (3, 4) else 2)
    ref = name + ".LEVEL"
    condition = (f"{ref} % 2 == {variant % 2}", f"{ref} + shade == {level + target}",
                 f"shade == {ref} - {level - target}", f"{ref} - shade == {level - target}",
                 f"shade + {level - target} == {ref}", f"{ref} + 2 * shade == {level + 2*target}",
                 f"{ref} == {level + target} - shade", f"2 * {ref} + shade == {2*level + target}")[recipe]
    if regular and recipe in (2, 5, 7):
        condition = f"({condition}) == {name}.BRIGHT"
    assertion = "assert " + condition + ";"
    entry = "Swatch" + suffix
    extends = " extends " + chain[0] if chain else ""
    source = (f"package {pkg};\n{imports}\n// 色块 {suffix}\nclass {entry}{extends} {{\n"
              f"    void check({args[arity]}) {{\n{body}        {assertion}\n    }}\n}}\n")
    return dict(id="swatch-" + suffix, language="java", **_unit(pkg, entry, source, assertion),
                family=fault or ("parity", "offset", "inverse", "pair", "reverse",
                                 "contrast", "mix", "union")[recipe],
                group="regular" if regular else "protection",
                truth=_truth(arity, recipe, variant, level, bright) if regular else None,
                providers=[provider], parents=parents)


def frozen():
    return [_case(i) for i in range(84)]


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def registration():
    cases = frozen()
    counts = Counter(c["group"] for c in cases)
    if counts != {"regular": 72, "protection": 12}:
        raise ValueError("case denominator")
    for key in ("id", "file", "source"):
        if len({c[key] for c in cases}) != len(cases):
            raise ValueError("duplicate " + key)
    inputs = [{k: v for k, v in c.items() if k != "truth"} for c in cases]
    labels = [dict(id=c["id"], truth=c["truth"]) for c in cases]
    return dict(counts=dict(counts), total=len(cases),
                generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                inputs_sha256=_digest(inputs), truth_sha256=_digest(labels))


if __name__ == "__main__":
    path = Path(__file__).parent / "results/swatch_cases/registration.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(registration(), sort_keys=True, indent=2) + "\n", encoding="utf-8")
