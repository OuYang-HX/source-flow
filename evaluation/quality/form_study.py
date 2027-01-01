"""Percent-decoding and form-body policies on eleven syntax adapters."""
from collections import Counter
import json
from pathlib import Path

from . import form_cards, percent_cards
from .caption_trial import CaptionTrial
from .replay import _json


class Trial(CaptionTrial):
    def layer(self,result):
        rows = json.loads(super().layer(result))
        for r in rows:
            if r["cwe"] in (235,236) and (r["language"] in ("javascript","typescript","tsx")
                    or r["language"]=="python" and r["cwe"]==236):
                r["previous"] = "fact"
        return _json(rows)

    def score(self,packet):
        scores = super().score(packet)
        total = scores["scan"]["totals"]
        total["keptOutside"] = total["unlabelled"]
        total["keptAll"] = total["keptOutside"] + sum(scores[m]["total"]["selected"] for m in self.models)
        return scores


trial = Trial(__file__,"form",percent_cards,form_cards)
MODELS,ROOT = trial.models,trial.root
tasks,register = trial.tasks,trial.register
capture,observations = trial.capture,trial.observations


if __name__=="__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path)
    a = p.parse_args()
    if a.capture:
        capture(a.capture)
    result = observations(a.capture)
    print(sum((result[m]["total"] for m in MODELS),Counter()))
