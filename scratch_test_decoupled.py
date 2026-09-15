import asyncio
import logging
from config import DEEPSEEK_API_KEY
import ai_service
import notion_service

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

async def test_decoupled_flow():
    import bot
    
    # 1. Normal message test
    print("--- 1. NORMAL MESSAGE TEST ---")
    update1 = MockUpdate("Diferansiyel denklemler planımı getir")
    await bot.handle_message(update1, None)
    
    # 2. Append message test
    print("\n--- 2. APPEND MESSAGE TEST ---")
    update2 = MockUpdate("Dif buders not sayfasına append_test_decoupled notu ekle: 1. Async calisiyor mu? 2. Summary basarili mi?")
    await bot.handle_message(update2, None)
    
    # Let the background task finish
    print("Waiting for background task...")
    await asyncio.sleep(10)

asyncio.run(test_decoupled_flow())

