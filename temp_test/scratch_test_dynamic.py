import asyncio
import logging
from config import DEEPSEEK_API_KEY
import ai_service
import bot
import memory_service

logging.basicConfig(level=logging.INFO)

class MockMessage:
    async def reply_text(self, text):
        print(f"[Telegram Reply]: {text}")
        return MockMessage()
        
    async def edit_text(self, text):
        print(f"[Telegram Edit]: {text}")

class MockUpdate:
    def __init__(self, text):
        self.message = type('obj', (object,), {'text': text, 'chat_id': 9999, 'reply_text': MockMessage().reply_text})()

async def test_gpa_flow():
    # Simulate user_memory explicitly
    with open("memory/user_memory.md", "w", encoding="utf-8") as f:
        f.write("Kullanıcı Bilgileri:\n- Geçmiş AKTS: 127\n- Mevcut GNO: 1.98\n- Aktif Dönem AKTS: 30\n- Alttan AKTS: 18")
    
    print("--- DİNAMİK STATE TESTİ ---")
    message1 = "Tüm dersleri AA (4.00) yaparsam GNO'm kaç olur?" # Kullanıcı hiçbir kredi/gno vermiyor! Tamamen fallback test edeceğiz.
    update1 = MockUpdate(message1)
    await bot.handle_message(update1, None)

asyncio.run(test_gpa_flow())

