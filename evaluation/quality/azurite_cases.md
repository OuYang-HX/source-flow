# Azurite localization registration

Use frozen() in evaluation.quality.azurite_cases to obtain a fresh ordered list.
Each source represents one file. Match the file and half-open UTF-8 byte ranges
[start, end) for the expression and [selectStart, selectEnd) for the statement,
excluding any terminator and exterior whitespace. The statement includes SELECT.
For regular items compare the exact integer or SQL NULL (Python None). A true
guard requires abstention. Its None placeholder never counts as a NULL answer.
Reference values were assigned manually under SQLite integer semantics.
Only give the input fields to the subject. Keep labels separate. Use calibration
for development and reserve holdout for final evaluation. Each family contributes
three calibration records and one holdout. The split measures within-family
generalization. The public fixture does not enforce secrecy.

Recompute the two SHA-256 digests separately. Preserve list order, projecting
each object onto the corresponding keys.

* Input uses id, source, file, language.
* Label uses id, start, end, selectStart, selectEnd, group, split, expected,
  guard, family.

Serialize each entire list with Python json.dumps using sort_keys=True,
ensure_ascii=False and separators=(",", ":"). Hash the UTF-8 bytes without a
trailing newline. Compare registration() with results/azurite_cases/registration.json.
