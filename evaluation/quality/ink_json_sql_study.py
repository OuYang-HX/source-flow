"""Identical input cards carried by an explicit PostgreSQL CASE projection."""
from . import ink_json_study as common, site_trial
from .scaling import HERE

ROOT = HERE/"results"/"ink_json_sql"
MODELS = common.MODELS
RULES = {"case-sql":"case"}


def tasks():
    return common.cases(True)


trial = site_trial.Trial(script=__file__,dependencies=(common,common.forms,common.pairs),
                         models=MODELS,rules=RULES,prefix="case",queue=common.QUEUE,
                         tasks=tasks,witness=common.witness,root=ROOT)
register,capture,observations = trial.register,trial.capture,trial.observations

if __name__=="__main__":
    trial.main()
