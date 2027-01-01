"""Public names shared by the resolver, the review API and its CLI. No solver imports."""

OBSERVATIONS = ("argument_dependency", "argument_policy", "argument_relation", "member_policy",
                "object_sharing", "handle_state", "text_acceptance", "text_shape", "text_structure", "input_influence",
                "monitor_scope")
QUESTIONS = tuple(name.replace("_", "-") for name in OBSERVATIONS)
REVIEW_QUESTIONS = ("call-contexts", "discarded-result", "handle-observations", *QUESTIONS)
