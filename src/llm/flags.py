"""Quality flags are computed by code, not the model: string checks have one right answer."""
from .schema import QualityFlag


def quality_flags(description: str) -> list[QualityFlag]:
    text = description.strip()
    if not text:
        return [QualityFlag.empty_description]
    flags = []
    if text.endswith("...more") or text.endswith("…more"):
        flags.append(QualityFlag.truncated_description)
    head = text[:80]
    if len(head) == 80 and text.count(head) > 1:
        flags.append(QualityFlag.repeated_text)
    return flags
