import html
import unicodedata


def normalize_text(text: str) -> str:
    """
    - turns html entities into real characters
    - swap look alike characters for the plain version (a non-breaking space (\xa0) becomes a normal space)
    - clean up empty spacing
    - returns the lowercased version of it all
    """
    text = html.unescape(text)
    text = unicodedata.normalize("NFKC", text)
    text = " ".join(text.split())

    return text.lower()