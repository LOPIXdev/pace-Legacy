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
    print("--- GPA HESAPLAMA TESTİ ---")
    message = "Şu an GNO'm 1.98 ve geçmiş 127 kredi. Bu dönem 30 kredi alıyorum, 19 kredisi alttan. Hedefim 2.50 yapmak. Ne yapmam lazım?"
    update = MockUpdate(message)
    await bot.handle_message(update, None)

asyncio.run(test_gpa_flow())

