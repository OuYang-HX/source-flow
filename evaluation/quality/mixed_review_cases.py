"""Small paired drawing snapshots for repeated and mixed review requests."""


def _span(raw, start, end):
    def point(offset):
        return dict(line=raw.count(b"\n", 0, offset),
                    column=offset - raw.rfind(b"\n", 0, offset) - 1)

    return dict(text=raw[start:end].decode(),
                range=dict(byteOffset=dict(start=start, end=end),
                           start=point(start), end=point(end)))


def _plan(shared):
    plan = {}
    for ext in ("java", "py"):
        for i in range(4):
            if shared or i == 1:
                rule = dict(fact="argument_sources", capture="X",
                            contract=dict(boundary="snapshot", returns="expressions",
                                          selection="argument"))
            elif i == 0:
                rule = dict(fact="syntax", match=True)
            else:
                rule = dict(fact="argument_language", capture="X",
                            contract=dict(model="text", selection="argument",
                                          question="changes", conditions="local",
                                          entry="fold" if i == 2 else "wing",
                                          inputMask=1 if i == 2 else 2))
            plan[f"ribbon-{ext}-{i}"] = rule
    return plan


def _snapshot(shared, edited):
    files = {}
    records = []
    # Unobserved paper swatches include a few independent edits.
    for i in range(16):
        tone = "gold" if edited and i % 4 == 0 else "blue"
        files[f"paper/Swatch{i}.java"] = (
            f'class Swatch{i} {{ static String hue() {{ return "{tone}"; }} }}\n'
        ).encode()
        files[f"paper/fold{i}.py"] = f'def hue{i}():\n    return "{tone}"\n'.encode()

    for ext, path in (("java", "Ribbon.java"), ("py", "ribbon.py")):
        java = ext == "java"
        lines = (["class Ribbon {", "    static void caption(String label) {}"] if java
                 else ["def caption(label):", "    pass"])
        sites = []
        for index, name in enumerate(("fold", "wing")):
            lines.append(f"    static void {name}(String ink, String paper) {{" if java
                         else f"\ndef {name}(ink, paper):")
            if edited:
                lines.append("        // 折纸" if java else "    # 折纸")
            for i in range(5 if shared else 8):
                first = "ink" if i % 2 == 0 else "paper"
                if edited and i in (1, 2, 6):
                    first = "paper" if first == "ink" else "ink"
                expr = f'{first} + "{name}{i}"'
                line = ("        " if java else "    ") + f"caption({expr})"
                lines.append(line + (";" if java else ""))
                # Shared rules revisit each capture. Mixed rules partition sites.
                rules = range(4) if shared else ((0, 1, 2 + index, 2 + index)[i % 4],)
                sites.append((expr, rules))
            if java:
                lines.append("    }")
        if java:
            lines.append("}")
        raw = files[path] = ("\n".join(lines) + "\n").encode()
        cursor = 0
        for expr, rules in sites:
            call = f"caption({expr})".encode()
            start = raw.index(call, cursor)
            cursor = start + len(call)
            for rule in rules:
                arg = _span(raw, start + len(b"caption("), cursor - 1)
                records.append(dict(_span(raw, start, cursor), file=path,
                                    language="Java" if java else "Python",
                                    ruleId=f"ribbon-{ext}-{rule}",
                                    metaVariables=dict(single=dict(X=arg))))
    return files, records


def cases():
    workloads = {}
    for name, shared in (("shared", True), ("mixed", False)):
        before, old_rows = _snapshot(shared, False)
        after, new_rows = _snapshot(shared, True)
        workloads[name] = (before, after, old_rows, new_rows, _plan(shared))
    return workloads
