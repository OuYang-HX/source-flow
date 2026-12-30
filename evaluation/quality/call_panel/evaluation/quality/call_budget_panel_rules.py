"""Structural selection for stand-alone classroom functions only."""
from functools import lru_cache
from importlib import import_module
from tree_sitter import Language, Parser


@lru_cache(None)
def grammar(lang):
    module = import_module('tree_sitter_' + ('typescript' if lang == 'tsx' else lang))
    entry = 'language_' + lang if lang in ('tsx', 'typescript') else 'language'
    return Language(getattr(module, entry)())


def walk(node):
    yield node
    for child in node.named_children:
        yield from walk(child)


def span(node):
    return dict(start=node.start_byte, end=node.end_byte)


def select(lang, source):
    root = Parser(grammar(lang)).parse(source.encode()).root_node
    if root.has_error:
        raise ValueError(str(root))
    kind = {'python':'function_definition', 'java':'method_declaration',
            'rust':'function_item', 'c':'function_definition',
            'cpp':'function_definition'}.get(lang, 'function_declaration')
    field = 'name' if lang == 'java' else 'function'
    result = []
    hits = entries(lang, source, kind)
    for fn in walk(root):
        if fn.type != kind or span(fn) not in hits:
            continue
        sites = []
        for call in walk(fn):
            if call.type not in ('call','call_expression','method_invocation'):
                continue
            name = call.child_by_field_name(field)
            if (name and not call.child_by_field_name('object')
                    and name.text in (b'readSwatch', b'readTile')):
                sites.append(span(call))
        if sites:
            result.append(dict(**span(fn), sites=sites))
    return hits, result


def entries(lang, source, kind):
    import json
    import os
    from pathlib import Path
    import runpy
    import subprocess
    import tempfile

    tools = Path(os.environ['PANEL_TOOLS']).resolve()
    binary = tools / 'node_modules/@ast-grep/cli-linux-x64-gnu/ast-grep'
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
        config = []
        if lang == 'arkts':
            args = runpy.run_path(os.environ['PANEL_GRAMMARS'])['arguments']
            config = args(lang, Path(directory))
        run = subprocess.run([binary,'run','-l',lang,'-k',kind,'--stdin',
                              '--json=compact',*config], cwd=directory,
                             input=source.encode(), capture_output=True)
        if run.returncode not in (0,1):
            raise RuntimeError(run.stderr.decode())
        return [m['range']['byteOffset'] for m in json.loads(run.stdout)]
