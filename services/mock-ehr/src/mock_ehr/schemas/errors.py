"""FHIR OperationOutcome response helpers."""


def operation_outcome(
    code: str,
    text: str,
    severity: str = "error",
) -> dict[str, object]:
    """Return a minimal FHIR R4 OperationOutcome."""
    return {
        "resourceType": "OperationOutcome",
        "issue": [
            {
                "severity": severity,
                "code": code,
                "details": {"text": text},
            }
        ],
    }
