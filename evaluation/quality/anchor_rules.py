"""Neutral ast-grep entry points for the two fixed classroom comparisons."""

# Exact, versioned source fragments. Keep marker rules independent of the
# annotated expression and never embed any labels or fixture identifiers.
LANGUAGES = {
    "java": ("Java", "method_declaration"),
    "py": ("Python", "function_definition"),
    "js": ("JavaScript", "function_declaration"),
    "ts": ("TypeScript", "function_declaration"),
    "tsx": ("Tsx", "function_declaration"),
    "go": ("Go", "function_declaration"),
    "rs": ("Rust", "function_item"),
    "c": ("C", "function_definition"),
    "cpp": ("Cpp", "function_definition"),
}
_CASTS = {
    "java": "kind: cast_expression",
    "rs": "kind: type_cast_expression",
    "c": "kind: cast_expression",
    "cpp": "kind: cast_expression",
    "go": """kind: call_expression
has:
  field: function
  kind: identifier
  regex: '^(u?int(8|16|32|64)?|byte|rune)$'""",
}
_RETURNS = """kind: identifier
inside:
  stopBy: end
  kind: {}"""


def rule(ext, name, selector):
    lang, _ = LANGUAGES[ext]
    return (f"id: {name}-{ext}\nlanguage: {lang}\nseverity: info\nmessage: Classroom observation\n"
            + "rule:\n" + "".join("  " + s + "\n" for s in selector.splitlines()))


def render(ext, fact):
    if fact == "initialization":
        selector = _RETURNS.format("return_expression" if ext == "rs" else "return_statement")
    elif fact == "conversions":
        selector = _CASTS[ext]
    else:
        raise ValueError("unknown exercise")
    return rule(ext, fact, selector)


def marker(ext):
    return rule(ext, "function", "kind: " + LANGUAGES[ext][1])
