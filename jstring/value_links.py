"""Direct by-value helpers in one file or an explicitly supplied closed snapshot."""
from .handle_syntax import call, module
from .model import children
from .name_checks import _ECMA, _name
from .range_links import declarations, path
from .range_program import limit, need


class ValueLinks:
    native_book = python_book = None
    kind = "value"

    def __init__(self, ev, file, lang, fn, mode, *, callers=None):
        self.lang, self.mode, self.calls, self.source = lang, mode, 0, file
        self.book, self.table, self.reverse = None, None, None
        if callers == "snapshot":
            if lang in {"c", "cpp"}:
                from .range_reverse import Index
                self.reverse = Index(ev, path(file), lang, fn, self.native_book)
            else:
                _, expansion = declarations(ev, file, lang, fn, {"callers":"snapshot"})
                self.reverse = expansion.reverse
            self.book = self.reverse.book
        elif mode != "snapshot":
            self.table = module(ev, file, lang, fn)
        elif lang in {"c", "cpp"}:
            self.book = self.native_book(ev, path(file), fn)
        elif lang == "python" and self.python_book:
            self.book = self.python_book(ev, path(file), fn)
        else:
            _, expansion = declarations(ev, file, lang, fn, {"helpers":"snapshot"})
            self.book = expansion.links

    def check_markers(self, owner, markers):
        if self.table is not None:
            names = {key.encode() for key in self.table}
        elif self.lang in {"python", "go"}:
            names = {key for key in markers if self.book.declares(owner, key)}
        else:
            file = self.book.file_of(owner)
            if self.lang in _ECMA:
                names = self.book.scopes[file][0].keys()
            elif self.lang == "rust":
                names = self.book.scopes[file].keys()
            elif self.lang == "java":
                names = {_name(f.child_by_field_name("name")) for f in children(owner.parent)}
            else:
                names = self.book.visible[file].keys()
        need(not markers.intersection(names), f"expected external {self.kind} markers")

    def resolve(self, owner, node, locals_, stack):
        need(self.mode, f"unresolved {self.kind} transformation")
        self.calls += 1
        limit(len(stack) <= 6 and self.calls <= 24)
        if self.book is not None:
            fn, name, args = self.book.resolve(owner, node, locals_)
            file = path(self.book.file_of(fn))
        else:
            name, args = call(node, self.lang)
            fn, file = self.table.get(name.decode()), self.source
            need(fn and name not in locals_, f"missing or shadowed {self.kind} helper")
            if self.lang in {"c", "cpp"}:
                need(fn.start_byte < node.start_byte, f"{self.kind} helper not yet visible")
        need(fn not in stack, f"recursive {self.kind} projection")
        return file, fn, name, args
