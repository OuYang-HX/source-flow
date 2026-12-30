"""Independent coordinate call graphs. Generated programs are opaque text."""
import hashlib
import json
from pathlib import Path

DEST = Path(__file__).parent / "results/graph_cases/registration.json"
EXT = dict(zip(("Java", "JavaScript", "TypeScript", "TSX", "ArkTS",
                "Python", "Go", "C", "C++", "Rust"),
               ("java", "js", "ts", "tsx", "ets", "py", "go", "c", "cpp", "rs")))
# Every row lists outgoing calls in lexical order. Arguments use column
# indices, with None denoting a freshly written literal at that call site.
F, S, L, R = (0, 1), (1, 0), (None, 1), (0, None)
# Outgoing rows, functions with local copies, requested root and sink slots.
CASES = (
    ((((1,F),), ((2,F),(3,S)), ((4,F),), ((4,F),), ((5,S),)), (), 0, 0),
    ((((1,S),(2,F)), ((4,F),), ((3,S),), ((4,S),), ((5,F),)), (4,), 1, 1),
    ((((1,S),), ((2,S),(3,S)), ((3,S),), ((4,S),), ((5,S),)), (1,3), 0, 1),
    ((((1,F),(1,S)), ((2,F),(2,F)), ((3,S),), ((4,F),(4,S))), (2,), 1, 0),
    ((((1,F),(2,S)), ((3,F),), ((3,S),), ((4,L),(4,S)), ((5,F),(5,R))), (3,), 0, 0),
    ((((1,S),(2,F)), ((3,S),), ((3,F),), ((4,F),(5,S)), ((6,S),), ((6,S),)), (1,3,5), 1, 1),
    ((((1,F),), ((2,F),), ((3,F),), ((4,F),)), (), 0, 0),
)
NAMES = ("sketch", "arc", "tile", "line", "loopMark", "dot", "paint")


def routes(rows, start_slot, end_slot, params, calls, literals):
    """Walk call occurrences backwards, retaining the first constant site."""
    result = []

    def visit(target, column, path, stop):
        if target == 0:
            if stop is None:
                origin = params[0, column]
                kind = "entry" if column == start_slot else "other"
            else:
                origin = stop
                kind = "literal"
            result.append(dict(calls=path, origin=origin, relation=kind))
            return
        for parent in range(target):
            for index, (child, mapping) in enumerate(rows[parent]):
                if child != target:
                    continue
                site = parent, index
                prev, frozen_site = column, stop
                if stop is None:
                    prev = mapping[column]
                    if prev is None:
                        frozen_site = literals[parent, index, column]
                visit(parent, prev, path + [calls[site]], frozen_site)

    visit(len(rows), end_slot, [], None)
    return result


def build(language, number, spec):
    rows, copies, root, sink = spec
    guard = number == len(CASES)
    ext = EXT[language]
    names = NAMES[:len(rows)] + ("paint",)
    py = ext == "py"
    typed = ext in ("ts", "tsx", "ets")
    prefix = {"go": "func ", "rs": "fn ", "py": "def ", "java": "static void ",
              "c": "void ", "cpp": "void "}.get(ext, "function ")
    before = "int " if ext in ("java", "c", "cpp") else ""
    after = ": number" if typed else {"go": " int", "rs": ": i32"}.get(ext, "")
    local = {"go": "var ", "rs": "let ", "js": "const "}.get(ext, "const " if typed else before)
    end = "\n" if ext in ("go", "py") else ";\n"
    pad = "    " if ext == "java" else ""
    indent = pad + "    "
    buf = bytearray()
    params, calls, literals = {}, {}, {}

    def emit(piece):
        start = len(buf)
        buf.extend(piece.encode("utf-8"))
        return dict(start=start, end=len(buf))

    emit(("#" if py else "//") + " 坐标\n")
    emit({"go": "package drawing\n\n", "java": "class Drawing {\n"}.get(ext, ""))
    for i in reversed(range(len(names))):
        emit(pad + prefix + names[i] + "(")
        for j, token in enumerate(("x", "y")):
            emit((", " if j else "") + before)
            params[i, j] = emit(token)
            emit(after)
        emit("):\n" if py else ("): void {\n" if typed else ") {\n"))
        if py and i == len(rows):
            emit(indent + "pass\n")
        args = ("x", "y")
        if i in copies:
            args = ("u", "v")
            for dest, src in zip(args, ("x", "y")):
                emit(indent + local + dest + after + " = " + src + end)
        if i < len(rows):
            for k, (child, mapping) in enumerate(rows[i]):
                emit(indent)
                start = len(buf)
                emit(names[child] + "(")
                for slot, value in enumerate(mapping):
                    if slot:
                        emit(", ")
                    if value is None:
                        literals[i, k, slot] = emit("7")
                    elif guard and i == 2 and slot == 0:
                        emit("x + y")
                    else:
                        emit(args[value])
                emit(")")
                calls[i, k] = dict(start=start, end=len(buf))
                emit(end)
        emit("\n" if py else pad + "}\n\n")
    if ext == "java":
        emit("}\n")
    case = dict(id=f"draw-{ext}-{number:02}", language=language, file="Drawing." + ext,
                source=buf.decode("utf-8"), entry=params[0, root], receiver=params[len(rows), sink],
                group="guard" if guard else "score")
    if not guard:
        case["routes"] = routes(rows, root, sink, params, calls, literals)
    return case


def fixtures():
    return [build(lang, n, spec) for lang in EXT for n, spec in enumerate(CASES, 1)]


def frozen():
    return json.loads(DEST.read_bytes())


def encoded():
    return (json.dumps(fixtures(), ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


if __name__ == "__main__":
    payload = encoded()
    if not DEST.exists():
        with DEST.open("xb") as output:
            output.write(payload)
    if DEST.read_bytes() != payload:
        raise SystemExit("Existing registration differs")
    print(len(frozen()), hashlib.sha256(payload).hexdigest())
