"""Bind a simple external observation to its call and written argument slots."""
from .direct_calls import _POSITIONAL_LIMIT
from .range_program import need
from .range_targets import NOTE, qualified, verify
from .structure import position


def attach(node,unit,*,sequence=False):
    call = node.parent.parent
    _,args,receiver = qualified(call,unit.lang,unit.node)
    return dict(receiver="qualified",receiverSite=receiver["base"],
                observer=dict(call=position(call),language=unit.lang,receiverSite=receiver,
                              arguments=[position(arg) for arg in args],index=None if sequence else args.index(node)))


def validate(f):
    from .argument_sources import _LANGUAGES
    from .review_observations import _point
    observer = f["observer"]
    need(f["receiver"]=="qualified" and NOTE in f["assumptions"] and type(observer) is dict
         and observer.keys()=={"call","language","receiverSite","arguments","index"})
    path = f["nodes"][0]["site"]["file"]
    call,lang = observer["call"],observer["language"]
    need(lang in _LANGUAGES and _point(call,path))
    receiver = verify(observer,call,path,f,lang)
    need(receiver["base"]==f["receiverSite"])
    args,i = observer["arguments"],observer["index"]
    need(type(args) is list and 1<=len(args)<=_POSITIONAL_LIMIT)
    prev = receiver["member"]
    for arg in args:
        need(_point(arg,path) and prev["line"]<=arg["line"]
             and prev["byteOffset"]["end"]<arg["byteOffset"]["start"]
             and arg["byteOffset"]["end"]<call["byteOffset"]["end"])
        prev = arg
    if f["selection"]=="sequence":
        need(i is None and f["kind"]=="argument-language" and dict(call,file=path)==f["site"]
             and [dict(arg,file=path) for arg in args]==[f["nodes"][root]["site"] for root in f["roots"]])
    else:
        need(f["selection"]=="argument" and type(i) is int and 0<=i<len(args)
             and dict(args[i],file=path)==f["nodes"][0]["site"])


def target_key(f):
    if "observer" in f:
        record = f["observer"]
        return record["receiverSite"]["identity"],record["index"],len(record["arguments"]),record["language"]
