"""Two versions, one set of static captions and the same accumulator contract."""
from . import snapshot_text_cases as cards
from .origin_pair import OriginPair
from .scaling import HERE

OPTIONS = dict(boundary="snapshot", selection="argument", returns="text", storage="accumulators",
               resolution="direct-names", callerIndex="by-name", agreement="expressions")
TRIAL = OriginPair(__file__, cards, 120, OPTIONS, OPTIONS, HERE/"results"/"snapshot_text")
observations = TRIAL.observations

if __name__ == "__main__":
    print(observations()["total"])
