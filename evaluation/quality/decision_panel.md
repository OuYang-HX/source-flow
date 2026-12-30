# Classroom decision probes

The registration in results/decision_panel/registration.json fixes the sources,
requests, labels and presentation order. All source snippets are inert data.
Coordinates are half-open byte ranges following a multibyte comment.
There are 38 distinct IDs including one intentional recovery replay.

Python, JavaScript, TypeScript and Java each contribute a decimal literal
for syntax and value, a suffix inside that literal, a Boolean parameter,
its nullable variation, a 17-entry contract, 31 nested Boolean negations
(depth budget 24), and an observation of an unknown parameter's value.
The remaining probes cover malformed Python, absent file, invalid UTF-8,
unrecognized fact, malformed contract and recovery. No SQL is sampled.

The fixed labels cover 13 solved, 11 invalid_input, 4 unsupported,
4 exhausted and 2 invalid_source probes. Four observations admit
indeterminate, unsupported or exhausted and are counted separately.
There is no fixed indeterminate recall estimate. Each ID is presented
once alone, once in a mixed list and twice in a repeated reverse list.
Each mode receives a fresh inspector. Replays measure consistency and
do not add independent examples.

After freezing the candidate, call collect(Inspector, Request, path) then
score(path) with a fresh pathlib.Path directory. The former writes raw.json,
the latter writes score.json. Files are exclusive. Exceptions and missing
responses count as failures. Extra rows fail the length gate.
Reason retention uses four presentations per fixed ID. Conformance checks
all 152 presentations, including the requested file, offsets and complete
flag on returned facts. Full row agreement compares 114 batch responses
with their individual counterparts by canonical JSON including the reason.
A repeated wrong answer can agree. These checks do not independently
validate the entire fact payload. Passing requires all gates.

Run the harness tests from the project root with
`python -B -m unittest discover -s tests -p test_decision_panel.py`.
Artificial responses test the scorer only and are excluded from results.
