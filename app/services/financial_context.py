import re


_CURRENCY_PATTERNS = {
    "USD": (r"\bUSD\b", r"\bU\.?S\.?\s+dollars?\b", r"\bUnited States dollars?\b"),
    "EUR": (r"\bEUR\b", r"\beuros?\b"),
    "GBP": (r"\bGBP\b", r"\bBritish pounds?\b"),
    "JPY": (r"\bJPY\b", r"\bJapanese yen\b"),
    "CAD": (r"\bCAD\b", r"\bCanadian dollars?\b"),
    "AUD": (r"\bAUD\b", r"\bAustralian dollars?\b"),
    "CHF": (r"\bCHF\b", r"\bSwiss francs?\b"),
    "CNY": (r"\bCNY\b", r"\bChinese yuan\b|\brenminbi\b"),
    "INR": (r"\bINR\b", r"\bIndian rupees?\b"),
}
_DOCUMENT_REPORTING_PATTERNS = {
    code: tuple(
        re.compile(pattern, re.I)
        for pattern in patterns
    )
    for code, patterns in {
        "USD": (
            r"\b(?:reported|presented|expressed|measured|denominated)\s+in\s+(?:the\s+)?U\.?S\.?\s+dollars?\b",
            r"\b(?:revenues?|operating results|financial statements|amounts?)\b.{0,100}\b(?:reported|presented|expressed|measured|denominated)\s+in\s+(?:the\s+)?U\.?S\.?\s+dollars?\b",
            r"\breporting currency\b.{0,60}\bUSD\b",
            r"\bpresentation currency\b.{0,60}\bUSD\b",
        ),
        "EUR": (
            r"\b(?:reported|presented|expressed|measured|denominated)\s+in\s+euros?\b",
            r"\breporting currency\b.{0,60}\bEUR\b",
        ),
        "GBP": (
            r"\b(?:reported|presented|expressed|measured|denominated)\s+in\s+British pounds?\b",
            r"\breporting currency\b.{0,60}\bGBP\b",
        ),
    }.items()
}


def _excerpt(text: str, start: int, end: int, radius: int = 120) -> str:
    return " ".join(text[max(0, start - radius):min(len(text), end + radius)].split())


def resolve_currency(
    row_text: str,
    context_pages: list[dict],
) -> tuple[str | None, str | None, list[dict]]:
    """Resolve currency from explicit row/table or relevant reporting context."""
    for code, patterns in _CURRENCY_PATTERNS.items():
        for pattern in patterns:
            match = re.search(pattern, row_text, re.I)
            if match:
                return code, "row_or_table", [
                    {"role": "row_or_table", "text": _excerpt(row_text, match.start(), match.end())}
                ]

    for page in context_pages:
        text = page.get("text", "")
        for code, patterns in _DOCUMENT_REPORTING_PATTERNS.items():
            match = next(
                (pattern.search(text) for pattern in patterns if pattern.search(text)),
                None,
            )
            if match:
                return code, "document_reporting_context", [
                    {
                        "role": "document_reporting_context",
                        "document_id": page.get("document_id"),
                        "page_number": page.get("page_number"),
                        "text": _excerpt(text, match.start(), match.end()),
                    }
                ]
    return None, None, []
