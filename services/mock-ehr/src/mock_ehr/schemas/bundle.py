"""FHIR searchset Bundle response helpers."""


def searchset(resources: list[dict[str, object]], base_url: str) -> dict[str, object]:
    """Return a small FHIR R4 searchset Bundle."""
    return {
        "resourceType": "Bundle",
        "type": "searchset",
        "total": len(resources),
        "link": [{"relation": "self", "url": base_url}],
        "entry": [
            {
                "fullUrl": (
                    f"{base_url.rsplit('/fhir/', 1)[0]}/fhir/R4/"
                    f"{resource['resourceType']}/{resource['id']}"
                ),
                "resource": resource,
                "search": {"mode": "match"},
            }
            for resource in resources
        ],
    }
