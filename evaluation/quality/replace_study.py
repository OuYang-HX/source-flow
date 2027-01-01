"""Literal marker after deleting or substituting parts of a drawing label."""
from . import replace_cases
from .text_panel import TextPanel

MODELS = dict(collapse=182, first=793, partial=794)


def options(c):
    return dict(model="separator", quote="'", escape="^", token=c["token"], transforms="literal")


study = TextPanel(__file__, replace_cases, MODELS, dict(collapse=84, first=72, partial=24), options)
observations = study.observations

if __name__ == "__main__":
    study.main()
