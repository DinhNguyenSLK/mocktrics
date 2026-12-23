"""Surface date ranges for clarification without inferring misconduct."""

import re

DATE = r"(?:(0?[1-9]|1[0-2])[/.-])?((?:19|20)\d{2})"
PERIOD = re.compile(rf"\b{DATE}\s*(?:[-–—]|đến|to)\s*{DATE}\b", re.IGNORECASE)


def timeline(text: str) -> list[str]:
    intervals = []
    warnings = []
    for month, year, last_month, last_year in PERIOD.findall(text):
        start = int(year) * 12 + int(month or 1)
        end = int(last_year) * 12 + int(last_month or 12)
        if start > end:
            warnings.append("Cần xác minh mốc kết thúc trước mốc bắt đầu.")
        elif month and last_month:
            intervals.append((start, end))
    latest = None
    for start, end in sorted(set(intervals)):
        if latest and start < latest:
            warnings.append("Cần làm rõ các giai đoạn trùng thời gian.")
        latest = max(end, latest or end)
    return list(dict.fromkeys(warnings))
