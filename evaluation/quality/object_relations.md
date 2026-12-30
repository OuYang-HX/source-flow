# Optional Java object relations

A standalone supplementary fact for the state immediately after an exact Java statement or return. It preserves the existing `object_paths` query, five-Boolean row limit, original caches and public response. Use `view.at(file, start, end, facts="object_relations")` for the [public query](projections.md) as of 0.30. This query changes no rule.

## Calling the direct API

```python
from jstring import object_relations
from jstring.structure import enclosing

node = view.evaluator.exact_node(file, start, end)
unit = view._unit(enclosing(node), view.evaluator.language_of(file))
answer = object_relations.describe(view._ensure_flow(), file, node, unit)
```

Resolve a valid node before this call. The optional keyword `max_work` can lower the existing 16,384-unit budget. Unknowns retain reasons and expose no partial census. A complete result can still have individual references with unknown allocation identity, including null or unresolved inputs. A pair containing any such reference is unknown. The premise is valid Java, ordinary single-threaded evaluation, independent Boolean inputs and normal completion through the selected statement. This fact makes no claim about a real execution outside that model.

## Projection, sharing and evidence

1. The existing object interpreter validates the class, expression vocabulary, local bindings, call targets and IR. The root graph must be acyclic. The original limit of 16 plain parameters is retained. At each block a forward may-analysis tracks which initial Boolean definitions can still flow to reads. At joins it takes the union. Each action accounts for reads before killing a definition at an unconditional direct bind. Propagation stops after the selected block or at another exit. Consequently a read on an infeasible edge can still conservatively keep a flag active.
2. Projection is established before creating a valuation set. At most five Boolean initial values may remain. An unexpected runtime observation of a discarded initial value aborts the query. The remaining domain fits in a 32-bit set, one bit per projected assignment. No full Boolean product is materialized. On an actual read of a retained initial value, the block interpreter preserves exactly the assignments that agree with the least current assignment. It follows ordinary Java short-circuit and call evaluation inherited from `object_paths`. Any remaining assignments are considered from the original block state, with separate field maps.
3. At a join the root evaluator compares the entire local environment, complete live heap with receiver identities and field values, and path-specific storage and call counts. Only equal states share later work. The input sets survive the join so that re-reading a flag retains its correlations. Nested calls use concrete actuals and the existing bounded call interpreter. Each top-level query owns its own working state. There is no additional report cache.
4. Observation groups combine equal **visible local allocation vectors**. At the observation they do not assert that unobserved field values are equal. Fields are represented by the original read/write and declaration evidence. To inspect a field identity, select a point after an explicit field read into a visible local and verify the field declaration and the resulting local identity. There is no general projection of arbitrary heap paths.

The ascending `ordinal` entries in `inputFlags` and `ignoredFlags` locate the original Boolean declarations using zero-based Boolean positions. An ignored item also states why its initial value was excluded. For projected assignment `i`, bit zero is the first active flag. Bit `i` of `groups[].valuationSet` records membership. `projectedWitness` is the group's least assignment. `fullWitness` puts its bits back in their original Boolean positions, with the ignored bits set to zero. Counts multiply by two per ignored flag. The top-level `projectedCombinations`, `fullCombinations`, `reachingProjected` and `reachingFull` distinguish total inputs from arrivals. These counts cover Boolean choices only.

Map `variables[i].declaration` to a source location and `groups[j].objects[i]` to an allocation ID. Each allocation has a file, exact UTF-8 span and call context. Pair endpoints are variable slot IDs, not indices. A complete pair is must, distinct, may or unknown across the reaching groups. Multiple predicates must be checked on the same group when correlation matters. No per-valuation `paths` array is produced.

Existing bounds remain at 64 slots, 32 heap objects, 64 heap fields per state, call depth five and 64 invocations per path, 96 allocation entries, 96 call links, 128 field sites, 256 visible pairs and 32 projected combinations. Syntax limits, access checks, signature verification and the existing expression depth limit are inherited. Root transfers, IR projection, state copies, state keys and pair projections are charged. The state frontier is bounded by the 32 assignments. The worst case still splits all 32 ways. At most one state per input reaches a block. Unsupported access, stale snapshots, cycles, excessive work or absence of a reaching input leave the relation incomplete.

## Independent frozen exercise

