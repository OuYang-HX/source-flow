"""Public names shared by the resolver, the review API and its CLI. No solver imports."""

OBSERVATIONS = ("argument_dependency", "argument_policy", "argument_transfer", "argument_relation", "argument_language", "member_policy",
                "object_sharing", "handle_state", "text_acceptance", "text_shape", "text_structure", "input_influence",
                "monitor_scope", "event_requirement", "call_progress", "class_hierarchy", "return_region", "loop_progress", "value_schema", "object_contract",
                "sequence_boundary", "guarded_range", "condition_state", "integer_contract", "result_use", "definition_use", "evaluation_gate", "expression_reuse", "argument_uniqueness", "local_scope", "switch_dispatch", "handler_response", "object_writes", "object_comparison", "exception_declaration", "optional_value", "definite_assignment", "text_window", "pointer_origin", "boolean_contract")
QUESTIONS = tuple(name.replace("_", "-") for name in OBSERVATIONS)
INTEGER_CHANGES = {"range-change":"guarded_range","condition-change":"condition_state",
                   "tuple-change":"integer_contract"}
REVIEW_QUESTIONS = (*INTEGER_CHANGES, "call-contexts", "discarded-result", "handle-observations", "event-observations", *QUESTIONS)
