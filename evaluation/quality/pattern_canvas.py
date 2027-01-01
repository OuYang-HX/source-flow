"""Hand comparisons of whole caption languages, false branch before true."""


def cards():
    return {
        "calibration": [
            ("ink-count", "墨*", "墨+", "墨+", ">="),
            ("red-blue", "红", "[红蓝绿]", "蓝", "!>"),
            ("tile-number", "a[0-9]", "a3", "a[2-5]", "><"),
            # A negated class admits a newline, whereas a dot also admits red.
            ("blank-swatch", "[^红]", "蓝", ".", "!<"),

            ("blue-border", "^蓝$", "(蓝)", "蓝", "=="),
            ("paired-digits", "[0-4][5-9]", "22", "[0-9]{2,2}", "<<"),
            ("gold-trim", "金?", "金", "金{0,1}", "=<"),
            ("brush-label", "ab(ab)*", "(ab){2,4}", "(ab)+", "=<"),

            ("hazy-ink", "(?=墨)墨", "(?=蓝)蓝", "[墨蓝]", "??"),
            ("hazy-tile", "a()1", "a()2", "a[12]", "??"),
        ],
        "heldout": [
            # Different upper limits first separate these at 13 repetitions.
            ("long-fringe", "(金a){8,13}", "(金a){9,12}", "(金a){8,12}", "><"),
            ("layered-hues", "蓝[^红绿]+白", "蓝[^绿]+白", "蓝[^红]+白", "<!"),
            # The first adds an optional digit, the second changes the suffix.
            ("numbered-wash", "^墨[0-9]{2,3}蓝$", "墨[0-9]{2,2}绿", "墨[0-9][0-9]蓝", ">!"),
            ("wide-stripe", "(ab){2,5}", "a[ab]*b", "(ab){3,6}", "!>"),

            ("fine-fringe", "^(金a){8,12}$", "(金a){10,11}", "(金a){8,12}", "=<"),
            ("hidden-green", "[^绿蓝]{2,3}", "[^绿][^绿]", "[^绿]{2,3}", "<<"),
            ("nested-stamps", "(蓝蓝)*", "(蓝蓝)+", "(蓝{2,2})*", "=<"),
            ("split-ruler", "a[0-9][0-9]*b", "^a[0123456789]+b$", "a[0-9]+b", "=="),

            ("foggy-border", "蓝(?=白)白", "绿(?=金)金", "[蓝绿][白金]", "??"),
            ("foggy-stripe", "(ab)()墨", "墨()(ab)", "ab墨", "??"),
        ],
    }
