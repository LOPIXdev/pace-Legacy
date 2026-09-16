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
    with open("user_memory.md", "w", encoding="utf-8") as f:
        f.write("Kullanıcı Bilgileri:\n- Geçmiş AKTS: 127\n- Mevcut GNO: 1.98")
    
    print("--- 1. İLERİ YÖNLÜ SİMÜLASYON TESTİ ---")
    message1 = "Bu dönem 30 AKTS'nin (18'i alttan) tamamından AA (4.00) alırsam bu dönem sonu GNO'm tam olarak kaç olur?"
    update1 = MockUpdate(message1)
    await bot.handle_message(update1, None)
    
    print("\n--- 2. GERİYE YÖNLÜ HEDEF TESTİ ---")
    message2 = "Dönem sonu GNO'mu 2.30 yapmak istiyorum, kaç ortalama yapmam lazım?"
    update2 = MockUpdate(message2)
    await bot.handle_message(update2, None)

asyncio.run(test_gpa_flow())

