"""Cross-grammar checks for lexical album-name policies. No file operations."""
from . import album_name_cards, album_style_cards
from .caption_trial import CaptionTrial

TRIAL = CaptionTrial(__file__, "album_names", album_name_cards, album_style_cards)
MODELS, ROOT = TRIAL.models, TRIAL.root
tasks, register = TRIAL.tasks, TRIAL.register
capture, observations = TRIAL.capture, TRIAL.observations


if __name__ == "__main__":
    from collections import Counter
    result = observations()
    print(sum((result[k]["total"] for k in MODELS), Counter()))
