"""Hand-labelled drawing captions. Digits follow left, then right.

None is an unavailable caption, distinct from the JSON text null.
Only the root ink field participates in the staff palette comparison.
"""


def cards():
    return {
        "calibration": (
            ("loose-comma", "json-syntax", '{"paint":"ochre",}', '{"paint":"blue"}', "10"),
            ("missing-colon", "json-syntax", '["pen","pad"]', '{"brush" "reed"}', "01"),
            ("plain-chip", "json-syntax", '"amber"', '3', "00"),
            ("empty-trays", "json-syntax", '[]', '{}', "00"),
            ("veiled-paint", "json-syntax", None, '{"dye":"lime"}', "?"),

            ("brush-bundle", "json-object", '["brush"]', '{"brush":"thin"}', "10"),
            ("leaf-name", "json-object", '{"paper":"leaf"}', '"leaf"', "01"),
            ("paired-jars", "json-object", '{"jar":"red"}', '{"jar":"gold"}', "00"),
            ("bare-palette", "json-object", '{}', '{"colors":[]}', "00"),
            ("unfinished-tip", "json-object", '{"tip":}', '{"tip":"fine"}', "?"),

            ("studio-ink", "json-reserved", '{"ink":"staff"}', '{"ink":"rose"}', "10"),
            ("upper-band", "json-reserved", '{"ink":"sand"}', '{"ink":"STAFF"}', "01"),
            ("near-label", "json-reserved", '{"ink":"staffed"}', '{"ink":"staf"}', "00"),
            ("warm-wash", "json-reserved", '{"ink":"gold"}', '{"ink":"copper"}', "00"),
            ("missing-ink", "json-reserved", '{"tone":"staff"}', '{"ink":"blue"}', "?"),
        ),
        "heldout": (
            ("doubled-dot", "json-syntax", '[1,,2]', '{"dots":[1,2,]}', "11"),
            ("extra-strip", "json-syntax", ' {"rim":true} ', '"red" "blue"', "01"),
            ("quiet-page", "json-syntax", 'null', 'false', "00"),
            ("nested-swatches", "json-syntax", '[{"tile":2},null]', '{"wash":[true,0]}', "00"),
            ("hidden-jar", "json-syntax", '{"jars":[1,2]}', None, "?"),

            ("paper-flags", "json-object", 'true', 'null', "11"),
            ("wrapped-panel", "json-object", '[{"frame":"oak"}]', '{"frame":["oak"]}', "10"),
            ("nested-dyes", "json-object", '{"pot":{"ink":"teal"}}', '{"tray":[{},{}]}', "00"),
            ("spaced-grid", "json-object", ' { "grid" : 4 } ', '{"edge":null,"dots":false}', "00"),
            ("torn-corner", "json-object", '{"corner":1}', '[{"corner":2}', "?"),

            ("mixed-lettering", "json-reserved", '{"rim":"tan","ink":"sTaFf"}', '{"ink":"Staff","size":1}', "11"),
            ("inner-stamp", "json-reserved", '{"ink":"slate","jar":{"ink":"staff"}}', '{"ink":"stAFF"}', "01"),
            ("padded-tags", "json-reserved", '{"ink":" staff"}', '{"ink":"Staff "}', "00"),
            ("other-fields", "json-reserved", '{"Ink":"staff","ink":"grey"}', '{"ink":"silk","tip":"STAFF"}', "00"),
            ("array-paint", "json-reserved", '{"ink":["staff"]}', '{"ink":"staff"}', "?"),
        ),
    }
