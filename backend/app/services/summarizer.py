import re

class SummaryUnavailable(RuntimeError):
    pass

def extractive_summary(text: str, max_sentences: int = 3) -> str:
    """A transparent extractive fallback: selects the leading sentences without inventing claims."""
    sentences = [part.strip() for part in re.split(r"(?<=[.!?।])\s+", text.strip()) if part.strip()]
    if not sentences:
        return ""
    return " ".join(sentences[: max(1, min(max_sentences, 5))])
