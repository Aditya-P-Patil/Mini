from decimal import Decimal

import pandas as pd


def records_to_dataframe(records: list[dict]) -> pd.DataFrame:
    """Create an analysis frame from persisted, validated financial records."""
    normalized_records = []
    for record in records:
        normalized = dict(record)
        value = normalized.get("normalized_value")
        if isinstance(value, Decimal):
            normalized["normalized_value"] = float(value)
        normalized_records.append(normalized)
    return pd.DataFrame.from_records(normalized_records)
