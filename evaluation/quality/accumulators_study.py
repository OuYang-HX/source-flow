"""Ordinary text returns versus mutable accumulator origins."""
from . import accumulator_cases as cards
from .origin_trial import OriginTrial
from .scaling import HERE

OPTIONS = dict(boundary="snapshot", selection="argument", returns="text",
               resolution="direct-names", callerIndex="by-name", agreement="expressions")
TRIAL = OriginTrial(__file__, cards, 120, OPTIONS, dict(OPTIONS,storage="accumulators"),
                    HERE/"results"/"accumulators")
observations = TRIAL.observations

if __name__=="__main__":
    print(observations()["total"])
