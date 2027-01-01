"""Render one drawing call with a variable number of trailing positions."""


def render(ext, bindings, count, tail):
    header, declaration, assign = {
        "c": ("void page(int x, int y) {", "int ", " = "),
        "cpp": ("void page(int x, int y) {", "int ", " = "),
        "java": ("class Page {\n    static void page(int x, int y) {", "int ", " = "),
        "go": ("package page\n\nfunc page(x int, y int) {", "", " := "),
        "rs": ("fn page(x: i32, y: i32) {", "let ", " = "),
        "js": ("function page(x, y) {", "const ", " = "),
        "ts": ("function page(x: number, y: number): void {", "const ", " = "),
        "tsx": ("function page(x: number, y: number): void {", "const ", " = "),
        "ets": ("function page(x: number, y: number): void {", "const ", " = "),
        "py": ("def page(x, y):", "", " = "),
    }[ext]
    indent = "        " if ext == "java" else "    "
    ending = "\n" if ext in ("go", "py") else ";\n"
    footer = {"java": "    }\n}\n", "py": ""}.get(ext, "}\n")
    prefix = header + "\n" + "".join(
        indent + declaration + name + assign + expr + ending for name, expr in bindings
    ) + indent
    args = ["8", str(count)] + [str(11 + i) for i in range(tail)]
    call = "mark(" + ", ".join(args) + ")"
    start = len(prefix.encode())
    return prefix + call + ending + footer, start, start + len(call.encode())
