import re
from calendar import monthrange
from datetime import date


_MONTHS = {
    name.casefold(): index
    for index, name in enumerate(
        (
            "",
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        )
    )
    if name
}
_MONTH_PATTERN = "|".join(_MONTHS)
_DATE_PATTERN = re.compile(
    rf"\b(?P<month>{_MONTH_PATTERN})\s+(?P<day>\d{{1,2}}),?\s*(?P<year>19\d{{2}}|20\d{{2}}|21\d{{2}})?\b",
    re.I,
)


def _iso_date(month: str, day: str, year: str) -> str | None:
    month_number = _MONTHS.get(month.casefold())
    if month_number is None:
        return None
    try:
        return date(int(year), month_number, int(day)).isoformat()
    except ValueError:
        return None


def _period_start(period_end: str, duration_months: int) -> str | None:
    end = date.fromisoformat(period_end)
    start_month_index = end.year * 12 + end.month - duration_months
    start_year, zero_based_month = divmod(start_month_index, 12)
    start_month = zero_based_month + 1
    return date(start_year, start_month, 1).isoformat()


def parse_period_columns(page_text: str) -> tuple[list[dict], str | None]:
    """Extract clearly labeled period columns from statement text."""
    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    for index, line in enumerate(lines):
        header = " ".join(lines[index:index + 3])
        duration_match = re.search(
            r"\b(Year|Years|Three|Six|Nine|Twelve)\s+Months?\s+Ended\b",
            header,
            re.I,
        )
        annual_match = re.search(r"\bYears?\s+Ended\b", header, re.I)
        if not duration_match and not annual_match:
            continue

        date_match = _DATE_PATTERN.search(header)
        if date_match is None:
            continue
        month = date_match.group("month")
        day = date_match.group("day")
        explicit_year = date_match.group("year")
        year_values = []
        for candidate in lines[index + 1:index + 9]:
            if re.fullmatch(r"(?:19|20|21)\d{2}", candidate):
                year_values.append(int(candidate))
            elif year_values:
                break
        if not year_values and explicit_year:
            year_values.append(int(explicit_year))
        if not year_values:
            continue

        if duration_match and duration_match.group(1).casefold() != "year":
            duration_name = duration_match.group(1).casefold()
            duration_months = {
                "three": 3,
                "six": 6,
                "nine": 9,
                "twelve": 12,
            }[duration_name]
            period_type = "quarterly" if duration_months == 3 else "year_to_date"
        else:
            duration_months = 12
            period_type = "annual"

        header_excerpt = " ".join(lines[index:index + 1 + len(year_values)])
        periods = []
        for year in year_values[:4]:
            period_end = _iso_date(month, day, str(year))
            if period_end is None:
                continue
            periods.append(
                {
                    "reporting_period": f"FY{year}" if period_type == "annual" else (
                        f"{duration_months} months ended {month} {day}, {year}"
                    ),
                    "fiscal_year": year,
                    "fiscal_quarter": None,
                    "period_type": period_type,
                    "period_start": _period_start(period_end, duration_months),
                    "period_end": period_end,
                    "period_duration_months": duration_months,
                    "period_header": header_excerpt,
                }
            )
        if periods:
            return periods, header_excerpt

    point_in_time = []
    for match in _DATE_PATTERN.finditer(page_text):
        year = match.group("year")
        if not year:
            continue
        period_end = _iso_date(match.group("month"), match.group("day"), year)
        if period_end is None:
            continue
        point_in_time.append(
            {
                "reporting_period": (
                    f"As of {match.group('month')} {int(match.group('day'))}, {year}"
                ),
                "fiscal_year": int(year),
                "fiscal_quarter": None,
                "period_type": "point_in_time",
                "period_start": None,
                "period_end": period_end,
                "period_duration_months": None,
                "period_header": match.group(0),
            }
        )
    if point_in_time:
        unique_periods = []
        seen_dates = set()
        for period in point_in_time:
            if period["period_end"] not in seen_dates:
                seen_dates.add(period["period_end"])
                unique_periods.append(period)
        return unique_periods[:4], None
    return [], None


def parse_explicit_period(
    reporting_period: str,
    source_text: str,
) -> dict:
    """Derive ISO dates only when a matching date appears in source evidence."""
    source_dates = []
    for match in _DATE_PATTERN.finditer(source_text):
        year = match.group("year")
        if not year:
            continue
        parsed = _iso_date(match.group("month"), match.group("day"), year)
        if parsed:
            source_dates.append((match, parsed))

    normalized_period = reporting_period.casefold()
    for match, period_end in source_dates:
        if match.group("year") and match.group("year") in source_text:
            combined = normalized_period + " " + source_text
            is_point_in_time = bool(
                re.search(r"\bbalance sheets?\b|\bas of\b", combined, re.I)
            )
            duration_match = re.search(
                r"\b(three|six|nine|twelve)\s+months?\s+ended\b",
                combined,
                re.I,
            )
            is_annual = bool(
                re.search(r"\b(?:fiscal year|year ended|fy)\b", combined, re.I)
            )
            duration = (
                {"three": 3, "six": 6, "nine": 9, "twelve": 12}[
                    duration_match.group(1).casefold()
                ]
                if duration_match
                else (12 if is_annual and not is_point_in_time else None)
            )
            period_type = (
                "point_in_time"
                if is_point_in_time
                else "quarterly"
                if duration == 3
                else "year_to_date"
                if duration in {6, 9}
                else "annual"
                if is_annual
                else "other"
            )
            period_start = _period_start(period_end, duration) if duration else None
            return {
                "period_type": period_type,
                "period_start": period_start,
                "period_end": period_end,
                "period_duration_months": duration,
            }

    return {
        "period_type": "annual" if re.search(r"\b(?:FY|fiscal year)\s*20\d{2}\b", reporting_period, re.I) else "other",
        "period_start": None,
        "period_end": None,
        "period_duration_months": None,
    }


def parse_statement_scale(page_text: str) -> tuple[str | None, int]:
    """Read an explicit scale from a statement heading."""
    match = re.search(
        r"\bin\s+(thousands?|millions?|billions?|trillions?|lakhs?|crores?)\b",
        page_text,
        re.I,
    )
    if match is None:
        return None, 1
    word = match.group(1).casefold().rstrip("s")
    scale = {
        "thousand": 1_000,
        "million": 1_000_000,
        "billion": 1_000_000_000,
        "trillion": 1_000_000_000_000,
        "lakh": 100_000,
        "crore": 10_000_000,
    }.get(word, 1)
    return match.group(1), scale
