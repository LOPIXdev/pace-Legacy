from pace_runtime import require_safe_runtime

require_safe_runtime()

import os
from pathlib import Path
from dotenv import dotenv_values
from security import clean_secret, parse_owner_id, normalize_notion_id

_settings = dotenv_values(Path(__file__).with_name(".env"), interpolate=False)


def _setting(name):
    return os.environ.get(name, _settings.get(name))


TELEGRAM_BOT_TOKEN = clean_secret(_setting("TELEGRAM_BOT_TOKEN"))
NOTION_API_KEY = clean_secret(_setting("NOTION_API_KEY"))
DEEPSEEK_API_KEY = clean_secret(_setting("DEEPSEEK_API_KEY"))
if DEEPSEEK_API_KEY and DEEPSEEK_API_KEY.startswith(("${", "<")):
    DEEPSEEK_API_KEY = None
NOTION_DAILY_PAGE_ID = normalize_notion_id(_setting("NOTION_DAILY_PAGE_ID"))
PACE_OWNER_TELEGRAM_ID = parse_owner_id(_setting("PACE_OWNER_TELEGRAM_ID"))
