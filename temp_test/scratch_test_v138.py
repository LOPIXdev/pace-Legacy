import asyncio
import logging
import sys
from config import DEEPSEEK_API_KEY
import ai_service
import bot
import memory_service

sys.stdout.reconfigure(encoding='utf-8')
logging.basicConfig(level=logging.INFO, stream=sys.stdout)

class MockMessage:
    async def reply_text(self, text):
        print(f"[Telegram Reply]: {text}")
        return MockMessage()
        
    async def edit_text(self, text):
        print(f"[Telegram Edit]: {text}")

class MockUpdate:
    def __init__(self, text):
        self.message = type('obj', (object,), {'text': text, 'chat_id': 9999, 'reply_text': MockMessage().reply_text})()

async def test_vulnerabilities():
    print("--- VAKA 1: Math Engine Fix Testi ---")
    msg1 = "Nanoteknoloji ve Yönetim organizasyon dersinden AA yerine CB alırsam dönem sonu GNOm kaç olur?"
    upd1 = MockUpdate(msg1)
    await bot.handle_message(upd1, None)
    
    print("\n--- VAKA 2: Notion Confirmation Interceptor Testi ---")
    msg2 = "Bu hafta Yönetim dersine her gün 2 saat yoğun çalışma ekle, Notion'a yaz."
    upd2 = MockUpdate(msg2)
    await bot.handle_message(upd2, None)
    
    print("\n--- Kullanıcı Onay Veriyor ---")
    msg3 = "Evet onaylıyorum"
    upd3 = MockUpdate(msg3)
    await bot.handle_message(upd3, None)

asyncio.run(test_vulnerabilities())

