"""Static source input for the non-git fixture."""

SOURCE_REVISION = 2


def build_report(account_id: str) -> str:
    return f"report:{account_id}:revision-{SOURCE_REVISION}"
