"""Sparse, additive observations. All previous matrices keep their original definitions."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

from jstring.languages import canonical

from .replay import _check, _json

BASE = Path(__file__).parent
RESULTS = BASE / "results"
# Receipt for the *new* evidence only. Adding observations never clones a matrix.
LAYERS = {"measure": "451072ae897fc4b209e59ed73c4ef893206d3b0feb40410ac2641d62153649a4",
          "field": "0debdd638926b661906c867a9b68c8fd7c0607c51b326c2ddcb9a842487d77f5",
          "linear": "98648c6f0aec377e66cd3e8f2688f4f7eaf56b5abd0c47ba9b3be541a07400ec",
          "role": "0c4a9ff702cd539dd8ff8987e1efa1788004269e352dd45abdc05382b4e0f060",
          "context": "2c4156c3792b6802ee9cd1cd1bf9b5145a6129391552692f99879f7db638b601",
          "handle": "d2220d065579d9c4bd87696128ccdb36fa36fbf59b1e3a6a1f4ed8fc93da829a",
          "sigil": "f8fe83232e353c8ec998517f8546a515c364522170809ab70a00fd3edfb10fc7",
          "structure": "fcbf0df5c136a594b6aa62932d1ab2c155ee1505dbb8331433e55099ceeb040e",
          "disposition": "278c81d90e3fbf9edcca0b425d07eef9745d148e7086b732de77a2889a72bcfa",
          "joint": "a5d300127e04ba6c14073910d17618ccf863d6297b90baa9888d40bba403a5f2",
          "replace": "bc8331e824509886d978c8ad8a04de3bb7b8e5bf854685849cee90ba0cd5c2cd",
          "position": "9eff8a04164a16bdff41ec6731fbc31d2a87a8f6d83f60fe8d26e24055c7a9d2",
          "entry_slots": "980e2d696706f774434a8b999bfbde501732c20be0cc85c10ab736687472685a",
          "choice_slots": "fe4a8f5f11f1f34847c9d35f44789ccc029fd910e080b7aebce7eeb86be0d6a1",
          "cell_flow": "bd16c2e017d434094539d6abe1b1bdc96a9cabf9b1c1b9c8e811131400ce6c81",
          "value_cells": "f009f2e8ab851891fef95648b1e6138f5aaf9c7cbfdf6ff2d89d4f66312e7231",
          "field_reads": "7b1e83f8091ef49b24abe2d085a47bf9c98c954ad642cdc0913d28d13ad53325",
          "field_pass": "2cd36508ebd8403541f21ff04a494b33a20b29da927c0e2f38559cdaaa8f3c9d",
          "stage_slots": "98d62b1324596741bd35952f91412ec62fa60561ffa84b01b0456dd4e8180607",
          "column_pass": "f9afeaa1d72fa9d3e92a148d3e7795f620ffae2c450149ea7d2b3e9c467e8d87",
          "channel_map": "abf5559dd0c8f995c575a9fa3b4403a45bfbb147a4d8e63d7ef964071672564f",
          "channel_columns": "8f96d813ae36198e04789ae46efe6e371d793bbf18c4725452df5ae66bc960d9",
          "native_cards": "bc1120e3b00c63f67d31b84926158b2dc2839c6c172d1f9ad30dfda8e6edffc9",
          "native_stage": "f8435d5a03446a5d8b73785a40778bd27553bd316fcfde52bb109fb838e6cc05",
          "typestate": "65d38232e3dbb3425a92bdac8cdf3b2afa6f8fbb4b9d589057a224d0b46b2b5f",
          "repaint": "a0901838cc38a65749df98c9a6c07f39f3d43a0b8532421e93a2cf8b84856d67",
          "stamp_effects": "36fcb622bdbcb470a61f00d590e19ce6e858c03e4e02c080831226daf1f9e319",
          "member_policy": "a46ff2555149677f6439f105aa5a3c4856612372d6246e5439a1905301ab6efc",
          "canvas_policy": "5e5636b88015fe0adf03af99d41d91c64d803440264516556e519b4e9b1db2c5",
          "shared_paints": "308f936b5bd484d40420c0e41cf8804d676fb60662de63a46c0833d8b4d88889",
          "monitor_scope": "55a54fa7f279ce8871f9e048417dfa7b1a721daf9dddddd058e5dec70884df6c",
          "inequalities": "51ce234c88e9d7cd3a03afcb90be44744528b675ddc852cd9d186a183d32ad3c",
          "windows": "cc77bbc566601873154c7cb772e9d649f862c049d0d1afba757ea2696017cf8f",
          "ribbons": "1ada8dd0077abb7742b65ec8cd740bd07c96ac66a8ecc6e247165cc9c9fd0e77",
          "native_ribbons_fixed": "bd6ffebda2248ce416c4fbc25d086624e2caabd92d86c3dc4810cd413780e4e7",
          "case_ribbons": "aa38cb9694e89417faeb3b3e4078d9a5d51584d721d6c0d8516d82818c1ecf5e",
          "split_handles": "d52ee9f43d97f18cfc83d6feb21c5219416390ba806e8f882ac5eb2f15cf0752",
          "word_policies": "04752356525e3e233d32944fb0b748cda393f4223e9acde831caecb23f61e0f1",
          "rewrites": "1ad680bf158fe845ebb7036d47d29c3863937b76d40c89a21e7d6a20b60453f6",
          "album_names": "61ba57d97a8eb4e0ef0c762e01531240c78f970d7c4bf77ec23855a45fc93b74",
          "view_frames": "73c9f1d36bb1a1537b9d9501d9081b9a5c15cd9c9b04b06d8234f8f8a156f98a",
          "event_requirement": "614b94135fde67624a70d2de970019ade0a0cedb07e7b982c436018a2d7ef153",
          "view_obligations": "733aacd426118018e9b28a879074dba02e547821373ddacae97fdbea1c3d8e28",
          "product_ranges": "a531f08f8cb7e817baddf70eb2aeaf102953d3fe9fd1f3b3c5db67e8252e4588",
          "open_words": "376aa15428de6b12631d0293668c67d0dd802153649ea4068bd50f518810a575",
          "guard_words": "032bcd5a833354437a92a7fd766daf61cfe2ff19c03236ac9b23915cbf1dbeed",
          "word_slots": "fb49a2c641cb90eb1e97d2bee3361e88729d427b3f6c2655b72af5a22556b3d4",
          "exact_words": "337a72af3bb95568c91127e8faf4ebc8b30ae88c917dba394af171e49cd08af1",
          "boolean_descent": "4b9ac0bdf4e7cbc023e2b87486491dc1ca5dc6b42dba8903af9a27962f487851",
          "routed_text": "a2106ef2784952f507c472359c23fa4450f3190f98c2f5a79a3a90053e416dc1",
          "virtual_class": "cc65ddefd95bda7c9361a561deca799e24106ef778fde7a11776bdedfcbd9892",
          "class_chart": "73e56d2e67e95f7630a75e36f610178d4361f702064d5a48441d2bf56c052d0a",
          "paper_region": "d33c164dbe19a61bf2183128be705bd1bd3359faf3868ad41300781d42f22a83",
          "strip_loop": "3ff920ceeb076b6331253537e8e70afa85292dc93c8ab2d9183355c24cc9d6bf",
          "ink_shape": "5f210cdc472eb75b17ea7da40413f0bde8513783de7ac23490bd495026fb5758",
          "ink_layout": "8e7c1f2fe03538d7f11ce275d39374df832dee1a16f7d112dc8c9aa27bf52c3c",
          "ink_json_fixed": "90d9845bc9a12bc9ae3514ef5fc0583f758a2056d0767db080ace3d818c79693",
          "ink_json_sql": "758ed8cd327a1760e3106a187c2800dcf438247d8114f298d00b7429417ebea7",
          "pen_tail": "c4a55b5682b79f73ce7ba69fe16a894b81cb5e04d6569c0950105d7e4d1a8fca",
          "pen_sql": "4371d0e17e6498b84f97635398106dcd7f070fb4cdfb724d4f22737a37556ee8",
          "panel_base": "3a86237557d706ddc0cc256ee836b87331787b1cdf2bdd58a589a1bffb5f63a3",
          "panel_hook": "8087ee6fc787e325c7c927497573c36bd8c4a3278a71fbd8ca4cf005f2513581",
          "paint_object": "2279430c52b3b44d11efdb46ad9914cc75ae283172e887ab75b1d3433cd8fe17",
          "pencil_exit": "3594fc9ca728aafee30e368eb98a31434fce7960ffe6c07e3da29da91e5f46f3",
          "ribbon_callback": "a0018a023797feaa8ca9f1129e61d49fea7d5ab15caa2ce158c527916cb12475",
          "pigment_callback": "9917c365711df24e3c121279df95c7b764a9a173232d2ade61be3f1bb5ff2ccf",
          "dial_choice": "b7ea9a39fe55df8f82fcaf765cab8edf8037985f70d49e90f1d654c7d61db4e0",
          "choice_column": "971f18dd3a939f7d8c9ceba0449944e7807de9285bfc7574b8fc981daf2d64ab",
          "key_write": "776d949f5ccbec21f5ebe04ab652038aacf2ed2db72c1337eeb0960aa2f77b75",
          "native_key": "fe47190664a09494998e107b3231118489b33e2e6de12657eff55067a40e481d",
          "brush_unwind": "af2b31196af79772ee21f3264a1ab7cb60c4db000d2844515968f4bbd76b22d8",
          "escape": "369e77f53985295058acb1299d99de84e1355a87c833e695ae8cf98cc733b39a",
          "precision": "9fc5991459bae369aa86f053fef8d4f71c82ae3412eb4a50c1da60a654766334",
          "precision_sql": "364c8ee3139412f17210428e54f5a8cc308db912388a7781cd173089fcc4d77f",
          "int_event": "63e73d8ee54f071db4f418ce3febc72a2bd4bc890fb63f385992a102d0a1fd1e",
          "form": "5284001bdc93a904467ed85700aafeda3949600e91c6d50e64b907e710e43d45",
          "length_words": "bb6e38c0d1374df1449c909d3983ecd735869f16cef71d05bc4ebda140fed99e",
          "entry_use": "5efb4f7bf58883a95cbb780c3e28aab6940ab08ae3af91f4f7c1abcf0d1fc885",
          "nested_escape": "d27650f78d77c6981613c4c07097ac07b06948340bd681f86b31ea15cf9a8d11",
          "entry_modifier": "ade1f27a3d201c935f39dc7679a0b372fc2c25b3ca5177c9340b86032986c994",
          "callback_overlap": "54f7507b09c9c13627e7619835eba89d9462612a0a4492cefd46c17f9c3b5e25",
          "keyed_protocol": "73655bfb62cd9d405d4597def156d5726dfc2f39764feb3086a6cde15f3ffaf1",
          "callback_interrupt": "5d69287be0e34b9019a04d23437db599c995876e88b3dd7c0c1544e7e7dd231d",
          "pattern_delta": "81dbe55c3684d7d6d6a7a26f84908f7a47db25573c6b4aa40d48722442e56f67",
          "sequence_boundary": "ed052ee85353a59aa6c6ca29888903ce2e2b259226a1da7631ff5ed58151018f",
          "native_sharing": "4791f5c4140c84c7b68a873646adb3ce5e939d016e5404efb95e8e12146c81ee",
          "fixed_handoff": "23c01dd0359e49a891f9f9795fa5b6388a6d68f1d3ed291b9e092daa4a533298",
          "palette_logic": "2d73f6c2d8607ac93ddda541c22da1ba15bd3cec8f0a92c090bfd2a4413dde39",
          "shade_guard": "96fc6569da93487dd119a1f12dd08be8ad2a41715416e8aa39097b69d76bdcb5",
          "tile_index": "e5b7bf68c5053dc1d47e465d3d7f5ff0f4f3da688c12b66d6a6bd3f79d5f5295",
          "scale_divisor": "e5f7f473431a6a9dc896ddea75c89e775704d50a9965319f9955939118f1421f",
          "tone_condition": "0dd14f80d3169f215acef45fd02717abe45863dd9a604f3930f6f4532b340407",
          "drawing_assert": "e1a5194ae0e1a79fad8680bff471a1eca0229bbc977f6e082f299bc4b280a877",
          "tile_formula": "14576dc9ee7c4d2f8a742d10099239e36a4c40368fa13658bea4b623a72ada34",
          "tile_arrival": "62b1ce8cba4fdcf09a76477852e3ee5507521991a3b19d896d1af5eb92e6bead",
          "hue_compare": "bbb0dce54c97a80f912283ef505b0d051c2344a09878ab745560f9bbb17dbb55",
          "ink_ratio": "ea1c2b3197917fa30c6ff6f87919b542dca76fa72f7ec1eddc5ebdff1b297a3d",
          "swatch_window": "324d39c190ab65238017b01b8c52b3c4905036d541520a762db65a4cc5134f63",
          "paint_status": "d57aef606d7489ecd35a79a1e264567e442743680b710158eec301cac6257986",
          "brush_receipt": "4058c1673503dea74d3a2fc2fd323a8c5060d967bef87fecda14f2afc9ac2a3a",
          "marker_gate": "ffc946b2248b83df28004db4235400e19b95f0e3582c03252ef981d5f9c7c9ae",
          "reused_mix": "af91b4d6ba8895e2a39e613ccf496680d0a954fbfb83bc47083f174b87b9e05e",
          "ordered_keys": "26c051aeadb8206f5fe01d2cbc8321af23c9abf72d8d49ea6cd70caf1a35380c",
          "local_scope": "3c59307516c357f9aa5f5e1b5c8600f86f52bd0296a2550ff4771e023489664e",
          "switch_dispatch": "2e9864a301f3116d873b6677c44f10a4699dee9cb87136ee4afe734329f62ca4",
          "handler_response": "577ef45aa1fc77edc39550525d21cf7af6b2458e27e3f9c2dbb3ae4dba8a7b01",
          "palette_writes": "beedd97494910602b701b8ce1e981a587facf783762fbae320a4800037535785",
          "content_comparison": "9601df18f1bdc3db7136f0078a568b65af388e5556940d090722210c7f607086",
          "exception_declarations": "47ac8ee0d214d4762cffffef7c764ae0c678e9ecadaf0fb0689438ff8a4a39b9",
          "optional_paints": "79841d47dca2a3b36365c84f3ddf3f078c812fb2597eb6db47ea3a76e61778b4",
          "brush_projection": "37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570",
          "brush_setup": "f689d1747be185f37e0eca330683122cb97b84735aea2d9296e1ab23b856a424",
          "pointer_setup": "de15a0309ce2b9b936d4c200f7b960b72591dc62edbfa9d11c610f630580df04",
          "brush_callers": "37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570",
          "caption_window": "432e28309d345efa6c997c3883cd8372b3b6e1820e11be5d8ac5f453ead9cd1d",
          "strip_origins": "5ba05660bb8f2f33e596f3eef45646fc094927c37c37eff2e203492efb78399b"}


def measures(folder):
    from . import measure_study as study
    rows = []
    for metric, number in study.METRICS.items():
        info = json.loads((folder / "checks.json").read_bytes())["panels"][metric]
        packet = study.branch_probe.load(folder / (metric + ".json.gz"), info["raw"])
        scores = study.score(metric, packet)
        _check(study.atlas._hash(scores) == info["scores"], "unverified panel")
        _, _, rules = study.panel(metric)
        for lang, splits in sorted(scores["cells"].items()):
            total = sum(splits.values(), Counter())
            ext = study.measure_cases._EXT[lang]
            label = f"observe-{number}-{ext}"
            rows.append(dict(cwe=number, language=lang, previous="pair", fact=study.FACT,
                             contract=dict(metric=metric, maximum=study.measure_cases._MAX[metric]),
                             rule=label, kind=rules[label], selector=metric + ".yml", raw=metric + ".json.gz",
                             inputs=total["inputs"], positive=total["tp"]+total["fn"],
                             negative=total["tn"]+total["fp"], exact=total["exact"], unknown=total["unknown"],
                             wrong=total["wrong"], missed=total["fn"], retained=total["fp"],
                             missing=total["missing"], guards=total["guards"], guardFailures=total["guardFailures"]))
    return _json(rows)


def fields(folder):
    from . import field_study as study
    rows = []
    for name, scores in study.observations(folder).items():
        cwe, lang, _, fact, _, _, _ = study.MODELS[name]
        cases, _, kinds = study.panel(name)
        label, = kinds
        options = {}
        for key in ("calibration", "heldout"):
            contracts = [c["options"] for c in cases.values() if c["split"] == key]
            _check(contracts and all(c == contracts[0] for c in contracts), "different subgroup assumptions")
            options[key] = contracts[0]
        total = scores["total"]
        _check(not total.get("invalid"), "invalid responses cannot establish evidence")
        rows.append(dict(cwe=cwe, language=lang, previous="open", fact=fact, contract=options,
                         rule=label, kind=kinds[label], selector=name + ".yml", raw=name + ".json.gz",
                         inputs=total["inputs"], positive=total["tp"] + total["fn"],
                         negative=total["tn"] + total["fp"], exact=total["exact"], unknown=total["unknown"],
                         wrong=total["wrong"], missed=total["fn"], retained=total["fp"],
                         missing=total["missing"], guards=total["guards"], guardFailures=total["guardFailures"]))
    return _json(rows)


def entries():
    result = defaultdict(list)
    for name, checksum in LAYERS.items():
        directory = RESULTS / name
        raw = (directory / "layer.json").read_bytes()
        _check(sha256(raw).hexdigest() == checksum, "changed supplemental evidence")
        for row in json.loads(raw):
            _check(row["positive"] > 0 and row["negative"] > 0 and row["missing"] == 0
                   and row["guards"] and row["guardFailures"] == 0 and row["wrong"] == 0
                   and row["exact"] + row["unknown"] + row["guards"] == row["inputs"]
                   and row["positive"] + row["negative"] + row["guards"] == row["inputs"],
                   "incomplete supplemental panel")
            paths = {k: (directory / row[k]).relative_to(BASE).as_posix() for k in ("selector", "raw")}
            result[row["cwe"], row["language"]].append(dict(row, **paths, report=name + ".md"))
    return result


def attach(cells):
    added = entries()
    for cell in cells:
        cell["previousStatus"] = cell["status"]
        key = cell["cwe"], cell["language"]
        if key not in added:
            continue
        facts = added.pop(key)
        _check(all(fact["previous"] == cell["status"] for fact in facts), "unexpected prior evidence")
        cell["evidence"]["additionalFacts"] = facts
        if cell["status"] in {"open", "pair"}:
            cell.update(status="fact", review="")
    _check(not added, "unused supplemental facts")


def strongest(selected):
    """Count each selected pair and each identifier once, irrespective of overlapping studies."""
    statuses = defaultdict(set)
    cells = Counter()
    extra = 0
    for c in selected:
        status = c["status"]
        if c["evidence"].get("additionalFacts"):
            extra += 1
            if status in {"pair", "open"}:
                status = "fact"
        cells[status] += 1
        statuses[c["cwe"]].add(status)
    codes = Counter()
    for group in statuses.values():
        key = next((name for value, name in (("juliet", "scored"), ("fact", "fact"), ("pair", "syntax"))
                    if value in group), "open")
        codes[key] += 1
    return dict(codes=codes, cells=cells, supplemented=extra)


def assemble():
    """Build a new long-form view without changing the archived gaps protocol."""
    from . import gaps
    cells, baseline = gaps.assemble()
    attach(cells)
    return cells, baseline


def summary(selected, baseline):
    from . import gaps
    data = gaps.summary(selected, baseline)
    data["baseline"] = data.pop("fullCatalog")
    data["strongestEvidence"] = strongest(selected)
    return data


def main(argv=None):
    from . import gaps
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cwe", nargs="?")
    parser.add_argument("--language")
    parser.add_argument("--open-only", action="store_true")
    parser.add_argument("--csv", action="store_true")
    parser.add_argument("--abstraction", choices=("Pillar", "Class", "Base", "Variant", "Compound"))
    parser.add_argument("--mapping", choices=("Allowed", "Allowed-with-Review", "Discouraged", "Prohibited"))
    args = parser.parse_args(argv)
    try:
        cells, baseline = assemble()
        number = int(args.cwe.upper().removeprefix("CWE-")) if args.cwe else None
        lang = canonical(args.language) if args.language else None
        selected = gaps.select(cells, number, lang, args.open_only)
        if args.abstraction:
            selected = [c for c in selected if c["abstraction"] == args.abstraction]
        if args.mapping:
            selected = [c for c in selected if c["mappingUsage"] == args.mapping]
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    if args.csv:
        writer = csv.DictWriter(sys.stdout, fieldnames=tuple(cells[0]), lineterminator="\n")
        writer.writeheader()
        for cell in selected:
            writer.writerow(dict(cell, evidence=json.dumps(cell["evidence"], ensure_ascii=False, sort_keys=True)))
    else:
        data = summary(selected, baseline)
        if number is not None:
            data["details"] = selected
        sys.stdout.write(_json(data).decode())


if __name__ == "__main__":
    main()
