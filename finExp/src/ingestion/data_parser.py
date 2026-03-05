"""
Date parser for German-styled forum post headers.

Handles formats:
  - 'DD.MM.YY HH:MM' / 'DD.MM.YYYY HH:MM(:SS)'
  - 'Heute HH:MM(:SS)'
  - 'Gestern HH:MM(:SS)'
"""

import re
from datetime import datetime, timedelta
from typing import Optional

from src.utils.logger import setup_logger

logger = setup_logger("DateParser")


def parse_german_date(date_str: str) -> Optional[datetime]:
    """
    Parse a German-styled date string into a datetime object.

    Returns None if the string cannot be parsed.
    """
    if not date_str:
        return None

    date_str = date_str.strip()
    now = datetime.now()

    try:
        # Standard format: DD.MM.YY(YY) HH:MM(:SS)
        m = re.search(r"(\d{2}\.\d{2}\.(\d{2}|\d{4}))\s+(\d{2}:\d{2}(:\d{2})?)", date_str)
        if m:
            date_part = m.group(1)
            time_part = m.group(3)
            year_len = len(date_part.split(".")[2])
            has_seconds = len(time_part) == 8

            if year_len == 2:
                fmt = "%d.%m.%y %H:%M:%S" if has_seconds else "%d.%m.%y %H:%M"
            else:
                fmt = "%d.%m.%Y %H:%M:%S" if has_seconds else "%d.%m.%Y %H:%M"
            return datetime.strptime(f"{date_part} {time_part}", fmt)

        # "Heute" (Today)
        if "Heute" in date_str:
            tm = re.search(r"\d{2}:\d{2}(:\d{2})?", date_str)
            if tm:
                time_part = tm.group()
                fmt = "%d.%m.%Y %H:%M:%S" if len(time_part) == 8 else "%d.%m.%Y %H:%M"
                return datetime.strptime(f"{now:%d.%m.%Y} {time_part}", fmt)

        # "Gestern" (Yesterday)
        if "Gestern" in date_str:
            yesterday = now - timedelta(days=1)
            tm = re.search(r"\d{2}:\d{2}(:\d{2})?", date_str)
            if tm:
                time_part = tm.group()
                fmt = "%d.%m.%Y %H:%M:%S" if len(time_part) == 8 else "%d.%m.%Y %H:%M"
                return datetime.strptime(f"{yesterday:%d.%m.%Y} {time_part}", fmt)

        return None

    except Exception as e:
        logger.debug(f"Could not parse date '{date_str}': {e}")
        return None