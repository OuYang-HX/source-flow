"""Fixed drawing classroom exercises. Bounds are mathematical data, never parsed code."""
from hashlib import sha256
import json
from pathlib import Path

LANGUAGES = dict(c="c", cpp="cpp", java="java", javascript="js",
                 typescript="ts", tsx="tsx", arkts="ets", go="go",
                 python="py", rust="rs")
# Bounds in outer-to-inner order, manually assigned degree, budget, derivation.
# + indicates inclusive upper endpoint. n stands for nonnegative width.
SHAPES = (
    ("0", 0, 0, "No entries."),
    ("3", 0, 1, "Three entries."),
    ("n", 1, 0, "Exactly n entries."),
    ("+n", 1, 1, "Exactly n+1 entries."),
    ("n 0", 1, 1, "Only the n outer entries survive."),
    ("0 n n", 0, 0, "The first bound prevents every entry."),
    ("2 +a n", 1, 2, "The first two levels yield three pairs, each with n children."),
    ("n a", 2, 1, "Strictly descending pairs contribute choose(n,2)."),
    ("+n +a", 2, 2, "Weakly descending pairs contribute choose(n+2,2)."),
    ("n n 2", 2, 1, "Two independent n axes, doubled at the last level."),
    ("n 1 b n", 1, 0, "b is always zero, so only the first two levels contribute."),
    ("n 2 +a b", 2, 2, "The a,c triangle is repeated twice and b=1 allows one child."),
    ("n a b", 3, 2, "Descending triples contribute choose(n,3)."),
    ("n a +a", 3, 3, "Two siblings give a(a+1) pairs per outer index."),
    ("+n 2 n a", 3, 3, "An independent n axis multiplies the a,d triangle twice."),
    ("n n a b", 4, 3, "Independent a,c and b,d triangles multiply."),
    ("n +a 0 n n", 2, 3, "The weak triangle remains when the third level vanishes."),
    ("2 +a +b c 3", 0, 0, "All axes are bounded by fixed constants."),
    ("n n +b 2 a", 4, 2, "Two independent triangles with a constant factor of two."),
    ("n a b c d", 5, 3, "Descending five-tuples contribute choose(n,5)."),
    ("n 1 +b a 2 +d", 3, 2, "The a,d,f chain has three growing axes, all others fixed."),
    ("n a b c d e", 6, 3, "Descending six-tuples contribute choose(n,6)."),
    ("+n +a +a b c +a", 6, 0, "For large a the branches give quadratic, quadratic and linear factors before summing over a."),
    ("n n a b +c +d", 6, 1, "Two independent three-axis chains multiply."),
)


def _total(bounds, n, indices=()):
    if len(indices) == len(bounds):
        return 0
    endpoint = bounds[len(indices)]
    key = endpoint.removeprefix("+")
    limit = n if key == "n" else int(key) if key.isdigit() else indices[ord(key)-97]
    return sum(1 + _total(bounds, n, indices + (i,))
               for i in range(limit + endpoint.startswith("+")))


def _render(language, bounds, name):
    typed = language in ("typescript", "tsx", "arkts")
    js = typed or language == "javascript"
    py = language == "python"
    header = {
        "java": f"class Board{name} {{\n    void {name}(int width) {{",
        "python": f"def {name}(width):",
        "go": f"package drawing\n\nfunc {name}(width int) {{",
        "rust": f"fn {name}(width: i32) {{",
    }.get(language, f"function {name}(width: number): void {{" if typed else
          f"function {name}(width) {{" if js else f"void {name}(int width) {{")
    prefix = header + "\n" + ("        " if language == "java" else "    ")
    body = "pass" if py else ""
    for i in reversed(range(len(bounds))):
        var = chr(97+i)
        key = bounds[i].removeprefix("+")
        value = "width" if key == "n" else key
        inclusive = bounds[i].startswith("+")
        test = var + ("<=" if inclusive else "<") + value
        if py:
            expression = value + ("+1" if inclusive else "")
            body = f"for {var} in range({expression}):\n" + " "*(4*i+8) + body
        elif language == "rust":
            body = f"for {var} in 0..{'=' if inclusive else ''}{value} {{" + body + "}"
        elif language == "go":
            body = f"for {var}:=0;{test};{var}++{{" + body + "}"
        else:
            decl = "let" if js else "int"
            body = f"for({decl} {var}=0;{test};{var}++){{" + body + "}"
    suffix = "\n" if py else "\n    }\n}\n" if language == "java" else "\n}\n"
    return prefix + body + suffix, len(prefix.encode()), len((prefix+body).encode())


def frozen() -> list[dict]:
    rows = []
    for i, (shape, degree, budget, _) in enumerate(SHAPES, 1):
        bounds = shape.split()
        totals = [_total(bounds, n) for n in range(8)]
        for language, extension in LANGUAGES.items():
            name = f"draw{i:02d}"
            source, start, end = _render(language, bounds, name)
            rows.append(dict(id=f"{name}-{language}", language=language,
                             file=f"{name}.{extension}", source=source, start=start,
                             end=end, degree=degree, maxDegree=budget, totals=totals.copy()))
    return rows


def _digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False).encode()).hexdigest()


def registration():
    rows = frozen()
    return dict(version=1, count=len(rows), languages=LANGUAGES.copy(),
                shapes=[dict(bounds=s, degree=d, maxDegree=b, proof=p)
                        for s, d, b, p in SHAPES],
                generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
                inputsSHA256=_digest([{k:v for k,v in row.items() if k not in ("degree","totals")}
                                      for row in rows]),
                labelsSHA256=_digest([{k:row[k] for k in ("id","degree","totals")}
                                      for row in rows]))
