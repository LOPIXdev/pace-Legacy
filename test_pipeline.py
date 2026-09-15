import asyncio
from config import NOTION_API_KEY
import notion_service
import sys
import codecs

if sys.stdout.encoding != 'utf-8':
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')

async def main():
    pages = [
        ("Web Tasarımı", "188b4b23-99ee-4271-a566-fca3fdbea230"),
        ("İşletme Ekonomisi", "54156ced-a7e4-4aef-bdef-5bc89ea904a7")
    ]
    
    for name, pid in pages:
        print(f"=== TEST: {name} (ID: {pid}) ===")
        content = await notion_service.get_cached_page_content(pid)
        print(f"Karakter Sayısı: {len(content)}")
        # Check if weeks 1-15 exist
        for w in range(1, 16):
            if f"{w}. Hafta" in content or f"Hafta {w}" in content:
                print(f"[{w}. Hafta] - Bulundu")
            else:
                print(f"[{w}. Hafta] - BULUNAMADI!")
        
        print("\n--- İlk 500 Karakter ---")
        print(content[:500])
        print("\n--- Son 500 Karakter ---")
        print(content[-500:])
        print("\n\n")

if __name__ == "__main__":
    asyncio.run(main())

