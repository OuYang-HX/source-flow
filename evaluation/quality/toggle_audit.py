"""Independent audit for small classroom truth tables, never for real programs.

Assume ordinary Boolean arguments and, in PostgreSQL, non-null Boolean
columns. We cannot establish these runtime/schema facts from a snippet.
Only plain ASCII names and a narrow declaration syntax are understood.
No imports, directives, quoted names, nested comments or implicit operands.
"""

import itertools
import keyword
import re


_LANGUAGES = frozenset("java javascript typescript tsx arkts python go rust c cpp sql".split())
_TOKEN = re.compile(
    r"[A-Za-z_][A-Za-z_0-9]*|&&|\|\||->|[!(),:{};]|[ \t\r\n]+"
)
_RESERVED = {
    "java": "abstract assert boolean break byte case catch char class const continue default do "
            "double else enum extends final finally float for goto if implements import instanceof "
            "int interface long native new package private protected public return short static "
            "strictfp super switch synchronized this throw throws transient try void volatile while null _",
    "go": "break default func interface select case defer go map struct chan else goto package "
          "switch const fallthrough if range type continue for import return var nil bool _",
    "rust": "as async await break const continue crate dyn else enum extern fn for if impl in let "
            "loop match mod move mut pub ref return self Self static struct super trait type unsafe "
            "use where while abstract become box do final macro override priv typeof unsized virtual "
            "yield try gen bool _",
    "sql": "all analyse analyze and any array as asc asymmetric authorization binary both case cast "
           "check collate collation column concurrently constraint create cross current_catalog current_date "
           "current_role current_time current_timestamp current_user default deferrable desc distinct do "
           "else end except fetch for foreign freeze from full grant group having ilike in initially inner "
           "intersect into is isnull join lateral leading left like limit localtime localtimestamp natural "
           "not notnull null offset on only or order outer overlaps placing primary references returning "
           "right select session_user similar some symmetric table tablesample then to trailing union unique "
           "user using variadic verbose when where window with",
}
_JS = "break case catch class const continue debugger default delete do else enum export extends finally " \
      "for function if import in instanceof new null return super switch this throw try typeof var void " \
      "while with yield await let static implements interface package private protected public boolean arguments eval"
_C = "auto break case char const continue default do double else enum extern float for goto if int long " \
     "register return short signed sizeof static struct switch typedef union unsigned void volatile while " \
     "inline restrict _Bool bool alignas alignof constexpr nullptr static_assert thread_local typeof typeof_unqual " \
     "_Alignas _Alignof _Atomic _Complex _Generic _Imaginary _Noreturn _Static_assert _Thread_local _BitInt"
_RESERVED["c"] = _C
_RESERVED["cpp"] = _C + " and and_eq asm bitand bitor catch class compl concept consteval constinit " \
    "const_cast co_await co_return co_yield decltype delete dynamic_cast explicit export friend mutable " \
    "namespace new noexcept not not_eq operator or or_eq private protected public reinterpret_cast " \
    "requires static_cast template this throw try typeid typename using virtual wchar_t xor xor_eq char8_t char16_t char32_t"


def _require(condition):
    if not condition:
        raise ValueError


def _scan(language, source):
    # Record original byte boundaries even when comments contain Unicode.
    line = "#" if language == "python" else "--" if language == "sql" else "//"
    pos = offset = 0
    tokens = []
    newline = False
    while pos < len(source):
        word = None
        if source.startswith(line, pos):
            end = source.find("\n", pos)
            end = len(source) if end < 0 else end
        elif language != "python" and source.startswith("/*", pos):
            end = source.index("*/", pos + 2) + 2
            _require("/*" not in source[pos + 2:end - 2])
        else:
            match = _TOKEN.match(source, pos)
            _require(match)
            end = match.end()
            if not match[0].isspace():
                word = match[0].lower() if language == "sql" else match[0]
        chunk = source[pos:end]
        stop = offset + len(chunk.encode())
        if word:
            _require(len(tokens) < 192)
            tokens.append((word, offset, stop, newline))
            newline = False
        else:
            newline |= "\n" in chunk
        pos, offset = end, stop
    tokens.append(("", offset, offset, newline))
    return tokens


def _layout(language, source, tokens):
    # Python continuation and Go semicolon insertion affect the meaning
    # of a newline. Other languages handle return line breaks in header().
    if language == "python":
        raw = source.encode()
        nesting = 0
        for i, (word, start, _, newline) in enumerate(tokens[:-1]):
            if i == 0 or (newline and not nesting):
                indent = raw[raw.rfind(b"\n", 0, start) + 1:start]
                if i == 0:
                    _require(not indent)
                else:
                    _require(word == "return" and tokens[i - 1][0] == ":" and indent)
            nesting += (word == "(") - (word == ")")
    elif language == "go":
        for i, (word, _, _, newline) in enumerate(tokens[:-1]):
            if i and newline:
                previous = tokens[i - 1][0]
                if previous == ")" or previous.isidentifier():
                    _require(word in ("func", "}"))


