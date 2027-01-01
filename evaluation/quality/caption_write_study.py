"""One set of caption hits shared between old and local write options."""
from pathlib import Path
from . import caption_write_cases as inputs, origin_trial as old
from .scaling import HERE, digest


class Captions(old.OriginTrial):
    def register(self):
        result = super().register()
        for module in (inputs.caption_write_cards,inputs.caption_write_sources,inputs.helper_local_cases):
            path = Path(module.__file__)
            result["scripts"][path.name] = digest(path)
        return result


OPTIONS = dict(boundary="snapshot",selection="argument",returns="text",storage="accumulators",
               resolution="direct-names",callerIndex="by-name",agreement="expressions")
ROOT = HERE/"results"/"caption_write"
trial = Captions(__file__, inputs, 144, OPTIONS, dict(OPTIONS,writes="local"), ROOT)
capture,observations = trial.capture,trial.observations

if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path)
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
    print(observations(args.capture)["total"])
