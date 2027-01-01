"""Suggest unittest modules from explicit repository paths, without running tests."""
import argparse
import ast
import json
from pathlib import Path, PureWindowsPath

_ROOT = Path(__file__).resolve().parents[1]
_QUALITY = "evaluation.quality"
_FOLDERS = ("tests", "jstring", "evaluation", "evaluation/quality",
            "evaluation/cwe", "evaluation/paired")


def _module(raw, root):
    path = Path(raw)
    if (path.is_absolute() or PureWindowsPath(raw).anchor or "\\" in str(raw)
            or ".." in path.parts or path.parent.as_posix() not in _FOLDERS
            or path.suffix != ".py" or not path.stem.isidentifier()):
        raise ValueError(f"expected a repository-relative Python source path: {raw}")
    current = root
    for part in path.parts:
        current /= part
        if current.is_symlink():
            raise ValueError(f"symlink in changed path: {raw}")
    return ".".join(path.with_suffix("").parts)


def _sources(root, folder):
    directory = root / folder
    if any((root / part).is_symlink() for part in Path(folder).parents if part != Path(".")):
        return
    if directory.is_symlink():
        return
    for path in directory.glob("*.py"):
        if path.stem.isidentifier() and not path.is_symlink() and path.is_file():
            yield path.stem, path


def _references(path, package, hints):
    # Avoid parsing hundreds of unrelated tests and quality probes.
    source = path.read_text(encoding="utf-8")
    imports, strings = set(), set()
    if not any(hint in source for hint in hints):
        return imports, strings
    for node in ast.walk(ast.parse(source, filename=str(path))):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            parts = package.split(".")
            if node.level > len(parts):
                continue
            prefix = parts[:len(parts) - node.level + 1] if node.level else []
            if node.module:
                prefix.append(node.module)
            base = ".".join(prefix)
            imports.add(base)
            imports.update(f"{base}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            strings.add(node.value)
    return imports, strings


def suggest(paths, *, root=_ROOT):
    """Return sorted test module names mapped to their matching evidence."""
    root = Path(root)
    changed = {_module(path, root) for path in paths}
    if not changed:
        raise ValueError("at least one changed path is required")
    targets = set(changed)
    names = {module.rsplit(".", 1)[1] for module in changed if not module.startswith("tests.")}
    facts = {name.replace("_", "-") for name in names}
    quality = dict(_sources(root, "evaluation/quality"))
    for name in names & quality.keys():
        targets.add(f"{_QUALITY}.{name}")

    # Follow just one reverse edge, even when probes import one another cyclically.
    via = {}
    for name, path in quality.items():
        module = f"{_QUALITY}.{name}"
        if module in targets or not names:
            continue
        imports, _ = _references(path, _QUALITY, names)
        matches = imports & targets
        if matches:
            via[module] = min(matches)
    hints = names | facts | {key.rsplit(".", 1)[1] for key in via}
    result = {}
    for stem, path in sorted(_sources(root, "tests")):
        if not stem.startswith("test_"):
            continue
        test = f"tests.{stem}"
        reasons = []
        if test in changed:
            reasons.append("changed test")
        name = stem.removeprefix("test_")
        if name in names:
            reasons.append(f"same name: {name}")
        imports, strings = _references(path, "tests", hints)
        reasons.extend(f"imports {key}" for key in sorted(imports & targets))
        related = (imports | {f"{_QUALITY}.{name}"}) & via.keys()
        reasons.extend(f"{key} imports {via[key]}" for key in sorted(related))
        reasons.extend(f"literal {fact!r}" for fact in sorted(strings & facts))
        if reasons:
            result[test] = reasons
    return result


def main(argv=None, *, root=_ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--explain", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = suggest(args.paths, root=root)
    except (ValueError, SyntaxError, OSError) as error:
        parser.error(str(error))
    if args.explain:
        print(json.dumps(result, ensure_ascii=False))
    elif result:
        print(" ".join(result))
    return 0 if result else 1


if __name__ == "__main__":
    raise SystemExit(main())