The original Python package is copied from invoke28. All source snippets are inert hand-built drawings. None is compiled, executed or imported. The protocol and input ledger were locked before the old responses and implementation. The registration digest is `ca8bddb2eac122acb94bc29f7502461b315781030dffecc2facb337792490a89`. The first candidate SHA-256 is `ecd9791444d96ca371f93202fe3582a65e290cad2523118e30206d0b0c8ed65a`.

| Hand-checked selections | Count | Original exact | Supplement exact |
|---|---:|---:|---:|
| Local copies and choices | 13 | 13 | 13 |
| Field states | 7 | 7 | 7 |
| Calls and constructors | 4 | 4 | 4 |
| Projection | 10 | 1 | 10 |
| Shared states | 6 | 2 | 6 |
| Total | 40 | 27 | 40 |

The 13 earlier unknowns comprise eleven original Boolean signature limits and two work limits. All 11 static exclusions and nine budget guards were declined. Three old control responses are descriptive only. The old fact accepts a containing statement and has no custom work option. No old response changed. All 60 reports matched their own reverse replay apart from timing. The 207 projected positions represent 197,524 Boolean assignments by multiplication. There were 206 reaching positions, covering 197,522 full assignments. They gave 125 visible groups and 21 state joins. The highest observed charge was 3,783. Nine additional unit tests include 32 new branch/heap combinations with 256 input rows checked against closed formulas and the old path evidence.

A process-CPU sample on one low-priority core used Python 3.13.5, tree-sitter 0.25.2 and tree-sitter-java 0.23.5. It excludes inspector construction, with modules loaded before measuring. The summary takes per-query medians over three fresh inspectors and seven repeats and reports their median and nearest-rank p95 across the 40 modeled selections, in microseconds.

| Operation | Cold median | Cold p95 | Warm median | Warm p95 |
|---|---:|---:|---:|---:|
| Existing public paths | 832.28 | 4931.48 | 46.84 | 78.51 |
| Direct supplementary fact | 924.68 | 2306.78 | 465.24 | 1674.69 |
| Existing fact then supplement on unknown | 1026.24 | 4938.21 | 57.48 | 1730.63 |

The old result cache benefits repeated queries, including cached refusals. The new typed call recomputes its working state. In two long controlled frames the old cold medians of 50.985 and 52.356 ms ended at the work limit. The direct supplement completed in 9.312 and 10.545 ms. A caller trying both sequentially still pays for the abandoned work. No general speed advantage is claimed.

## Post-lock appendix

An additional authorized drawing exercise was opened after the candidate, independent responses and tests were sealed in `protocols/before-appendix.sha256`. The hash-pinned supplier files are listed in `protocols/appendix.py`. That script reads literal template fragments as inert data. It runs no provider module, selector, Java example or official scoring code. No candidate or independent scoring edits followed unblinding.

For this check only, the old public point request remains `object_paths` at the exact final return. A second typed call at the same node produces `object_relations`. The appendix matches the four requested declaration positions, both read positions and their field declarations, and the allocation positions in the same group after both stores. The additional requirement compares distinct layers and equal marks on the same board. The namespace and identity requirement must be supplied externally. Missing either leaves the contract undecided even with complete reference facts.

The old point query resolves eight of nine directional cases. The extra observation resolves the remaining six-flag case by proving five flags unused, then checking two projected combinations representing 64 full inputs. The same-row condition holds for 32 of them. Four positive and five negative decisions agree with the paper ledger, while both missing-contract controls remain undecided. This appendix changes no original score or denominator. It does not measure external selector coverage.

## Replay

Use the unpacked package, a clean invoke28 tree, its matching Python executable and a fresh private directory. Supply absolute paths. Omit the fourth argument to skip the separately authorized post-lock appendix.

```sh
taskset -c 2 nice -n 15 sh protocols/check.sh "$ORIGINAL" "$PYTHON" "$NEW_OUTPUT" "$APPENDIX_QUALITY"
PYTHONPATH="$NEW_OUTPUT/optional:$PWD" taskset -c 2 nice -n 15 "$PYTHON" -B protocols/replay.py bench "$NEW_OUTPUT/new-times.json"
```

The archive contains the unmodified ledger, independent score, per-query `result/summary.json`, complete raw forward/reverse records, timings, focused tests and the separate appendix. The checker copies the original package into the supplied private location and replays from there.
