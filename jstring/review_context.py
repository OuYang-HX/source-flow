"""Local, bounded handoff for the remaining review work. No model calls."""
from __future__ import annotations

import json
from collections.abc import Iterator


def _json(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _component_sites(nodes):
    """Keep three distinct data leaves, prioritizing open parameters."""
    from .git_snapshot import validate_path

    positions = set()
    for row in nodes:
        if row["kind"] not in {"parameter", "literal"}:
            continue
        site = row["site"]
        start, end = site["byteOffset"]["start"], site["byteOffset"]["end"]
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            raise ValueError("invalid data leaf position")
        positions.add((row["kind"] != "parameter", validate_path(site["file"]), start, end))
    shown = []
    for literal, file, start, end in sorted(positions)[:3]:
        if len(file.encode()) <= 256:
            shown.append(dict(kind="literal" if literal else "parameter", file=file,
                              byteOffset=dict(start=start, end=end)))
    return dict(sites=shown, omitted=len(positions)-len(shown))


def _fact_summary(side: dict) -> dict:
    data = {k: side[k] for k in ("language", "scope", "line", "byteOffset")}
    facts = {}
    for name, fact in side["facts"].items():
        info = {k: fact[k] for k in ("complete", "kind", "complexity", "reachable",
                                      "selectedBlock", "callCount", "referenceCount") if k in fact}
        if fact["reasons"]:
            info["reasons"] = fact["reasons"][:4]
        for key in ("symbols", "blocks", "variables"):
            if key in fact:
                info[key] = len(fact[key])
        if name in ("object_sharing","object_writes","sequence_boundary") and "branches" in fact:
            from .storage_branches import brief
            brief(fact,info)
            facts[name] = info
            continue
        if name=="syntax" and "query" in fact:
            info["statements"] = len(fact["query"]["statements"])
        if fact.get("kind") == "return-sites":
            info["returnSites"] = len(fact.get("sites", []))
        if name in {"aliases", "interproc", "parameters"}:
            calls = fact.get("calls", [])
            info["callCount"] = len(calls)
            if calls:
                info["evidence"] = [[call["file"], call["line"]] for call in calls[:4]]
        if name == "interproc" and "sites" in fact:
            info["callSites"] = len(fact["sites"])
        if name == "parameters" and "parameterCount" in fact:
            for key in ("parameterCount", "valueParameters", "conditionParameters", "unusedParameters"):
                info[key] = fact[key]
        if name == "aliases" and "pairs" in fact:
            must = sum(pair["relation"] == "must" for pair in fact["pairs"])
            info.update(point=fact["point"], mustAlias=must, mayAlias=len(fact["pairs"]) - must,
                        mutations=len(fact["mutations"]), effects=fact["effects"])
        if name in {"state", "constraints", "integer_state", "integer_constraints", "types",
                    "partition_state", "partition_constraints", "inferred_constraints",
                    "receiver_constraints", "correlated_constraints", "stable_constraints"}:
            for field in ("nullness", "basis", "elementKind", "point", "partitionCount", "storageType",
                          "partitionFallback", "unresolvedCall"):
                if field in fact:
                    info[field] = fact[field]
        if name == "reachability":
            for field in ("scope", "basis", "mayReach", "expressionObserved"):
                if field in fact:
                    info[field] = fact[field]
            for field in ("reachedBlocks", "excludedBlocks"):
                info[field] = len(fact.get(field, []))
        if name == "obligations":
            if "status" in fact:
                info["status"] = fact["status"]
            items = fact.get("definitions", ())
            info["definitions"] = len(items)
            info["reads"] = {key: sum(d["status"] == key for d in items)
                             for key in ("must", "may", "never", "unknown")}
        if name == "dependencies":
            if fact.get("component") is not None:
                info["componentSize"] = len(fact["component"])
            for field in ("cyclic", "subgraphComplete", "outgoingCount", "unresolvedCount",
                          "groupUnresolvedCount"):
                if field in fact:
                    info[field] = fact[field]
        if name == "relations":
            if "mayReach" in fact:
                info["mayReach"] = fact["mayReach"]
            info["proofSteps"] = len(fact.get("evidence", ()))
        if name == "conversions" and "preservation" in fact:
            info["preservation"] = fact["preservation"]
        if name == "extensions" and fact["complete"]:
            for field in ("fromBits", "toBits", "sourceSigned", "targetSigned", "extension", "preservation"):
                info[field] = fact[field]
        if name == "text_units" and fact["complete"]:
            info.update(operation=fact["operation"], unit=fact["unit"], basis=fact["basis"])
        if name == "text_comparison" and fact["complete"]:
            for key in ("operation", "unit", "caseMode", "coverage", "match", "fullEqual",
                        "exactEqual", "comparison", "assumptions"):
                info[key] = fact[key]
        if name in {"shifts", "shift_operands", "quotients"}:
            for key in ("operator", "negative", "atLeastWidth", "outside", "rounding", "fractional",
                        "zeroDivisor", "quotientOverflow"):
                if key in fact:
                    info[key] = fact[key]
        if name in {"loops", "iterations", "uses", "arguments", "promotions", "use_paths"} and "status" in fact:
            info["status"] = fact["status"]
        if name == "promotions" and fact["complete"]:
            info.update(commonType=fact["commonType"], resultType=fact["resultType"], model=fact["model"])
            info["operands"] = [{k: row[k] for k in ("sourceType", "convertedType", "signednessChanged",
                                                      "rangePreserved", "constantPreserved")}
                                for row in fact["operands"]]
        if name == "guarded_range" and fact["complete"]:
            info["conditional"] = True
            info.update({k:fact[k] for k in ("selection","comparison","reached","below","above","minimum","maximum")})
            info["segments"] = len(fact["pieces"])
            if "whereSite" in fact:
                info["whereLine"] = fact["whereSite"]["line"]
            if "observer" in fact["policy"]:
                info.update(observer=fact["policy"]["observer"],observations=fact["observations"],
                            firstViolation=fact["firstViolation"])
            if fact["selection"]=="formula":
                info.update(mismatches=fact["mismatches"],firstMismatch=fact["firstMismatch"])
            if "context" in fact:
                info.update(context=fact["context"],statementLine=fact["statementSite"]["line"])
            if fact["selection"]=="divisor":
                info.update(operator=fact["operator"],zero=fact["zero"],firstZero=fact["firstZero"],
                            denominatorLine=fact["rightSite"]["line"])
            if fact["selection"]=="element":
                info.update(extent=fact["extent"],indexLine=fact["indexSite"]["line"],
                            declarationLine=fact["declaration"]["line"],beforeUsize=fact["beforeUsize"])
            if "routes" in fact:
                info.update(routeCount=len(fact["routes"]),reachedByRoute=fact["reachedByRoute"],
                            callerLines=[route[-1]["at"]["line"] for route in fact["routes"]])
            if "calls" in fact:
                info.update(callCount=len(fact["calls"]),
                            callLines=[c["site"]["line"] for c in fact["calls"][:8]])
                if fact["policy"].get("helpers")=="snapshot":
                    from .range_links import context
                    context(fact,info)
            if "argument" in fact["policy"]:
                info["argument"] = fact["policy"]["argument"]
            elif "argumentIndex" in fact:
                info.update(argument=fact["argumentIndex"],callLine=fact["callSite"]["line"])
        if name == "condition_state" and fact["complete"]:
            info.update(conditional=True,segments=len(fact["pieces"]))
            info.update({k:fact[k] for k in ("property","comparison","reached")})
            if fact["property"]=="differs":
                info.update(operator=fact["policy"]["operator"],threshold=fact["policy"]["threshold"],
                            mismatches=fact["mismatches"],firstMismatch=fact["firstMismatch"])
                if "basis" in fact["policy"]:
                    info.update(basis="return",returnLine=fact["returnSite"]["line"],
                                returnContext=fact["returnContext"])
            if fact["property"]=="unreachable":
                info.update({k:fact[k] for k in ("notReached","firstReached","firstNotReached")})
            else:
                info.update({k:fact[k] for k in ("trueCount","falseCount","unknownCount",
                                                 "firstTrue","firstFalse","firstUnknown")})
            if "routes" in fact:
                info.update(routeCount=len(fact["routes"]),reachedByRoute=fact["reachedByRoute"])
            if "calls" in fact:
                info["callCount"] = len(fact["calls"])
                if fact["policy"].get("helpers")=="snapshot":
                    from .range_links import context
                    context(fact,info)
        if (name in ("guarded_range","condition_state") and fact["complete"]
                and fact["policy"].get("callers")=="snapshot"):
            from .range_links import path as checked_path
            info["inputCountByRoute"] = fact["inputCountByRoute"]
            info["callerSites"] = [[dict(file=checked_path(frame["sourceFile"]),line=frame["at"]["line"])
                                    for frame in route] for route in fact["routes"]]
        if name == "integer_contract" and fact["complete"]:
            info.update(conditional=True,domains=fact["policy"]["domains"])
            info.update({k:fact[k] for k in ("comparison","total","reached","notReached","violations",
                                               "failedByConstraint","firstViolation")})
            if "routes" in fact:
                info.update(routeCount=len(fact["routes"]),reachedByRoute=fact["reachedByRoute"])
                if fact["policy"]["callers"]=="snapshot":
                    from .range_links import path as checked_path
                    info["callerSites"] = [[dict(file=checked_path(s["sourceFile"]),line=s["at"]["line"])
                                            for s in r] for r in fact["routes"]]
            if "calls" in fact:
                info["callCount"] = len(fact["calls"])
                if fact["policy"]["helpers"]=="snapshot":
                    from .range_links import context
                    context(fact,info)
        if name == "result_use" and fact["complete"]:
            info.update(conditional=True,comparison=fact["comparison"],property=fact["policy"]["property"],
                        checkLines=[s["line"] for s in fact["checks"][:8]],
                        uncheckedExits=[dict(line=s["line"],kind=s["kind"]) for s in fact["uncheckedExits"][:8]],
                        copies=len(fact["copies"]),statesExplored=fact["states"],
                        omittedPathSteps=max(0,len(fact["uncheckedPath"])-12))
            if "frames" in fact:
                from .range_links import path as checked_path
                def places(points):
                    return [dict(file=checked_path(s["file"]),line=s["line"]) for s in points]
                info.update(callers="snapshot",frames=len(fact["frames"]),
                            uncheckedPath=places(fact["uncheckedPath"][:12]),checks=places(fact["checks"][:8]),
                            callerSites=places([r["site"] for r in fact["frames"][1:9]]))
                for target,item in zip(info["uncheckedExits"],fact["uncheckedExits"]):
                    target["file"] = checked_path(item["file"])
            else:
                info["uncheckedPathLines"] = [fact["events"][p]["at"]["line"] for p in fact["uncheckedPath"][:12]]
        if name == "definition_use" and fact["complete"]:
            info.update(conditional=True,property=fact["policy"]["property"],usage=fact["usage"],
                        comparison=fact["comparison"],definitionLine=fact["definition"]["line"],
                        firstReadLines=[s["line"] for s in fact["firstUses"][:8]],
                        stopSites=[dict(line=s["line"],kind=s["kind"]) for s in fact["stops"][:8]],
                        omittedStops=max(0,len(fact["stops"])-8))
        if name == "evaluation_gate" and fact["complete"]:
            info.update(conditional=True,comparison=fact["comparison"],inputCount=fact["inputCount"],
                        rows=fact["rows"],reached=fact["reached"],different=fact["different"],
                        extra=fact["extra"],missed=fact["missed"],firstExtra=fact["firstExtra"],
                        firstMissed=fact["firstMissed"],guardLines=[g["site"]["line"] for g in fact["gates"][:8]])
            if "prefix" in fact:
                info.update(scope="function",arrived=fact["arrived"],prefixSteps=fact["prefixSteps"],
                            branchLines=[r["site"]["line"] for r in fact["prefix"] if r["kind"]=="test"][:8])
        if name == "expression_reuse" and fact["complete"]:
            info.update(conditional=True,comparison=fact["comparison"],coverage=fact["coverage"],
                        paths=fact["paths"],availablePaths=fact["availablePaths"],
                        holderLines=[p["line"] for p in fact["holders"][:8]],
                        commonSlots=fact["commonSlots"],property=fact["policy"]["property"])
            if "calls" in fact:
                from .range_links import path as checked_path
                info.update(helpers="snapshot",calls=len(fact["calls"]),
                            returns=[dict(file=checked_path(c["returned"]["file"]),line=c["returned"]["line"])
                                     for c in fact["calls"][:8]])
        if name == "argument_uniqueness" and fact["complete"]:
            info.update(conditional=True,comparison=fact["comparison"],model=fact["policy"]["model"],
                        positions=fact["policy"]["positions"],total=fact["total"],reached=fact["reached"],
                        collisions=fact["collisions"],pairCounts=fact["pairCounts"])
            if fact["firstCollision"]:
                info["firstDuplicatePositions"] = fact["firstCollision"]["positions"]
            if "routes" in fact:
                info.update(routes=len(fact["routes"]),reachedByRoute=fact["reachedByRoute"])
            if "calls" in fact:
                from .range_links import context
                context(fact,info)
        if name == "local_scope" and fact["complete"]:
            info.update(comparison=fact["comparison"],scopeStatus=fact["scopeStatus"],
                        property=fact["policy"]["property"],definitionLine=fact["definition"]["line"],
                        scopeLine=fact["blocks"][0]["site"]["line"],regionLine=fact["region"]["line"],
                        firstAccess=fact["first"]["line"],lastAccess=fact["last"]["line"],
                        reads=fact["reads"],writes=fact["writes"],depth=fact["depth"])
        if name == "switch_dispatch" and fact["complete"]:
            info.update(conditional=True,property=fact["policy"]["property"],comparison=fact["comparison"],
                        total=fact["total"],reached=fact["reached"],unhandled=fact["unhandled"],
                        crosses=fact["crosses"],entries=fact["entries"],visits=fact["visits"],
                        labelLines=[a["site"]["line"] for a in fact["arms"]],hasDefault=fact["hasDefault"],
                        firstUnhandled=fact["firstUnhandled"],firstCrossing=fact["firstCrossing"])
        if name == "handler_response" and fact["complete"]:
            info.update(conditional=True,comparison=fact["comparison"],property=fact["policy"]["property"],
                        action=fact["policy"]["action"],rows=fact["rows"],empty=fact["empty"],
                        silent=fact["silent"],unreported=fact["unreported"],firstSilent=fact["firstSilent"],
                        firstUnreported=fact["firstUnreported"],reported=fact["reported"],
                        returns=fact["returns"],rethrows=fact["rethrows"],actionSites=fact["actionSites"])
        if name == "object_writes" and fact["complete"]:
            from .object_writes import brief as write_brief
            write_brief(fact, info)
        if name == "object_comparison" and fact["complete"]:
            from .object_comparison import brief as comparison_brief
            comparison_brief(fact, info)
        if name == "exception_declaration" and fact["complete"]:
            from .exception_declaration import brief as declaration_brief
            declaration_brief(fact, info)
        if name == "optional_value" and fact["complete"]:
            from .optional_value import brief as presence_brief
            presence_brief(fact, info)
        if name == "definite_assignment" and fact["complete"]:
            from .definite_assignment import brief as assignment_brief
            assignment_brief(fact, info)
        if name == "text_window" and fact["complete"]:
            from .text_window import brief as window_brief
            window_brief(fact, info)
        if name == "pointer_origin" and fact["complete"]:
            from .pointer_origin import brief as pointer_brief
            pointer_brief(fact, info)
        if name == "boolean_contract" and fact["complete"]:
            info["conditional"] = True
            info.update({k:fact[k] for k in ("inputCount","inputOrder","relation","comparison",
                         "rows","different","whereChanged","added","removed","firstDifference")})
            info["inputLines"] = [p["line"] for p in fact["declarations"]]
        if name == "sequence_boundary" and fact["complete"]:
            info.update(conditional=True,comparison=fact["comparison"],model=fact["model"],
                        relation=fact["relation"],storage=fact["storage"],extent=fact["extent"],
                        first=fact["first"],markers=len(fact["offsets"]),writeCount=len(fact.get("writes",[])))
            if fact.get("selection")=="argument":
                info.update(selection="argument",argumentIndex=fact["argumentIndex"],
                            argumentCount=fact["argumentCount"])
                if "countArgument" in fact:
                    info.update(countArgument=fact["countArgument"])
            if fact.get("helpers")=="locals":
                info.update(helpers="locals",callCount=len(fact["calls"]),
                            callLines=[c["site"]["line"] for c in fact["calls"][:8]])
        if name == "sequence_state":
            for key in ("status", "metric", "storage", "assumptions", "comparison"):
                if key in fact:
                    info[key] = fact[key]
            if "aliasDeclarations" in fact:
                info["aliasCount"] = len(fact["aliasDeclarations"])
                info["writeCount"] = len(fact["writes"])
        if name == "loop_work":
            for key in ("status", "depth", "degree", "totalDegree", "metric", "comparison"):
                if key in fact:
                    info[key] = fact[key]
        if name in {"iterations", "loop_work"} and fact.get("assumptions"):
            info["assumptions"] = fact["assumptions"]
        if name == "representation":
            for key in ("format", "exact", "reasonCode", "radix"):
                if key in fact:
                    info[key] = fact[key]
        if name in {"uses", "use_paths"}:
            info.update(firstUses=len(fact.get("firstUses", ())), stops=len(fact.get("stops", ())))
            for field in ("domain", "assumptions"):
                if field in fact:
                    info[field] = fact[field]
        if name == "arguments":
            info["positions"] = len(fact.get("arguments", ()))
        if name == "argument_origins":
            rows = fact.get("arguments", ())
            info.update(positions=len(rows), traced=sum(arg["complete"] for arg in rows),
                        assumptions=fact.get("assumptions", []))
        if name == "guards" and "domain" in fact:
            info.update(domain=fact["domain"], inputs=fact["inputs"], assumptions=fact["assumptions"])
        if name in {"truth", "declared_truth"} and "domain" in fact:
            info.update(domain=fact["domain"], assumptions=fact["assumptions"])
        if name in {"api_contracts", "boxing", "comparison_methods", "discarded", "invocations",
                    "path_counts", "serial_fields", "sql_indexes", "number_formats", "array_ownership",
                    "data_models", "record_comparison"}:
            for key in ("domain", "assumptions", "status", "question"):
                if key in fact:
                    info[key] = fact[key]
            info["evidenceCount"] = len(fact.get("evidence", ()))
        if name == "boolean_outcomes" and fact["complete"] and "inputOrder" in fact:
            info.update(inputOrder=fact["inputOrder"], inputCount=fact["inputCount"],
                        counts=fact["counts"], verdict=fact["verdict"], conditional=True,
                        essential=fact["essential"])
            if fact.get("nulls") in {"absent", "possible"}:
                info["nulls"] = fact["nulls"]
        if name == "sql_indexes" and fact["complete"] and fact.get("kind") == "ordered-index-range":
            info.update(rows=fact["rows"], visits=fact["visits"], maximumRows=fact["maximumRows"],
                        comparison=fact["comparison"], conditional=True)
        if name == "sql_indexes" and fact["complete"] and fact.get("kind") == "ordered-index-prefix":
            value = fact.get("comparison")
            if type(value) is str and value in {"covered", "uncovered", "empty"}:
                info["comparison"] = value
        if name == "sql_logic" and fact["complete"]:
            info.update(rows=fact["rowCount"], filterTruth=fact["filterTruth"])
            if "ordinal" in fact:
                info.update(ordinal=fact["ordinal"], columns=fact["columns"], conditional=True)
        if name == "sql_output_segments" and fact["complete"]:
            if fact.get("sources")=="bindings":
                info.update(sources="bindings",mergedColumns=sum(len(x["keys"]) for x in fact["mergedColumns"]))
            kinds = [output["kind"] for output in fact["outputs"]]
            info.update(segments=len(kinds), widthKnown=fact["widthKnown"], wildcards=kinds.count("wildcard"),
                        expressions=kinds.count("expression"), conditional=True, assumptions=fact["assumptions"],
                        references=sum(len(o["sources"]) for o in fact["outputs"] if o["kind"]!="wildcard"),
                        rowSets=sum(len(o.get("rowSets", ())) for o in fact["outputs"]))
        if name == "sql_lineage" and fact["complete"]:
            info.update(columns=len(fact["outputs"]), references=sum(len(o["sources"]) for o in fact["outputs"]),
                        conditional=True, assumptions=fact["assumptions"])
            counts = [len(o.get("rowSets", ())) for o in fact["outputs"]]
            if any(counts):
                info["rowSetsByColumn"] = counts
        if name == "sql_projection" and fact["complete"]:
            info.update(clause=fact["clause"], via=fact["via"], ordinal=fact["ordinal"],
                        projection=fact["projection"], assumptions=fact["assumptions"])
        if name == "comparands" and fact["complete"]:
            info.update(operator=fact["operator"], status=fact["status"], domain=fact["domain"])
        if name == "copy_members" and "copyConstructor" in fact:
            info.update(copyConstructor=fact["copyConstructor"]["status"], pointers=len(fact["pointers"]),
                        copyAssignment=fact["copyAssignment"]["status"], assumptions=fact["assumptions"])
        if name == "event_order" and "status" in fact:
            info.update(status=fact["status"], firstVisit=fact["firstVisit"],
                        repeatVisit=fact["repeatVisit"], assumptions=fact["assumptions"])
        if name in {"binding", "binding_paths", "module_bindings"} and "status" in fact:
            info.update(status=fact["status"], scope=fact.get("scope"),
                        assumptions=fact.get("assumptions", []))
            if name == "module_bindings":
                info.update(namespaceStatus=fact["namespaceStatus"], sourceKinds=fact["sourceKinds"],
                            opaqueControl=fact["opaqueControl"])
            if name in {"binding_paths", "module_bindings"}:
                info.update(conditional=fact["conditional"], evidenceCount=len(fact["evidence"]))
        if name == "arity" and "contract" in fact:
            info.update(contract=fact["contract"], comparison=fact["comparison"], issues=fact["issues"])
        if name in {"call_binding", "declaration_binding"} and "contract" in fact:
            info.update(contract=fact["contract"], stage=fact["stage"], issues=fact["issues"],
                        arguments=len(fact["arguments"]), parameters=len(fact["parameters"]),
                        implicit=fact.get("implicit", 0), assumptions=fact["assumptions"])
            if "targetKind" in fact:
                info["targetKind"] = fact["targetKind"]
        if name == "return_origins" and "status" in fact:
            info.update(status=fact["status"], scope=fact["scope"], candidates=len(fact["candidates"]),
                        callCount=len(fact["calls"]), assumptions=fact["assumptions"])
        if name == "size_measure" and "objectKind" in fact:
            info.update(objectKind=fact["objectKind"], origin=fact["origin"], baseType=fact["baseType"],
                        pointerDepth=fact["pointerDepth"], dimensions=len(fact["extents"]),
                        models=len(fact["values"]), assumptions=fact["assumptions"])
            if "comparison" in fact:
                info["comparison"] = fact["comparison"]
        if name == "callers" and "edges" in fact:
            info.update(edges=len(fact["edges"]), openParameters=len(fact["openParameters"]),
                        scope=fact["scope"], indexed=fact["indexUsed"])
            info["depth"] = max((e["depth"] for e in fact["edges"]), default=0)
        if name == "input_influence" and fact["complete"]:
            info.update(conditional=True, comparison=fact["comparison"], model=fact["model"],
                        selected=fact["selected"], inputOrder=fact["inputOrder"], rows=fact["rows"],
                        reached=fact["reached"], changesValue=fact["changesValue"],
                        changesReach=fact["changesReach"])
            if fact["model"]=="integers":
                info.update(domains=fact["policy"]["domains"],outputMask=fact["outputMask"],
                            routeCount=fact["routeCount"],variedContexts=fact["variedContexts"],
                            valueContexts=fact["valueContexts"],reachContexts=fact["reachContexts"])
            if fact["model"] == "arguments":
                info.update(domain=fact["domain"], outputMask=fact["outputMask"])
                if "storage" in fact:
                    info["storage"] = fact["storage"]
        if name in ("text_shape", "text_structure") and fact["complete"]:
            if name == "text_shape":
                info.update(region=fact["region"], minimum=fact["minimum"])
            else:
                info.update(model=fact["syntax"]["model"])
            info.update(conditional=True, comparison=fact["comparison"],
                        matching=len(fact["matching"]), inputs=fact["inputs"],
                        excluded=len(fact["excluded"]),
                        changesMatch=[i for i, p in enumerate(fact["parameters"]) if p["changesMatch"]],
                        changesReach=[i for i, p in enumerate(fact["parameters"]) if p["changesReach"]])
        if name == "text_acceptance" and fact["complete"]:
            if "literals" in fact:
                info["literals"] = fact["literals"]
            info.update(conditional=True, comparison=fact["comparison"], relation=fact["relation"],
                        scope=fact["scope"], inputs=fact["inputs"], actualKind=fact["actualKind"],
                        expectedKind=fact["expectedKind"], inputOrder=fact["inputOrder"],
                        disputed=len(fact["disputed"]), firstDisputed=fact["disputed"][:3],
                        excluded=len(fact["excluded"]))
            if fact["actualKind"]=="source-pattern":
                info.update(excessCount=len(fact["excessRows"]),missingCount=len(fact["missingRows"]),
                            patternCount=len(fact["languages"]))
            else:
                info.update(actualCount=len(fact["actualRows"]),expectedCount=len(fact["expectedRows"]))
            if "nulls" in fact:
                info["nulls"] = fact["nulls"]
        if name == "argument_policy" and fact["complete"] and fact.get("model") == "integer-event":
            info.update(conditional=True, comparison=fact["comparison"], model=fact["model"],
                        index=fact["index"], abi=fact["abi"], event=fact["event"],
                        steps=len(fact["steps"]), occurrences=fact["occurrences"])
        elif name == "argument_policy" and fact["complete"] and fact.get("model") == "binary-error":
            from .binary_error import brief
            info.update(conditional=True,comparison=fact["comparison"],**brief(fact))
        elif name == "argument_policy" and fact["complete"] and fact.get("model") == "finite-choices":
            from .finite_choices import brief
            info.update(conditional=True, comparison=fact["comparison"], **brief(fact))
        elif name == "argument_policy" and fact["complete"]:
            entry = fact["entry"]
            info.update(conditional=True, comparison=fact["comparison"], entry=[entry["file"], entry["line"]],
                        dependencies=fact["dependencies"], allow=fact["allow"], baseline=fact["baseline"],
                        blocked=fact["blocked"], baselineBlocked=fact["baselineBlocked"], disputed=fact["disputed"])
            for key in ("storage", "selection", "conditions", "conditionDependencies", "valueDependencies"):
                if key in fact:
                    info[key] = fact[key]
        if name == "argument_dependency" and fact["complete"]:
            entry = fact["entry"]
            info.update(conditional=True, comparison=fact["comparison"], entry=[entry["file"], entry["line"]],
                        inputMask=fact["inputMask"], outputMask=fact["outputMask"],
                        dependencies=fact["dependencies"], invocations=fact["invocations"])
            if fact.get("storage") in ("indexed", "fields"):
                info.update(storage=fact["storage"])
            if fact.get("selection") in ("return", "columns"):
                info.update(selection=fact["selection"])
            if "conditions" in fact:
                info.update(valueDependencies=fact["valueDependencies"],
                            conditionDependencies=fact["conditionDependencies"])
        if (name in ("argument_dependency", "argument_policy") and fact["complete"]
                and fact.get("conditions") == "outcomes"):
            info.update(conditions="outcomes", structuralDependencies=fact["structuralDependencies"],
                        equivalentValues=len(fact["equivalentValues"]), nativeReadSites=len(fact["nativeReadSites"]))
            if "pairedObservation" in fact:
                info["pairedLine"] = fact["pairedObservation"]["peer"]["line"]
        if name in ("argument_sources","argument_transfer","argument_language","call_contexts") and fact["complete"] and "receiver" in fact:
            info.update(receiver=fact["receiver"],receiverLine=fact["receiverSite"]["line"])
        if name in ("argument_transfer","argument_language") and fact["complete"]:
            if "guardInputs" in fact:
                info.update(guardInputs=fact["guardInputs"])
                if "dataMasks" in fact:
                    info.update(dataMasks=fact["dataMasks"][:3],guardMasks=fact["guardMasks"][:3],
                                omittedMasks=max(0,fact["callerCases"]-3))
                if "lengthUnit" in fact:
                    info["lengthUnit"] = fact["lengthUnit"]
        if name == "argument_transfer" and fact["complete"]:
            info.update(conditional=True, comparison=fact["comparison"], inputMask=fact["inputMask"],
                        outputMask=fact["outputMask"], entryLine=fact["entry"]["line"],
                        callerCases=fact["callerCases"], admitted=sum(fact["admitted"]),
                        transferred=sum(fact["transferred"]), filters=len(fact["where"]))
            if any(fact["transferred"]):
                index = fact["transferred"].index(True)
                info["example"] = dict(row=index, origins=fact["origins"][index])
        if (fact.get("storage")=="accumulators" and "nodes" in fact
                and (name=="argument_sources" or name=="argument_language" and fact.get("complete")
                     and fact.get("writes")=="snapshot")):
            from .accumulator_writes import context as writer_context
            writer_context(fact,info)
        if name == "argument_language" and fact["complete"]:
            if fact.get("linkage")=="snapshot":
                from .range_links import path as checked_path
                info["linkage"] = "snapshot"
                if "entry" in fact:
                    info["entryFile"] = checked_path(fact["entry"]["file"])
                if "entryPath" in fact:
                    info["entryPath"] = [dict(file=checked_path(s["call"]["file"]),line=s["call"]["line"])
                                         for s in fact["entryPath"]]
            if fact.get("inputs")=="open":
                info.update(inputs="open",variableMasks=fact["variableMasks"],jointOnly=fact["jointOnly"],
                            origins=[dict(file=checked_path(o["site"]["file"]),line=o["site"]["line"],index=o["index"])
                                     for o in fact["origins"]])
                if "compositions" in fact:
                    info["compositions"] = list(fact["compositions"])
                if "flags" in fact:
                    info.update(flags="booleans",booleanMask=fact["booleanMask"])
            if "cardinality" in fact:
                info.update(model="text",cardinality=list(fact["cardinality"]))
                if "identity" in fact:
                    info["identity"] = fact["identity"]
            if "inputMask" in fact:
                info.update(inputMask=fact["inputMask"],usedMask=fact["usedMask"],influence=list(fact["influence"]),
                            fixedCases=list(fact["fixedCases"]),entryLine=fact["entry"]["line"])
            if "conditions" in fact:
                info.update(conditions=fact["conditions"],guardTests=fact["guardTests"],feasible=fact["feasible"])
                if fact["conditions"]=="linked":
                    info["guardSites"] = [dict(file=checked_path(t["site"]["file"]),line=t["site"]["line"])
                                          for t in fact["guards"]["tests"]]
                    operands = [fact["nodes"][t["node"]] for t in fact["guards"]["tests"]]
                    writes = [edge["definition"] for part in operands if part["kind"]=="read"
                              for edge in part["edges"] if "definition" in edge]
                    if fact.get("joins")=="paths":
                        if "controlCalls" in fact:
                            info["controlCallSites"] = [
                                dict(file=checked_path(s["call"]["file"]),line=s["call"]["line"])
                                for s in fact["guards"]["routes"]
                                if s["invocation"] is not None and s["invocation"]<0]
                        items = []
                        for stage in fact["guards"]["routes"]:
                            flow = stage["flow"]
                            for read in flow["reads"]:
                                loc = fact["nodes"][read["node"]]["site"]
                                offsets = read["definitions"]
                                lines = [flow["steps"][d]["site"]["line"] for d in offsets]
                                items.append(dict(file=checked_path(loc["file"]),line=loc["line"],
                                                  definitionLines=sorted(lines)))
                        info.update(joins="paths",joinedReads=items[:8],omittedJoins=max(0,len(items)-8))
                        selections = [dict(file=checked_path(t["site"]["file"]),line=t["site"]["line"],
                                           count=t["lookup"][1]) for t in fact["guards"]["tests"]
                                      if "lookup" in t and t["lookup"][0]==0]
                        if selections:
                            info["patternChoices"] = selections
                        from .word_patterns import writes as pattern_writes
                        locations = dict.fromkeys((checked_path(w["file"]),w["line"])
                                                  for test in fact["guards"]["tests"] if "pattern" in test
                                                  for w in pattern_writes(test["pattern"]))
                        if locations:
                            info["patternWrites"] = [dict(file=file,line=line) for file,line in sorted(locations)[:16]]
                            info["omittedPatternWrites"] = max(0,len(locations)-16)
                        choices = [e["site"] for stage in fact["guards"]["routes"]
                                   for group in ("expressions","helpers") for e in stage["flow"].get(group,[])]
                        if choices:
                            info["inlineTests"] = [dict(file=checked_path(s["file"]),line=s["line"]) for s in choices]
                    if writes:
                        info["guardWrites"] = [dict(file=checked_path(w["file"]),line=w["line"]) for w in writes]
            if "storage" in fact:
                info["storage"] = fact["storage"]
            info.update(comparison=fact["comparison"], conditional=True, question=fact["question"],
                        selection=fact["selection"], openParameters=fact["openParameters"],
                        callerCases=fact["callerCases"], outcomes=list(fact["outcomes"]),
                        combinations=fact["combinations"], transformations=fact["transformations"])
        if name == "argument_relation" and fact["complete"]:
            failed = [axis for k, axis in enumerate(fact["axes"]) if any(not row[k] for row in fact["tests"])]
            info.update(model=fact["model"], comparison=fact["comparison"], conditional=True,
                        callerCases=fact["callerCases"], failed=failed, openParameters=fact["openParameters"],
                        arguments=[fact["nodes"][i]["site"]["byteOffset"] for i in fact["roots"]])
            if fact["scope"]=="sql-projection-components":
                info.update(entryLine=fact["entry"]["line"],inputs=len(fact["parameters"]))
            if fact["model"]=="tail":
                layout = fact["tail"]
                info.update(fixed=layout["fixed"],countIndex=layout["countIndex"],
                            available=len(layout["positions"])-layout["fixed"])
        if name == "return_region" and fact["complete"]:
            info.update(conditional=True, model=fact["model"], comparison=fact["comparison"],
                        inputs=fact["inputs"], matching=len(fact["matching"]), regions=len(fact["regions"]))
            if fact["matching"]:
                row = fact["matching"][0]
                index, offset = fact["positions"][row]
                obj = fact["regions"][index]
                info["example"] = dict(row=row, line=obj["site"]["line"], storage=obj["storage"],
                                       extent=obj["extent"], offset=offset)
        if name == "loop_progress" and fact["complete"] and fact.get("summary")=="ranges":
            info.update(conditional=True, model=fact["model"], comparison=fact["comparison"],
                        varies=fact["varies"], skipped=fact["skippedInputs"], segments=len(fact["segments"]),
                        highestFinite=fact["highestFinite"], firstRepeatingInput=fact["firstRepeatingInput"])
        elif name == "loop_progress" and fact["complete"]:
            counts = fact["counts"]
            info.update(conditional=True, model=fact["model"], comparison=fact["comparison"],
                        varies=fact["varies"], skipped=counts.count(-2), repeating=counts.count(-1),
                        highestFinite=max((n for n in counts if n>=0), default=None))
            if -1 in counts:
                info["firstRepeatingInput"] = fact["minParameter"]+counts.index(-1)
        if name == "value_schema" and fact["complete"]:
            info.update(conditional=True, index=fact["index"], comparison=fact["comparison"],
                        valid=fact["valid"], steps=fact["steps"])
            if "flow" in fact:
                info.update(inputs=fact["inputs"], reached=len(fact["reached"]),
                            matching=len(fact["matching"]), helpers=len(fact["helpers"]))
                if "layout" in fact:
                    info["layout"] = fact["layout"]
            else:
                info["valueType"] = fact["shape"][0]
            if fact["issue"]:
                info["issue"] = fact["issue"]
            if "layout" in fact and "flow" not in fact:
                info.update(layout=fact["layout"],bindings=fact["bindings"],writes=fact["writes"])
            if fact.get("annotations"):
                info["annotations"] = fact["annotations"]
        if name == "object_contract" and fact["complete"] and fact.get("model") == "write-keys":
            from .write_keys import brief
            info.update(model=fact["model"], conditional=True, comparison=fact["comparison"],
                        index=fact["index"], argument=fact["argument"]["byteOffset"], **brief(fact))
        elif name == "object_contract" and fact["complete"]:
            info.update(model=fact["model"],conditional=True,comparison=fact["comparison"],
                        index=fact["index"],argument=fact["argument"]["byteOffset"],inputs=fact["inputs"],
                        reached=len(fact["reached"]),matching=len(fact["matching"]),
                        classes=len(fact["classes"]),helpers=len(fact["helpers"]))
            if fact["matching"]:
                info["example"] = dict(row=fact["matching"][0],trace=fact["witness"][:4],
                                       length=len(fact["witness"]))
        if name == "class_hierarchy" and fact["complete"]:
            info.update(conditional=True, model=fact["model"], comparison=fact["comparison"], depth=fact["depth"])
            if fact.get("scope")=="java-ancestors":
                info.update(derived=fact["derived"],base=fact["baseSite"])
                if "hook" in fact:
                    h = fact["hook"]
                    info.update(target=h["target"],declared=h["override"] is not None,inputs=h["inputs"],
                                missing=len(h["missing"]))
                    if h["missing"]:
                        info["example"] = dict(row=h["missing"][0])
                if "fields" in fact:
                    info.update(fieldCount=len(fact["fields"]),exposed=len(fact["exposed"]))
                    if fact["exposed"]:
                        info["example"] = fact["fields"][fact["exposed"][0]]["site"]
            else:
                info["children"] = fact["children"]
            for key in ("maximum", "concreteBases", "polymorphic", "virtualDestructor", "diagnostic"):
                if key in fact:
                    info[key] = fact[key]
        if name == "call_progress" and fact["complete"]:
            info.update(conditional=True, model=fact["model"], comparison=fact["comparison"],
                        inputs=fact["inputs"], cycles=len(fact["cycles"]), returns=len(fact["returns"]),
                        bypassed=len(fact["bypassed"]), states=fact["states"])
            if fact["cycles"]:
                info["example"] = dict(row=fact["cycles"][0], lines=[
                    fact["programs"][proc]["declaration"]["line"] for proc,_ in fact["loop"][:8]])
        if name == "event_requirement" and fact["complete"] and fact["comparison"]=="support":
            info.update(conditional=True, comparison="support", action=fact["action"], arity=fact["arity"])
        elif name == "event_requirement" and fact["complete"]:
            info.update(conditional=True, comparison=fact["comparison"], inputs=fact["inputs"],
                        reached=len(fact["reached"]), violations=len(fact["violations"]),
                        events=len(fact["events"]))
            if "frames" in fact:
                info["helperCalls"] = len(fact["frames"])
            if fact["violations"]:
                first = fact["violations"][0]
                info["example"] = dict(row=first,lines=[step["site"]["line"] for step in fact["events"]
                                                       if first in step["off"] or first in step["on"]])
        if name == "monitor_scope" and fact["complete"]:
            info.update(conditional=True, comparison=fact["comparison"], model=fact["model"],
                        locks=[lock["kind"] for lock in fact["locks"]], volatile=fact["volatile"],
                        checks=[t["depth"] for t in fact["checks"]])
            if "peer" in fact:
                info["peerLine"] = fact["peer"]["site"]["line"]
        if name == "member_policy" and fact["complete"]:
            info.update(conditional=True, model=fact["model"], comparison=fact["comparison"],
                        access=fact["access"], final=fact["final"], nested=fact["nested"],
                        lines=[step["method"]["line"] for step in fact["route"]])
        if name == "object_sharing" and fact["complete"]:
            info.update(conditional=True, selection=fact["selection"], comparison=fact["comparison"],
                        relation=fact["relation"], originLine=fact["origin"]["line"],
                        sharedLines=[fact["objects"][i]["line"] for i in fact["shared"]])
            if "originArgument" in fact:
                info.update(originArgument=fact["originArgument"],argumentCount=fact["argumentCount"])
            if "overlaps" in fact:
                info.update(overlaps=fact["overlaps"][:8], omittedOverlaps=max(0, len(fact["overlaps"])-8))
            if "helperTrace" in fact:
                info.update(helpers=fact["helpers"], helperCount=len(fact["calls"]),
                            callLines=[call["site"]["line"] for call in fact["calls"]])
                if fact["helpers"] == "snapshot":
                    from .range_links import context
                    context(dict(policy=fact, calls=fact["calls"]), info)
            if "storageTrace" in fact:
                info.update(storage="array",steps=len(fact["storageTrace"]["steps"]),
                            lifetime=fact["objects"][fact["roots"][1]]["duration"])
                if "delivery" in fact:
                    info.update(delivery=fact["delivery"])
            if "argument" in fact:
                info["argument"] = fact["argument"]
        if name == "handle_state" and fact["complete"]:
            from .handle_protocol import brief
            info.update(model=fact["model"], comparison=fact["comparison"], conditional=True,
                        **brief(fact))
        if name == "call_contexts" and fact["complete"]:
            from .review_routes import brief
            info.update(model=fact["model"], comparison=fact["comparison"], conditional=True,
                        routes=brief(fact))
            if fact["model"]=="callback-overlap":
                info.update(protection=fact["protection"],matching=list(fact["matching"]))
            if fact["model"] in ("callback-schedule","callback-interrupt"):
                info.update(query=fact["query"],matching=list(fact["matching"]))
        if name == "receiver_identity" and fact["complete"]:
            info.update(comparison=fact["comparison"], conditional=True, evidenceCount=len(fact["evidence"]))
        if name == "routine_profile" and fact["complete"]:
            info.update(group=fact["group"], counts=fact["counts"], conditional=True,
                        observations=[dict(tag=e["tag"], line=e["site"]["line"]) for e in fact["events"][:8]],
                        omittedObservations=max(0, len(fact["events"])-8))
        if name == "source_complexity" and fact["complete"]:
            info.update(metric=fact["metric"], maximum=fact["maximum"], comparison=fact["comparison"],
                        conditional=bool(fact["assumptions"]))
            for key in ("decisions", "length", "vocabulary", "operators", "operands",
                        "distinctOperators", "distinctOperands"):
                if key in fact:
                    info[key] = fact[key]
        if name == "invocations" and fact["complete"]:
            comparison = fact.get("comparison")
            if type(comparison) is str and comparison in {"over-limit", "within-limit", "crosses-limit"}:
                info["comparison"] = comparison
        if name == "argument_sources" and fact.get("scope") in ("boolean-text", "composed-text"):
            info.update(conditional=True, groups=len(fact["groups"]), excluded=len(fact["excluded"]))
            comparison = fact.get("comparison")
            if fact["complete"] and type(comparison) is str and comparison in {"fixed", "varies", "unreachable"}:
                info["comparison"] = comparison
                axes = fact.get("parameters")
                if (type(axes) is list and len(axes) <= 8
                        and all(type(axis) is dict and type(axis.get("changesValue")) is bool
                                and type(axis.get("changesReach")) is bool for axis in axes)):
                    for key in ("changesValue", "changesReach"):
                        info[key] = [i for i, axis in enumerate(axes) if axis[key]]
        if name == "argument_sources" and "nodes" in fact:
            info["nodes"] = len(fact["nodes"])
            if fact.get("linkage")=="snapshot" and fact.get("complete"):
                from .range_links import path as checked_path
                helpers = [node for node in fact["nodes"] if node["kind"]=="call-return"]
                info.update(linkage="snapshot",helperCount=len(helpers),
                            helperSites=[dict(sourceFile=checked_path(n["site"]["file"]),line=n["site"]["line"],
                                              targetFile=checked_path(n["target"]["file"]),targetLine=n["target"]["line"])
                                         for n in helpers[:8]])
            if "agreement" in fact:
                a = fact["agreement"]
                if type(a) is dict and a.get("comparison") in ("uniform","divergent","input","unknown"):
                    info["originAgreement"] = a["comparison"]
            if "integerBounds" in fact:
                info["integerRangeRelation"] = fact["integerBounds"]["relation"]
            if fact.get("returns") in ("locals", "text"):
                info["returns"] = fact["returns"]
            if fact.get("operators") == "eager":
                info["operators"] = "eager"
            if fact["complete"] and (fact.get("selection") == "argument"
                                     or fact.get("scope") == "snapshot-return-components"):
                info["dataLeaves"] = _component_sites(fact["nodes"])
            if fact.get("selection") == "argument":
                info["selection"] = "argument"
            if fact.get("scope") == "snapshot-return-components":
                info.update(scope="snapshot-return-components", indexUsed=fact["indexUsed"],
                            unresolvedSites=fact["unresolvedSites"])
                if fact.get("resolution") == "direct-names":
                    info["resolution"] = "direct-names"
                if fact.get("callerIndex") == "by-name":
                    info["callerIndex"] = "by-name"
                    info["callerSearch"] = {k: fact["callerSearch"][k] for k in ("sites", "candidates", "names")}
                if fact.get("effects") in {"scalar-aliases", "scalar-calls"}:
                    info["effects"] = fact["effects"]
                    if fact["complete"] and fact["effects"] == "scalar-calls":
                        info["resolvedHelpers"] = sum(e["mode"] == "body" for e in fact["callEffects"])
                        info["prototypeCalls"] = sum(e["mode"] == "prototype" for e in fact["callEffects"])
                        info["opaqueCalls"] = len(fact["callEffects"]) - info["resolvedHelpers"] - info["prototypeCalls"]
                    if fact["complete"]:
                        info["aliasEvents"] = sum(e["role"] == "alias" for row in fact["nodes"]
                                                  for e in row.get("events", ()))
                if fact.get("effects") == "scalar-writes":
                    info["effects"] = "scalar-writes"
                    if fact["complete"]:
                        info["independentCalls"] = len(fact["independentCalls"])
                if fact["complete"]:
                    info.update(invocations=fact["invocations"], openParameters=fact["openParameters"])
            if fact.get("assumptions"):
                info["conditional"] = True
            comparison = fact.get("comparison")
            if type(comparison) is str and comparison in {"literal-only", "parameter-component", "mixed"}:
                if fact["complete"]:
                    info["comparison"] = comparison
        if name == "argument_sources" and "paths" in fact:
            terminals = {}
            for path in fact["paths"]:
                key = path["terminal"]["kind"]
                terminals[key] = terminals.get(key,0)+1
            info.update(scope=fact["scope"], paths=len(fact["paths"]), terminals=terminals,
                        unresolvedSites=fact["unresolvedSites"], truncated=fact["truncated"])
        if name == "input_contexts" and "calls" in fact:
            rows = fact["contexts"]
            info.update(scope=fact["scope"], selectedComplete=fact["selectedComplete"],
                        allCallersCovered=fact["allCallersCovered"], depth=len(fact["calls"]),
                        contexts=len(rows), unresolved=sum(not item["complete"] for item in rows),
                        excluded=sum(item["mayReach"] is False for item in rows))
        if name == "class_state" and "fields" in fact:
            info.update(scope=fact["scope"], fields=len(fact["fields"]), methods=len(fact["methods"]),
                        accesses=sum(len(m["accesses"]) for m in fact["methods"]))
        if name == "copy_policy" and "checks" in fact:
            info.update(verdict=fact["verdict"], checks=len(fact["checks"]),
                        bothCopiesDeleted=fact["bothCopiesDeleted"])
        if name == "destructor_dispatch" and "chain" in fact:
            info.update(status=fact["status"], levels=len(fact["chain"]), form=fact["form"])
        if name == "serialization_methods" and "rows" in fact:
            info.update(status=fact["status"], matched=sum(bool(r["matched"]) for r in fact["rows"]),
                        nonmatching=sum(len(r["nonmatching"]) for r in fact["rows"]))
        if name == "doc_bindings" and "documentation" in fact:
            p = fact["parameters"]
            info.update(status=fact["status"], format=fact["format"], empty=fact["empty"],
                        parameters=p["status"], missing=len(p["missing"]), duplicate=len(p["duplicate"]),
                        unmatched=len(p["unmatched"]))
        if name == "projection_names" and "groups" in fact:
            info.update(status=fact["status"], items=len(fact["items"]), duplicates=len(fact["groups"]),
                        repeatedExpressions=len(fact["expressionGroups"]))
        if name == "switch_routes" and "groups" in fact:
            info.update(defaultComplete=fact["defaultComplete"], hasDefault=fact["hasDefault"])
            if "underNormalCalls" in fact:
                item = fact["underNormalCalls"]
                info["underNormalCalls"] = dict(assumptions=item["assumptions"], groups=len(item["groups"]),
                                                transfers=sum(g["fallsThrough"] is True for g in item["groups"]))
            if fact["complete"]:
                info.update(groups=len(fact["groups"]), empty=sum(g["empty"] for g in fact["groups"]),
                            transfers=sum(g["fallsThrough"] is True for g in fact["groups"]))
        if name == "local_slots" and "firstUses" in fact:
            info.update(bindingKind=fact["bindingKind"],
                        joinedReads=sum(len(u["reachingDefinitions"])>1 for u in fact["firstUses"]))
        if name in {"local_uses","local_slots"} and "firstUses" in fact:
            info.update(status=fact["status"], firstUses=len(fact["firstUses"]), stops=len(fact["stops"]))
        if name == "assignment_pairs" and "pairs" in fact:
            info.update(status=fact["status"], pairs=len(fact["pairs"]),
                        same=sum(p["status"]=="same" for p in fact["pairs"]))
        if name == "argument_slots" and "shape" in fact:
            info.update(shape=fact["shape"], written=fact["written"], count=fact["count"],
                        issues=fact["issues"], parameters=len(fact["parameters"]))
            if fact.get("comparison"):
                info["status"] = fact["comparison"]["status"]
        if name == "named_inputs" and "entries" in fact:
            info.update(stage=fact["stage"], entries=len(fact["entries"]),
                        duplicates=len(fact["duplicates"]), collapsed=len(fact["collapsed"]))
            if check := fact.get("comparison"):
                info.update(status=check["status"], missing=len(check["missing"]),
                            unsupported=len(check["unsupported"]))
        if name in {"contexts", "allocation_contexts"} and "contexts" in fact:
            rows = fact["contexts"]
            info.update(scope=fact["scope"], contexts=len(rows),
                        unresolved=sum(not r["complete"] for r in rows),
                        excluded=sum(r["mayReach"] is False for r in rows),
                        depth=max((len(r["calls"]) for r in rows), default=0))
        if name == "query_outline" and "counts" in fact:
            info.update(scope=fact["scope"], counts=fact["counts"])
        if name == "field_mapping" and "fields" in fact:
            info.update(comparison=fact["comparison"], shape=fact["shape"],
                        assumptions=fact["assumptions"], fields=len(fact["fields"]),
                        missing=len(fact["missing"]))
        if name == "guard_effects" and "basis" in fact:
            info.update({k:fact[k] for k in ("basis", "storageType", "inputs", "normal", "abrupt",
                                            "unreached", "failures", "assumptions")})
        if name in {"identities", "object_paths", "object_relations"}:
            pairs = fact.get("pairs", ())
            info["identities"] = {key: sum(p["relation"] == key for p in pairs)
                                  for key in ("must", "may", "distinct", "unknown")}
            if name in {"object_paths", "object_relations"} and "point" in fact:
                info.update(point=fact["point"], allocations=len(fact["allocations"]),
                            callCount=len(fact["calls"]), fields=len(fact["fields"]),
                            assumptions=fact["assumptions"])
            if name=="object_paths" and fact.get("scope")=="arguments":
                info.update(scope="arguments",relation=fact["relation"],visits=len(fact["observations"]))
            if name == "object_paths" and fact.get("scope") in ("completion","cycles"):
                info.update(scope=fact["scope"], controlComplete=fact["controlComplete"])
                if "cycles" in fact:
                    info.update(recursiveInputs=[r["mask"] for r in fact["cycles"]],
                                cycleLengths=[len(r["frames"])-1 for r in fact["cycles"]])
            if name == "object_paths" and fact.get("storage") == "indexed":
                info.update(storage="indexed", indexedAccesses=len(fact["accesses"]))
            if name == "object_relations" and "groups" in fact:
                info.update(groups=len(fact["groups"]), full=fact["fullCombinations"],
                            projected=fact["projectedCombinations"], reaching=fact["reachingFull"])
        if name in {"native_updates", "go_updates"} and "preservation" in fact:
            info.update(storageType=fact["storageType"], operator=fact["operator"],
                        preservation=fact["preservation"], assumptions=fact["assumptions"])
        if name == "number_bits" and "comparison" in fact:
            info["assumptions"] = fact["assumptions"]
            comparison = fact["comparison"]
            if comparison is None:
                info["comparison"] = None
            elif (fact["complete"] and type(comparison) is dict
                  and type(comparison.get("required")) is str and comparison["required"] == "mathematical-integer"
                  and type(comparison.get("effect")) is str
                  and comparison["effect"] in {"preserved", "changed", "unknown"}):
                info["comparison"] = dict(required="mathematical-integer", effect=comparison["effect"])
            if "operations" in fact:
                info["operations"] = len(fact["operations"])
        if name in {"int_summaries", "finite_influence"} and "status" in fact:
            info.update(status=fact["status"], assumptions=fact["assumptions"])
            if "parameters" in fact:
                info["parameters"] = len(fact["parameters"])
        if name in {"predicate_table", "sql_predicate", "byte_order", "interleavings", "alias_events",
                    "type_partitions"}:
            if name == "interleavings" and "window" in fact:
                info["regions"] = fact["window"]["regions"]
            # Input domains, witnesses, event paths and examples may expose
            # source data. Only include aggregate facts in review prompts.
            for key in ("status", "assumptions", "verdict", "inputs", "counts", "passed", "clause",
                        "comparison", "order", "phase", "inputCount", "reachedInputs", "transitions"):
                if key in fact:
                    info[key] = fact[key]
            for key in ("parameters", "columns", "channels", "tickets", "events", "witnesses"):
                if key in fact:
                    info[key] = len(fact[key])
            if fact.get("acceptance") is not None:
                info["acceptance"] = {k: fact["acceptance"][k] for k in ("matches", "extraCount", "missingCount")}
            if "probes" in fact:
                info["probes"] = len(fact["probes"])
            if "states" in fact:
                info["states"] = len(fact["states"]) if isinstance(fact["states"], list) else fact["states"]
        if name == "completion_order" and "status" in fact:
            info.update(status=fact["status"], assumptions=fact["assumptions"])
            if fact["complete"]:
                info.update(inputCount=fact["inputCount"], entered=fact["entered"], exits=fact["exits"])
        if name == "event_protocol" and "status" in fact:
            info.update(phase=fact["phase"], status=fact["status"], events=len(fact["events"]),
                        states=len(fact["states"]), witnesses=len(fact["witnesses"]),
                        assumptions=fact["assumptions"])
        if name in {"guarded_events", "event_balance"} and "status" in fact:
            info.update(phase=fact["phase"], status=fact["status"], assumptions=fact["assumptions"])
            if "events" in fact:
                info.update(events=len(fact["events"]), states=len(fact["states"]),
                            witnesses=len(fact["witnesses"]))
            if name == "event_balance":
                info["currentStatus"] = fact["currentStatus"]
            else:
                info.update(inputCount=fact["inputCount"], reachedInputs=fact["reachedInputs"])
        if name in {"assertion_paths", "local_assertions", "finite_assertions"} and "domain" in fact:
            info.update(domain=fact["domain"], inputs=fact["inputs"], universe=fact["universe"],
                        assumptions=fact["assumptions"])
            for mode in ("enabled", "disabled"):
                info[mode] = {k: fact[mode][k] for k in ("verdict", "reached", "checked", "counts")}
                if name == "finite_assertions" and fact["complete"]:
                    info[mode].update({k: fact[mode][k] for k in (
                        "verdictScope", "totalVisits", "failingInputs", "mayRepeat", "anyVisitFails")})
        if name == "exception_routes" and "completion" in fact:
            info.update(scope=fact["scope"], completion=fact["completion"],
                        selectedEscapes=fact["selectedEscapes"], exitsExceptionally=fact["exitsExceptionally"],
                        steps=len(fact["steps"]), assumptions=fact["assumptions"])
        if name == "slice" and fact["complete"]:
            info.update(links=fact["links"], parameters=len(fact["parameterDefinitions"]),
                        reads=len(fact["uses"]), possiblyUnassigned=len(fact["unassignedUses"]),
                        definitions=len(fact["definitions"]))
            info["definitionLines"] = sorted({d["line"] for d in fact["definitions"]})[:8]
        if name == "initialization":
            uses = fact.get("uses", ())
            info["uses"] = len(uses)
            info["initialization"] = {key: sum(u["status"] == key for u in uses)
                                      for key in ("assigned", "implicit", "unassigned", "mixed", "unknown")}
        if name in {"state", "constraints", "integer_state", "integer_constraints", "types", "value",
                    "partition_state", "partition_constraints", "inferred_constraints",
                    "receiver_constraints", "correlated_constraints", "stable_constraints", "reachability"} and fact.get("evidence"):
            # Deduplicate positions and retain a short, source-free explanation.
            sites = list(dict.fromkeys((s["file"], s["line"], s["role"])
                                       for s in fact["evidence"] if s["role"] != "signature"))
            if sites:
                info["evidence"] = [list(row) for row in sites[:6]]
                if len(sites) > 6:
                    info["moreEvidence"] = True
        if name == "ir":
            info["instructions"] = len(fact.get("instructions", ()))
        if name == "reaching" and fact["complete"]:
            info["definitions"] = len(fact["definitions"])
            info["uses"] = len(fact["uses"])
            info["reachingLines"] = list(dict.fromkeys(
                fact["definitions"][i]["line"] for i in fact["reachingDefinitions"]))[:6]
        if name == "dominance":
            info["controlDependencies"] = len(fact.get("controlDependencies", []))
        facts[name] = info
    data["facts"] = facts
    return data


def _brief(side: dict) -> dict:
    if "facts" in side:
        return _fact_summary(side)
    # Whitelist fields even if the caller enabled values on the full report.
    data = {key: side[key] for key in ("language", "scope", "line", "byteOffset", "kind", "reason")}
    proof = side["explanation"]
    seen = set()
    sites = []
    for step in reversed(proof["steps"]):
        if "file" in step:
            key = step["file"], step["line"]
            if key not in seen:
                sites.append([*key, step["op"]])
                seen.add(key)
    data["evidence"] = sites[:4]
    data["moreEvidence"] = proof["truncated"] or len(sites) > 4
    return data


def context_json(report: dict, *, max_bytes: int = 65536, queue: str | None = None,
                 include_match: bool = False, explain_origins: bool = False) -> bytes:
    """First page of review items. Check omitted before consuming the result."""
    return next(context_pages(report, max_bytes=max_bytes, queue=queue, include_match=include_match,
                              explain_origins=explain_origins))


def context_pages(report: dict, *, max_bytes: int = 65536, queue: str | None = None,
                 include_match: bool = False, explain_origins: bool = False) -> Iterator[bytes]:
    """Emit one JSON document per page. The byte budget includes its final LF."""
    header = {key: report[key] for key in ("schemaVersion", "mode", "base", "head", "summary", "analyses")
              if key in report}
    if type(explain_origins) is not bool:
        raise ValueError("expected a Boolean explain_origins option")
    if explain_origins:
        header["explainOrigins"] = True
    if report.get("contractApplied") is True:
        header["contractApplied"] = True
    if "fragmentContext" in report:
        summary = report["fragmentContext"]
        header["fragmentContext"] = {k:summary[k] for k in ("attempted","shown","observations","budgetLimited")}
    if report.get("explainDifferences") is True:
        header["explainDifferences"] = True
    if "recordReuse" in report:
        from .review_delta import checked
        header["recordReuse"] = checked(report["recordReuse"])
    if "scanReceipt" in report:
        scan = report["scanReceipt"]
        if (type(scan) is not dict or type(scan.get("sides")) is not int or scan["sides"] not in (1, 2)
                or type(scan.get("schemaVersion")) is not int or scan["schemaVersion"] != 1
                or scan.get("status") != "consistent"):
            raise ValueError("invalid scan receipt summary")
        header["scanReceipt"] = dict(schemaVersion=1, status="consistent", sides=scan["sides"])
    if "anchorPairing" in report:
        pair = report["anchorPairing"]
        if (type(pair) is not dict or pair.get("edits") not in ("any","identifier","literal")
                or type(pair.get("limited")) is not bool
                or type(pair.get("paired")) is not int or not 0 <= pair["paired"] <= 1024):
            raise ValueError("invalid structural anchor summary")
        header["anchorPairing"] = dict(edits=pair["edits"],paired=pair["paired"],limited=pair["limited"])
    if "contextPairing" in report:
        pair = report["contextPairing"]
        if (type(pair) is not dict or type(pair.get("limited")) is not bool
                or type(pair.get("paired")) is not int or not 0 <= pair["paired"] <= 1024):
            raise ValueError("invalid context pairing summary")
        header["contextPairing"] = dict(paired=pair["paired"], limited=pair["limited"])
    order = report.get("booleanAlignment")
    if type(order) is str and order in ("position", "column"):
        header["booleanAlignment"] = order
    order = report.get("observationAlignment")
    if type(order) is str and order in ("position", "column"):
        header["observationAlignment"] = order
    if report.get("textAlignment") in ("position", "origins", "paths"):
        header["textAlignment"] = report["textAlignment"]
    header.update(sourceErrorCount=len(report["sourceErrors"]),
                  mappingLimitedCount=len(report["mappingLimited"]))
    total = report["summary"]["needsReview"]
    items = report["items"]
    changes = {}
    if queue is not None:
        from .review_queue import select
        items, header["queue"] = select(report, queue, _changes=changes)
        total = len(items)
    # Reserve space for the largest counts so each item is encoded only once.
    header.update(offset=total, omitted=total)
    capacity = max_bytes - len(_json(header)) - len(b',"items":[]\n')
    if capacity < 0:
        raise ValueError("context byte limit too small for the summary")

    def page() -> bytes:
        header.update(offset=offset, omitted=total - offset - len(rows))
        return _json(header)[:-1] + b',"items":[' + b','.join(rows) + b']}\n'

    offset = used = 0
    rows = []
    for item in items:
        if not item["needsReview"]:
            continue
        data = {k: item[k] for k in ("file", "ruleId", "capture", "status", "reasons")}
        for name in ("before", "after"):
            if name in item:
                data[name] = _brief(item[name])
                if include_match:
                    match = item[name]["matchByteOffset"]
                    start,end = match["start"],match["end"]
                    if type(start) is not int or type(end) is not int or not 0<=start<end:
                        raise ValueError("invalid match range in review report")
                    data[name]["matchByteOffset"] = dict(start=start,end=end)
                if "fragmentContext" in header and "fragment" in item[name]:
                    from .review_fragments import brief
                    hint = brief(item[name]["fragment"])
                    if hint:
                        data[name]["fragment"] = hint
        if id(item) in changes:
            data["integerChange"] = changes[id(item)]
        if "difference" in item and "explainDifferences" in header:
            from .review_difference import brief as difference_brief
            data["difference"] = difference_brief(item["difference"])
        if "booleanDelta" in item and "booleanAlignment" in header:
            from .review_boolean import brief as boolean_brief
            data["booleanDelta"] = boolean_brief(item["booleanDelta"])
        if "observationDelta" in item and "observationAlignment" in header:
            from .review_projection import brief as projection_brief
            data["observationDelta"] = projection_brief(item["observationDelta"])
        if "textDelta" in item and "textAlignment" in header:
            if header["textAlignment"] == "paths":
                from .word_delta import brief
            elif header["textAlignment"] == "origins":
                from .review_origin_delta import brief
            else:
                from .review_text import brief
            data["textDelta"] = brief(item["textDelta"])
        if explain_origins:
            from .review_origins import encode
            row = encode(data, item, capacity, _json)
        else:
            row = _json(data)
        if rows and used + 1 + len(row) > capacity:
            yield page()
            offset += len(rows)
            used, rows = 0, []
        if len(row) > capacity:
            raise ValueError("context byte limit too small for a review item")
        used += len(row) + bool(rows)
        rows.append(row)
    yield page()
