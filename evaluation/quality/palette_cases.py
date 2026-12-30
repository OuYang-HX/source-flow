"""Deterministic paint classroom records. All rendered material stays inert."""
import hashlib
import json
from pathlib import Path

EXT = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
           arkts="ets", python="py", go="go", c="c", cpp="cpp", rust="rs")
# Capital letters create rows. Lower-case pairs bind destination to source.
# A digit is a slot, L is last, M is the marker and Z is zero.
PLANS = (
    "A ba b1=M b1", "A ba b1=Z b1", "A ba b1=b1 b0",
    "A ba aL=M bL", "A ba b0=Z a0", "A ba a1=Z b0=M b1",
    "A ba cb a0=M c0", "A ba cb b1=M c1", "A ba cb cL=Z aL",
    "A ba ca b0=M c1=b0 a1", "A ba a1=M cb c1=Z b1",
    "A a0=Z ba a0=M b0", "A ba bL=M bL=Z bL=M bL",
    "A ba b0=M b0=Z b0", "A ba b1=Z b1=M b1",
    "A B ca c0=b1 b1=Z c0", "A B cb a1=cL cL=M a1",
    "A B da b1=a0 bL=d1 bL", "A B ca b0=c0 c0=b1 b1=b0 c0",
    "A B ca db c1=d0 d0=M aL=c1 d0",
    "A B ca db dL=c0 c0=dL d1=c0 c0",
    "A B C da b1=dL c0=b1 dL=Z c0",
    "A B C db a0=c1 d1=a0 c1=d1 b1",
    "A B C dc d1=bL bL=a0 a0=d1 d1",
    "A ba b0=a1 b1=a0 b1", "A ba bL=M cb bL=Z dc cL=Z dL",
    "A ba ca da b0=M c1=b0 dL=c1 aL",
    "A B ca dc c0=b1 d1=c0 a0=d1 d1",
    "A ba a1=M cb c0=b1 db d1=c0 d1",
    "A B C da eb fc e0=d1 f1=e0 d1=f1 e0",
)


def plan(k):
    n = 2 + k % 7
    marker = 12 - k % 4
    ops = []

    def slot(token):
        return (token[0], n - 1 if token[1] == "L" else int(token[1]))

    for token in PLANS[k].split():
        if token.isupper():
            offset = ord(token) - ord("A")
            row = [(k + i + offset) % 8 for i in range(n)]
            row[0] = n - 1 if k % 2 == 0 else 0
            row[1] = marker if k % 3 else 1
            ops.append((token.lower(), tuple(row)))
        elif "=" in token:
            left, right = token.split("=")
            ops.append((slot(left), marker if right == "M" else
                        0 if right == "Z" else slot(right)))
        elif token[1].isalpha() and token[1] != "L":
            ops.append(tuple(token))
        else:
            read = slot(token)
    return marker, ops, read


def model(ops, read, mode):
    rows, birth = {}, {}
    for dst, src in ops:
        if isinstance(dst, tuple):
            name, i = dst
            rows[name][i] = src if isinstance(src, int) else rows[src[0]][src[1]]
        elif isinstance(src, str) and mode == "shared":
            rows[dst] = rows[src]
        else:
            rows[dst] = list(rows[src] if isinstance(src, str) else src)
            birth[id(rows[dst])] = rows[dst].copy()
    name, i = read
    row = rows[name]
    return dict(initial=birth[id(row)], final=row, index=i, value=row[i],
                aliases=[x for x in rows if rows[x] is row])


def render(lang, mode, ops, read, guard):
    typed = lang in ("typescript", "tsx", "arkts")
    c = lang in ("c", "cpp")
    head = {
        "java": "class Paint {\n    static int draw() {",
        "python": "def draw():", "go": "package paint\n\nfunc draw() int {",
        "rust": "fn draw() -> i32 {",
    }.get(lang, "int draw(void) {" if c else
          "function draw(): number {" if typed else "function draw() {")
    indent = "        " if lang == "java" else "    "
    suffix = "" if lang in ("go", "python") else ";"
    lines = [head]

    def expr(x):
        return f"{x[0]}[{x[1]}]" if isinstance(x, tuple) else str(x)

    for dst, src in ops:
        new = isinstance(src, tuple)
        if isinstance(dst, tuple):
            line = f"{expr(dst)} = {expr(src)}"
        else:
            rhs = src
            if new:
                items = ", ".join(map(str, src))
                prefix = {"java": "new int[]", "go": "[]int" if mode == "shared"
                          else f"[{len(src)}]int"}.get(lang, "")
                rhs = prefix + "{" + items + "}" if prefix or c else "[" + items + "]"
            lhs = {"java": "int[] " + dst, "go": dst, "python": dst,
                   "rust": "let mut " + dst}.get(lang,
                   (f"int {dst}[]" if new else f"int *{dst}") if c else
                   "let " + dst + (": number[]" if typed else ""))
            line = lhs + (" := " if lang == "go" else " = ") + rhs
        lines.append(indent + line + suffix)
    name, index = read
    if guard == 1:
        lines.append(indent + f"{name}[0 + 0] = 2" + suffix)
    if guard == 2:
        cond = {"python": "if True:", "go": "if true {", "rust": "if true {"}.get(
            lang, "if (1 == 1) {" if c else "if (true) {")
        lines.extend([indent + cond, indent + "    " + name + "[0] = 3" + suffix])
        if lang != "python":
            lines.append(indent + "}")
    target = f"{name}[{index} + 0]" if guard == 3 else expr(read)
    before = "\n".join(lines) + "\n" + indent + "return "
    tail = {"python": "\n", "java": "\n    }\n}\n"}.get(lang, "\n}\n")
    return (before + target + suffix + tail, len(before.encode()),
            len((before + target).encode()))


def frozen():
    cases = []
    for lang, ext in EXT.items():
        for mode in (("shared", "value") if lang == "go" else
                     ("value",) if lang == "rust" else ("shared",)):
            for j in range(len(PLANS) + 3):
                guard = max(0, j - len(PLANS) + 1)
                marker, ops, read = plan(j % len(PLANS))
                source, start, end = render(lang, mode, ops, read, guard)
                key = f"paint-{lang}-{mode}-{j:02d}"
                cases.append(dict(id=key, language=lang, file=f"{key}.{ext}",
                                  source=source, start=start, end=end,
                                  group="protection" if guard else "regular",
                                  mode=mode, marker=marker,
                                  truth=None if guard else model(ops, read, mode)))
    return cases


def registration():
    def digest(data):
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                         ensure_ascii=False).encode()).hexdigest()
    cases = frozen()
    return dict(count=len(cases),
                generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                inputs_sha256=digest([{k: v for k, v in case.items() if k != "truth"}
                                      for case in cases]),
                labels_sha256=digest([{k: case[k] for k in ("id", "truth")} for case in cases]))
