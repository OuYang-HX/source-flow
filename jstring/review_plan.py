"""One ast-grep stream, one pair of parsed snapshots, separate review questions."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import json

from .decisions import _REQUIRED
from .engine import Evaluator
from .git_snapshot import validate_path
from .inspection import FACTS
from .observation_names import INTEGER_CHANGES, REVIEW_QUESTIONS
from .records import _check_bindings, _unique_keys
from .review import _Maps, _finish, _read_record
from .review_contract import validate

_INPUTS = ("argument-inputs", "argument-bounds", "argument-agreement")
_QUEUES = {**INTEGER_CHANGES, "discarded-result":"routine_profile", "handle-observations":"handle_state",
           "event-observations":"event_requirement"}


@dataclass(slots=True)
class _Group:
    fact: str
    options: dict | None
    queue: str | None
    rules: dict[str, int] = field(default_factory=dict)
    old: list = field(default_factory=list)
    new: list = field(default_factory=list)


def parse(raw: bytes) -> dict:
    """Decode one portable UTF-8 plan without interpreting any rule as a path."""
    if len(raw)>262144:
        raise ValueError("review plan exceeds 256 KiB")
    try:
        return json.loads(raw.decode("utf-8"),object_pairs_hook=_unique_keys)
    except (UnicodeError,RecursionError,json.JSONDecodeError):
        raise ValueError("invalid review plan JSON") from None


def _queue(queue,fact,options,whole):
    if queue is None:
        return
    if type(queue) is not str or options is None:
        raise ValueError("a review queue requires an explicit contract")
    if queue=="text-change":
        if fact=="argument_language":
            from .word_delta import validate
            validate(options)
        elif fact!="argument_sources" or options.get("selection")!="argument" or options.get("returns")!="text":
            raise ValueError("text-change requires a text argument origin contract")
    elif queue in _INPUTS:
        if (fact!="argument_sources" or options.get("selection")!="argument"
                or queue=="argument-agreement" and options.get("agreement")!="expressions"
                or queue=="argument-bounds" and "minParameter" not in options):
            raise ValueError("incompatible argument queue")
    elif queue not in REVIEW_QUESTIONS or _QUEUES.get(queue,queue.replace("-","_"))!=fact:
        raise ValueError("incompatible review queue")
    elif queue in ("handle-observations","event-observations"):
        if not whole or options.get("classify")!="markers":
            raise ValueError("marker queues require whole matches and explicit classification")
    elif queue=="discarded-result" and options!={"group":"snapshot-results"}:
        raise ValueError("discarded-result requires snapshot-results")


def _question(name,rule):
    if (type(rule) is not dict or not rule.keys()<={"fact","match","capture","contract","queue"}
            or type(rule.get("fact")) is not str or rule["fact"] not in FACTS):
        raise ValueError(f"expected one supported fact for rule {name!r}")
    whole = "match" in rule
    if whole==("capture" in rule) or whole and rule["match"] is not True:
        raise ValueError(f"select match=true or one capture for rule {name!r}")
    capture = rule.get("capture")
    if not whole:
        _check_bindings({name:capture})
    fact = rule["fact"]
    options = validate((fact,),rule["contract"]) if "contract" in rule else None
    if fact in _REQUIRED and options is None:
        raise ValueError(f"missing contract for rule {name!r}")
    queue = rule.get("queue")
    _queue(queue,fact,options,whole)
    # The capture is resolved on each record before batching. Preserve
    # every label. Only equal, detached options may share a solver call.
    key = fact,queue,json.dumps(options,sort_keys=True,separators=(",",":"),allow_nan=False)
    return key,capture,fact,options,queue


def _compile(plan):
    if type(plan) is not dict or not 1<=len(plan)<=256:
        raise ValueError("expected a plan with one to 256 rule identifiers")
    routes,groups = {},{}
    for name,value in plan.items():
        if type(name) is not str or not name.strip() or len(name.encode())>256:
            raise ValueError("expected a nonempty rule identifier of at most 256 bytes")
        questions = value if type(value) is list else [value]
        if not 1<=len(questions)<=8:
            raise ValueError(f"expected one to eight questions for rule {name!r}")
        routes[name] = []
        slots,seen = Counter(),set()
        for index,rule in enumerate(questions):
            key,capture,fact,options,queue = _question(name,rule)
            label = capture.removeprefix("$") if capture is not None else None
            if (key,label) in seen:
                raise ValueError(f"duplicate question for rule {name!r}")
            seen.add((key,label))
            # One occurrence per rule in a group keeps cross-revision pairing
            # independent even when the same fact selects two different spans.
            slot = key,slots[key]
            slots[key] += 1
            if slot not in groups:
                if len(groups)>=64:
                    raise ValueError("review plan exceeds 64 distinct questions")
                groups[slot] = _Group(fact,options,queue)
            group = groups[slot]
            group.rules[name] = index
            routes[name].append((capture,group))
    return routes,list(groups.values())


def review_rules(before,after,after_records,*,plan,before_records=None,max_records=2048,
                 java_index="syntax",incremental_syntax=False,pending_only=False,
                 pair_by_context=False,pair_by_anchor=False,explain_differences=False,include_values=False,stats=None,
                 fragment_context=False,after_changes=False):
    """Apply a ruleId-to-question map to explicit records in one or two revisions.

    Unknown rule IDs and invalid ranges fail the whole request. The two sides
    share a record limit. Each record can bind up to eight independent
    questions. A queue is applied only when producing context.
    """
    if after_records is None or before is None and before_records is not None:
        raise ValueError("expected head records and a source snapshot for each side")
    if type(pair_by_anchor) is not bool and not (
            type(pair_by_anchor) is str and pair_by_anchor in ("any","identifier","literal")):
        raise TypeError("expected a Boolean or a structural anchor edit kind")
    if (pair_by_context or pair_by_anchor) and before_records is None or explain_differences and before is None:
        raise ValueError("expected a baseline for differences and paired records for context pairing")
    if type(max_records) is not int or max_records<=0:
        raise ValueError("expected a positive record limit")
    if not all(type(x) is bool for x in (incremental_syntax,pending_only,pair_by_context,
                                          explain_differences,include_values,fragment_context,after_changes)):
        raise TypeError("review switches must be booleans")
    mode = "snapshot" if before is None else "mapped" if before_records is None else "paired"
    before,after = {} if before is None else dict(before),dict(after)
    reuse = None
    if after_changes:
        from .review_delta import complete
        before_records, after_records, reuse = complete(before, after, before_records, after_records, max_records)
        if stats is not None:
            stats["reusedRecords"] = reuse["reusedRecords"]
    routes,groups = _compile(plan)
    if mode!="paired" and any(g.queue=="text-change" for g in groups):
        raise ValueError("text-change requires paired ast-grep records")
    multi = any(len(route)>1 for route in routes.values())
    files = sorted(validate_path(f) for f in set(before)|set(after))
    if any(type(v) is not bytes for src in (before,after) for v in src.values()):
        raise ValueError("review sources must be bytes")
    changed = [f for f in files if before.get(f)!=after.get(f)]
    base = Evaluator(before,explain=True,java_index=java_index,incremental_syntax=incremental_syntax)
    head = base.updated(after) if changed else base
    total = queries = 0
    active = set()
    sides = (("after",after_records,after,head),("before",before_records,before,base))
    for side,rows,source,ev in reversed(sides) if after_changes else sides:
        if rows is None:
            continue
        for i,row in enumerate(rows,1):
            total += 1
            try:
                if total>max_records:
                    raise ValueError("record limit exceeded")
                name = row.get("ruleId") if type(row) is dict else None
                if type(name) is not str or name not in routes:
                    raise ValueError("missing or unconfigured ruleId")
                for capture,group in routes[name]:
                    # _finish writes to each _Site. Keep distinct owners.
                    item = _read_record(row,capture,source,ev)
                    (group.new if side=="after" else group.old).append(item)
                    queries += 1
            except ValueError as exc:
                raise ValueError(f"{side} record {i}: {exc}") from exc
            active.add(name)

    if len(groups)>1:
        from .review_overlap import prepare
        prepare(groups,base,head)

    fragments = False
    if fragment_context:
        from .review_fragments import Fragments
        fragments = Fragments()
    results,statuses,counts = [],Counter(),Counter()
    for group in groups:
        if not group.old and not group.new:
            continue
        local = {} if stats is not None else None
        origins = None
        if group.queue=="text-change":
            from .review_origin_delta import make
            origins = make(mode,(group.fact,),group.options)
        report = _finish(before,after,base,head,files,changed,mode,_Maps(before,after),
                         group.old,group.new,(group.fact,),contract=group.options,stats=local,
                         incremental_syntax=incremental_syntax,pair_by_context=pair_by_context,pair_by_anchor=pair_by_anchor,
                         explain_differences=explain_differences,pending_only=pending_only,
                         include_values=include_values,fragments=fragments,origins=origins)
        if local is not None:
            counts.update(local)
        statuses.update(report["summary"]["byStatus"])
        names = [n for n in group.rules if n in active]
        result = dict(rules=names,queue=group.queue,report=report)
        if multi:
            result.update(fact=group.fact,questionIndex=[group.rules[n] for n in names])
        results.append(result)
    if stats is not None:
        stats.update(counts,records=total,rules=len(active),groups=len(results))
        if multi:
            stats["queries"] = queries
        if incremental_syntax:
            stats["incrementalFiles"] = head.incremental_files
    errors = [{"side":side,"file":file,"reason":error}
              for side,ev,sources in (("before",base,before),("after",head,after))
              for file in sorted(sources) if (error:=ev.source_error(file))]
    items = sum(statuses.values())
    return dict(schemaVersion=1,kind="rule-plan",mode=mode,records=total,groups=results,
                **({"recordReuse":reuse} if reuse is not None else {}),
                **({"queries":queries} if multi else {}),
                unusedRules=[name for name in routes if name not in active],sourceErrors=errors,
                summary=dict(total=items,needsReview=items-statuses["unchanged"],byStatus=dict(statuses)))


def _header(batch):
    from .review_delta import checked
    extra = {"recordReuse":checked(batch["recordReuse"])} if "recordReuse" in batch else {}
    return dict(**extra,schemaVersion=1,kind="rule-plan",mode=batch["mode"],records=batch["records"],
                summary=batch["summary"],sourceErrorCount=len(batch["sourceErrors"]),
                groupCount=len(batch["groups"]),unusedRuleCount=len(batch["unusedRules"]),
                **{k:batch[k] for k in ("base","head","queries") if k in batch})


def _groups(batch):
    for i,group in enumerate(batch["groups"]):
        report = dict(group["report"])
        report.update({k:batch[k] for k in ("base","head","scanReceipt") if k in batch})
        info = dict(index=i,rules=group["rules"])
        if "questionIndex" in group:
            info.update(fact=group["fact"],questionIndex=group["questionIndex"])
        yield info,report,group["queue"]


def context_pages(batch,*,max_bytes=65536,explain_origins=False):
    """Stream complete groups in plan order with an independent offset per group."""
    from .review_context import _json, context_pages as pages
    if type(explain_origins) is not bool:
        raise ValueError("expected a Boolean explain_origins option")
    header = _header(batch)
    if not batch["groups"]:
        empty = _json(dict(header,groups=[]))+b"\n"
        if len(empty)>max_bytes:
            raise ValueError("context byte limit too small for the summary")
        yield empty
    for info,report,queue in _groups(batch):
        prefix = _json(dict(header,group=info))[:-1]+b',"context":'
        for data in pages(report,max_bytes=max_bytes-len(prefix)-1,queue=queue,include_match="queries" in batch,
                           explain_origins=explain_origins):
            yield prefix+data[:-1]+b"}\n"


def context_json(batch,*,max_bytes=65536,explain_origins=False):
    """Reserve space for every question. Omitted counts belong to each group."""
    from .review_context import _json, context_json as first
    if type(explain_origins) is not bool:
        raise ValueError("expected a Boolean explain_origins option")
    header = _header(batch)
    groups = list(_groups(batch))
    prefix = _json(header)[:-1]+b',"groups":['
    starts = [_json(info)[:-1]+b',"context":' for info,_,_ in groups]
    left = max_bytes-len(prefix)-len(b"]}\n")-sum(map(len,starts))-max(0,len(groups)-1)
    if left<0:
        raise ValueError("context byte limit too small for the summary")
    output = []
    for i,(_,report,queue) in enumerate(groups):
        data = first(report,max_bytes=left//(len(groups)-i),queue=queue,include_match="queries" in batch,
                           explain_origins=explain_origins)
        left -= len(data)
        output.append(starts[i]+data[:-1]+b"}")
    return prefix+b",".join(output)+b"]}\n"
