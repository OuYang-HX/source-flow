"""The marked stamp flips for each wave. Hold the second thread constant."""


def cards():
    return {
        "calibration": (
            # Odd x multiplicity toggles the final choice.
            ("single","vary",("x","y")),
            ("offset","vary",("y","~","x","y")),
            ("border","vary",("x","a~","y","x","x")),
            # Even x multiplicity cancels, leaving odd y multiplicity.
            ("pair","stable",("x","x","y")),
            ("fold","stable",("x","y","x")),
            ("finish","stable",("y","x","a","x","~")),
            ("haze","unknown",("x","?","y")),
            ("washed","unknown",("!","y","x","y")),
        ),
        "heldout": (
            ("braid","vary",("x","y","a","x","y","x")),
            ("wave","vary",("y","a~~","x","~","y","y")),
            ("triple","vary",("x","x","~a","x","y","~~")),
            ("square","stable",("x","y","x","x","a~","x")),
            ("reverse","stable",("y","y","x","~","x","y")),
            ("width","stable",("~a","x","a~~","y","x","~")),
            ("veil","unknown",("y","x","!","y","~","x")),
            ("filter","unknown",("a","x","?","y","x","y")),
        ),
    }
