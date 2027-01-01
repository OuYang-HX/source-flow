"""Hand-labelled pairs of drawing documents. Bits follow left, then right."""


def cards():
    return {
        "calibration": (
            ("double-ink", "json-duplicates",
             '{"ink":"red","ink":"red"}', '{"ink":"red","paper":"rice"}', "10"),
            ("twin-dots", "json-duplicates",
             '[{"x":1},{"x":2}]', '[{"x":1,"x":2}]', "01"),
            ("nested-tone", "json-duplicates",
             '{"tone":{"tone":"gold"}}', '{"tone":"gold","Tone":"blue"}', "00"),
            ("plain-brushes", "json-duplicates",
             '["reed","reed"]', '{"brush":"reed","pen":"reed"}', "00"),
            ("open-tray", "json-duplicates",
             '{"tray":["blue","green"]', '{"tray":[]}', "?"),

            ("changed-wash", "json-first-last",
             '{"wash":"blue","wash":"grey"}', '{"wash":"grey","wash":"grey"}', "10"),
            ("paper-grain", "json-first-last",
             '{"grain":1}', '{"paper":{"grain":1,"grain":2}}', "01"),
            ("matching-tips", "json-first-last",
             '{"tip":null,"tip":null}', '[{"tip":"round"},{"tip":"flat"}]', "00"),
            ("returning-hue", "json-first-last",
             '{"hue":"sky","hue":"rose","hue":"sky"}', '{"hue":"sky"}', "00"),
            ("unfinished-stroke", "json-first-last",
             '{"stroke":3}', '{"stroke":3,}', "?"),
        ),
        "heldout": (
            ("layered-tiles", "json-duplicates",
             '{"tiles":[{"dot":{"x":4,"x":4}}]}', '{"tiles":[],"tiles":[]}', "11"),
            # Even a discarded middle layer contains a duplicate key.
            ("hidden-rim", "json-duplicates",
             '{"rim":[{"edge":0},{"edge":0}]}',
             '{"rim":{},"rim":{"edge":0,"edge":1},"rim":{}}', "01"),
            ("separate-wells", "json-duplicates",
             '{"red":{"fill":2},"blue":{"fill":3}}', '[[{"fill":2}],[{"fill":3}]]', "00"),
            ("lettered-pens", "json-duplicates",
             '{"pen":"ink","Pen":"chalk","PEN":"reed"}',
             '{"pen":[{"pen":"ink"},{"pen":"chalk"}]}', "00"),
            ("broken-grid", "json-duplicates",
             '{"grid":[{"row":1},{"row":2}]}', '{"grid":[1,,2]}', "?"),

            ("wet-pigment", "json-first-last",
             '{"wet":true,"wet":1}', '[{"dry":false,"dry":0}]', "11"),
            # Object order is immaterial, but swatch order is visible.
            ("ordered-swatches", "json-first-last",
             '{"dot":{"x":2,"y":5},"dot":{"y":5,"x":2}}',
             '{"tones":["red","blue"],"tones":["blue","red"]}', "01"),
            # The first inner choice and the last inner choice both yield gold.
            ("golden-layers", "json-first-last",
             '{"coat":{"ink":"gold","ink":"red"},"coat":{"ink":"blue","ink":"gold"}}',
             '{"coat":[],"coat":[{"dot":1,"dot":2}],"coat":[]}', "00"),
            ("balanced-rings", "json-first-last",
             '[{"ring":[1,2],"ring":[1,2]},{"ring":3}]',
             '{"page":[{"rim":true,"rim":true},null]}', "00"),
            ("broken-brush", "json-first-last",
             '{"brush":"reed" "brush":"hair"}', '{"brush":"reed","brush":"hair"}', "?"),
        ),
    }
