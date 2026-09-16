import asyncio
import logging
from config import DEEPSEEK_API_KEY
import ai_service
import bot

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
    print("--- MULTI-TURN GPA HESAPLAMA TESTİ ---")
    message1 = "Şu an GNO'm 1.98 ve geçmiş 127 kredi. Bu dönem 30 kredi alıyorum, 18 kredisi alttan. Hedefim 2.50 yapmak. Analiz yap."
    update1 = MockUpdate(message1)
    await bot.handle_message(update1, None)
    
    print("\n--- TAKİP SORUSU ---")
    message2 = "Peki GNO'mu bu dönem 3.80 yapabilir miyim?"
    update2 = MockUpdate(message2)
    await bot.handle_message(update2, None)

asyncio.run(test_gpa_flow())

