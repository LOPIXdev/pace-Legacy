import os
from dotenv import load_dotenv
from security import clean_secret, parse_owner_id, normalize_notion_id

load_dotenv()

TELEGRAM_BOT_TOKEN = clean_secret(os.getenv("TELEGRAM_BOT_TOKEN"))
NOTION_API_KEY = clean_secret(os.getenv("NOTION_API_KEY"))
DEEPSEEK_API_KEY = clean_secret(os.getenv("DEEPSEEK_API_KEY"))
NOTION_DAILY_PAGE_ID = normalize_notion_id(os.getenv("NOTION_DAILY_PAGE_ID"))
PACE_OWNER_TELEGRAM_ID = parse_owner_id(os.getenv("PACE_OWNER_TELEGRAM_ID"))
