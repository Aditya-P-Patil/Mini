import math


def retry_delay_seconds(
    error: Exception,
    *,
    fallback_seconds: float,
    max_delay_seconds: float = 60.0,
) -> float | None:
    details = getattr(error, "details", None)
    if isinstance(details, dict):
        error_details = details.get("error")
        if isinstance(error_details, dict):
            retry_details = error_details.get("details", [])
            if isinstance(retry_details, list):
                for detail in retry_details:
                    if not isinstance(detail, dict):
                        continue
                    retry_delay = detail.get("retryDelay")
                    if not isinstance(retry_delay, str) or not retry_delay.endswith("s"):
                        continue
                    try:
                        delay_seconds = float(retry_delay[:-1])
                    except ValueError:
                        continue
                    if not math.isfinite(delay_seconds) or delay_seconds < 0:
                        continue
                    if delay_seconds > max_delay_seconds:
                        return None
                    return max(delay_seconds, 1.0)

    return min(max(fallback_seconds, 1.0), max_delay_seconds)
