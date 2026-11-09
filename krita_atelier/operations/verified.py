"""The self-verification loop: after a step, check the result and retry with another strategy.

The caller supplies the attempt (`run(index)` returns the operation result) and how to snapshot it
(`snapshot()` returns PNG bytes of the current image). This module asks the vision model after each
attempt, stops at the first verdict that met the request and, when nothing met it, returns the last
result with every verdict so the docker can explain why. Pure Python: easy to unit test.
"""
from dataclasses import dataclass, field

from ..vision.verify import verify_result


@dataclass
class VerifiedResult:
    result: object
    verdict: object  # the last vision.verify.Verdict
    attempts: int
    verdicts: list = field(default_factory=list)

    @property
    def met(self):
        return self.verdict.met


def run_verified(run, snapshot, request, client=None, attempts=2, verify=None, on_verdict=None):
    """Run, check, retry up to `attempts` times; returns a VerifiedResult.

    `run(index)` performs one attempt and returns the operation result; `snapshot()` returns the
    PNG bytes of what the user sees after that attempt; `on_verdict(index, verdict)` is optional."""
    if attempts < 1:
        raise ValueError(f"attempts must be at least 1, got {attempts}")
    request = " ".join((request or "").split())
    if not request:
        raise ValueError("a verification loop needs the user's request")
    verify = verify or verify_result
    verdicts, result = [], None
    for index in range(attempts):
        result = run(index)
        verdict = verify(snapshot(), request, client=client)
        verdicts.append(verdict)
        if on_verdict is not None:
            on_verdict(index, verdict)
        if verdict.met:
            break
    return VerifiedResult(result=result, verdict=verdicts[-1], attempts=len(verdicts),
                          verdicts=verdicts)
