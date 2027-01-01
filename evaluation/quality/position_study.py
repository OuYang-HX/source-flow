"""Observe a literal marker after trimming or slicing a drawing label."""
from . import position_cases
from .text_panel import TextPanel

MODELS = dict(relative=796, absolute=797)


def options(c):
    return dict(model="separator", quote="'", escape="^", token=c["token"], transforms="literal")


study = TextPanel(__file__, position_cases, MODELS, dict(relative=84, absolute=84), options)
observations = study.observations

if __name__ == "__main__":
    study.main()
