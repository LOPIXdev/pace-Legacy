import asyncio
import logging
from config import DEEPSEEK_API_KEY
import ai_service
import notion_service
import memory_service

# Setup logging
logging.basicConfig(level=logging.INFO)

async def test_flow():
    chat_id = 999999
    
    # 1. Clear caches for a fresh run
    memory_service.clear_all_caches()
    
    # 2. Simulate reading the parent page to trigger discovered_subpages indexing
    print("--- 1. ANA SAYFA ÇEKİLİYOR ---")
    parent_id = "6fe1b945-0aed-49cd-afce-769a1c406b09" # Diferansiyel Denklemler
    await notion_service.get_cached_page_content(parent_id, force_refresh=True)
    
    print("\n--- DISCOVERED SUBPAGES ---")
    print(notion_service.discovered_subpages)
    
    # 3. Process the user message about the subpage
    print("\n--- 2. KULLANICI MESAJI İŞLENİYOR ---")
    message = "Dif buders video liste sayfasına git ve ID'sini söyle"
    response = await ai_service.process_free_text(message, chat_id)
    
    print("\n--- 3. LLM YANITI ---")
    print(response)

asyncio.run(test_flow())

