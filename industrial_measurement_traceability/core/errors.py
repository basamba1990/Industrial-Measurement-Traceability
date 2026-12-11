class TraceError(ValueError):
    code = "TRACE_INVALID"


class InvalidMeasurement(TraceError):
    code = "MEASUREMENT_INVALID"


class DuplicateMeasurement(TraceError):
    code = "MEASUREMENT_DUPLICATE"


class StaleMeasurement(TraceError):
    code = "MEASUREMENT_STALE"


class DelayedMeasurement(TraceError):
    code = "MEASUREMENT_DELAYED"


class MissingMeasurement(TraceError):
    code = "MEASUREMENT_MISSING"


class RunnerUnavailable(TraceError):
    code = "MODEL_RUNNER_UNAVAILABLE"


class ModelExecutionFailed(TraceError):
    code = "MODEL_EXECUTION_FAILED"


class ModelEvidenceMismatch(TraceError):
    code = "MODEL_EVIDENCE_MISMATCH"


class EventChainInvalid(TraceError):
    code = "EVENT_CHAIN_INVALID"
