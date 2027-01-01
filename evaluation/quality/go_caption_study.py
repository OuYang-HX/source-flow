"""Local Go zero-value builders, independent storage and saved strings."""
from . import go_caption_cases as cards
from .origin_pair import OriginPair
from .scaling import HERE

OPTIONS = dict(boundary="snapshot", selection="argument", returns="text", storage="accumulators",
               resolution="direct-names", callerIndex="by-name", agreement="expressions")
TRIAL = OriginPair(__file__, cards, 24, OPTIONS, OPTIONS, HERE/"results"/"go_caption")
observations = TRIAL.observations

if __name__ == "__main__":
    print(observations()["total"])
