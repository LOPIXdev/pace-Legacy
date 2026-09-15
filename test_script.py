import asyncio, httpx
from config import NOTION_API_KEY

async def main():
    headers = {'Authorization': f'Bearer {NOTION_API_KEY}', 'Notion-Version': '2022-06-28'}
    async with httpx.AsyncClient() as client:
        import notion_service
        content = await notion_service.get_cached_page_content('88949209-0725-4941-9a58-05829d5e82b7')
        with open("test_output2.txt", "w", encoding="utf-8") as f:
            f.write(content)

if __name__ == "__main__":
    asyncio.run(main())
