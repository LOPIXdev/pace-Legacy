import asyncio
import logging
from config import DEEPSEEK_API_KEY
import ai_service
import notion_service

logging.basicConfig(level=logging.INFO)

async def test_append():
    chat_id = 9999
    
    # We'll mock the intent extraction for the test
    # but we can just pass a prompt that directly triggers the intent
    print("--- TESTING APPEND COMMAND ---")
    message = "test sayfasına şu notu ekle: 1) Markdown test 2) append çalışıyor mu kontrol et"
    # Wait, the intent LLM needs to know a page called "test". Let's add it to mappings temporarily or just use an existing page.
    # Let's use 'dif buders not' -> 934bc963-cb74-4c51-a72d-285ba76cfb1c
    message = "Dif buders not sayfasına şu notu ekle: \n- [ ] Notion Append Testi\n- Başarıyla çalıştı!"
    
    response = await ai_service.process_free_text(message, chat_id)
    print("\n--- LLM YANITI ---")
    print(response)

asyncio.run(test_append())