class _Audit:
    def __init__(self, lang, source):
        self.lang = lang
        self.tokens = _scan(lang, source)
        _layout(lang, source, self.tokens)
        self.index = 0
        self.inputs = []
        self.ops = []
        self.reserved = set(_RESERVED.get(lang, _JS).split()) | {"true", "false"}
        if lang == "python":
            self.reserved = set(keyword.kwlist) | {"bool"}
        self.neg, self.both, self.either = (
            ("not", "and", "or") if lang in ("python", "sql") else ("!", "&&", "||")
        )

    @property
    def word(self):
        return self.tokens[self.index][0]

    def take(self, *choices):
        if self.word in choices:
            self.index += 1
            return True
        return False

    def expect(self, word):
        _require(self.take(word))

    def name(self):
        word = self.word
        _require(word.isidentifier() and word not in self.reserved and len(word) <= 63)
        self.index += 1
        return word

    def add(self, name):
        _require(len(self.inputs) < 4 and name not in self.inputs)
        self.inputs.append(name)

    def header(self):
        lang = self.lang
        if lang == "sql":
            self.expect("select")
            return
        if lang == "java":
            self.take("public")
            self.take("final")
            self.expect("class")
            self.name()
            self.expect("{")
            self.take("public", "private", "protected")
            self.expect("static")
            self.expect("boolean")
        elif lang in ("c", "cpp"):
            self.take("static")
            self.expect("_Bool" if lang == "c" else "bool")
        elif lang == "go":
            if self.take("package"):
                self.name()
                _require(self.take(";") or self.tokens[self.index][3])
            self.expect("func")
        elif lang == "rust":
            self.take("pub")
            self.expect("fn")
        elif lang == "python":
            self.expect("def")
        else:
            self.take("export")
            self.expect("function")
        self.name()
        self.expect("(")
        while True:
            if lang in ("c", "cpp", "java"):
                self.expect({"c": "_Bool", "cpp": "bool", "java": "boolean"}[lang])
            self.add(self.name())
            if lang == "go":
                while self.take(","):
                    self.add(self.name())
                self.expect("bool")
            elif lang == "python":
                if self.take(":"):
                    self.expect("bool")
            elif lang in ("rust", "typescript", "tsx", "arkts"):
                self.expect(":")
                self.expect("bool" if lang == "rust" else "boolean")
            if not self.take(","):
                break
        self.expect(")")
        if lang == "python":
            if self.take("->"):
                self.expect("bool")
            self.expect(":")
        else:
            if lang == "rust":
                self.expect("->")
                self.expect("bool")
            elif lang == "go":
                self.expect("bool")
            elif lang in ("typescript", "tsx", "arkts"):
                if self.take(":"):
                    self.expect("boolean")
            self.expect("{")
        self.returned = self.take("return")
        _require(self.returned or lang == "rust")
        if lang in ("python", "javascript", "typescript", "tsx", "arkts", "go"):
            _require(not self.tokens[self.index][3])

    def expression(self, depth=0, minimum=0):
        _require(depth <= 24)
        if self.take(self.neg):
            self.expression(depth + 1, 3)
            self.ops.append(self.neg)
        elif self.take("("):
            self.expression(depth + 1)
            self.expect(")")
        else:
            name = self.name()
            if self.lang == "sql" and name not in self.inputs:
                self.add(name)
            self.ops.append(self.inputs.index(name))
        while self.word in (self.both, self.either):
            op = self.word
            precedence = 2 if op == self.both else 1
            if precedence < minimum:
                break
            self.index += 1
            self.expression(depth + 1, precedence + 1)
            self.ops.append(op)

    def parse(self, start, end):
        self.header()
        _require(self.tokens[self.index][1] == start)
        self.expression()
        _require(self.tokens[self.index - 1][2] == end)
        if self.lang == "sql":
            self.expect("from")
            self.name()
            self.take(";")
        else:
            semi = self.take(";")
            if self.lang in ("java", "c", "cpp"):
                _require(semi)
            if self.lang == "rust":
                _require(self.returned or not semi)
            if self.lang != "python":
                self.expect("}")
            if self.lang == "java":
                self.expect("}")
        _require(not self.word)

    def row(self, values):
        stack = []
        for op in self.ops:
            if isinstance(op, int):
                stack.append(values[op])
            elif op == self.neg:
                stack[-1] = not stack[-1]
            else:
                right = stack.pop()
                left = stack.pop()
                stack.append(left and right if op == self.both else left or right)
        return stack[0]


def check(language, source, start, end):
    """Return ordered names and Boolean rows, or None for any unsupported case."""
    if not isinstance(language, str) or language not in _LANGUAGES:
        return None
    if not isinstance(source, str) or len(source) > 4096:
        return None
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        return None
    try:
        _require(end <= len(source.encode()) <= 4096)
        _require(not re.search(r"[\x00\\\u2028\u2029]|\r(?!\n)", source))
        audit = _Audit(language, source)
        audit.parse(start, end)
        combinations = itertools.product((False, True), repeat=len(audit.inputs))
        return {"inputs": audit.inputs, "rows": [audit.row(values) for values in combinations]}
    except ValueError:
        return None
