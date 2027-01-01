"""One explicit link scope per query. Never search or import from disk."""
from .name_checks import _ECMA
from .range_program import limit, need


def options(policy):
    from .contracts import _require
    _require("callers" not in policy or policy["callers"] in ("locals","snapshot"),
             "expected local or snapshot integer callers")
    _require("helpers" not in policy or policy["helpers"] in ("locals","snapshot"),
             "expected local or snapshot integer helpers")
    if "helpers" in policy and "callers" in policy:
        _require(policy["helpers"]==policy["callers"],"expected the same scope for helpers and callers")


def path(key):
    from .git_snapshot import validate_path
    need(type(key) is str and 0<len(key)<=1024)
    try:
        return validate_path(key)
    except ValueError:
        need(False,"expected a repository-relative snapshot path")


def declarations(ev,file,lang,owner,policy,*,index=False):
    from .handle_syntax import module
    from .range_syntax import Expansion
    finite = "arithmetic" in policy
    if policy.get("helpers")!="snapshot" and policy.get("callers")!="snapshot":
        table = module(ev,file,lang,owner) if index or "callers" in policy or "helpers" in policy else None
        need(not table or lang!="go" or "int" not in table,"shadowed Go integer type")
        return table,Expansion(table if "helpers" in policy else None,finite)
    path(file)
    limit(len(ev.files())<=4096)
    if lang=="java":
        from .range_java_links import Book
    elif lang=="python":
        from .range_python_links import Book
    elif lang=="go":
        from .range_go_links import Book
    elif lang in _ECMA:
        from .range_ecma_links import Book
    elif lang in ("c","cpp"):
        from .range_c_links import Book
    elif lang=="rust":
        from .range_rust_links import Book
    else:
        need(False,"unsupported snapshot integer language")
    if policy.get("callers")=="snapshot":
        from .range_reverse import Index
        reverse = Index(ev,file,lang,owner,Book)
        links = reverse.book if "helpers" in policy else None
        return None,Expansion(None,finite,links=links,reverse=reverse)
    return None,Expansion(None,finite,links=Book(ev,file,owner))


def edge(step,mode,source):
    """Reconstruct the file context of each nested frame during replay."""
    if mode=="snapshot":
        need(step["sourceFile"]==source)
        target = path(step["targetFile"])
        return target,dict(sourceFile=source,targetFile=target)
    need("sourceFile" not in step and "targetFile" not in step)
    return source,{}


def context(fact,info):
    if fact["policy"].get("helpers")!="snapshot":
        return
    # Quote only validated paths and source positions in model context.
    shown = []
    for row in fact["calls"][:8]:
        shown.append(dict(sourceFile=path(row["sourceFile"]),line=row["site"]["line"],
                          targetFile=path(row["targetFile"]),targetLine=row["target"]["line"]))
    info.update(helperSites=shown,omittedHelpers=len(fact["calls"])-len(shown))
