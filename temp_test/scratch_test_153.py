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
    # Inject memory context to simulate user_memory
    with open("user_memory.md", "w", encoding="utf-8") as f:
        f.write("Kullanıcı Bilgileri:\n- Geçmiş AKTS: 127\n- Mevcut GNO: 1.98")
    
    print("--- 1.53 BUG HESAPLAMA TESTİ ---")
    message1 = "Bu dönem 30 AKTS alıyorum, 10'u alttan. Dönem sonu GNO'mu 2.30 yapmak istiyorum, kaç ortalama yapmam lazım?"
    update1 = MockUpdate(message1)
    await bot.handle_message(update1, None)

asyncio.run(test_gpa_flow())

