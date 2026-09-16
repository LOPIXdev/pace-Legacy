import asyncio
import logging
import sys
from config import DEEPSEEK_API_KEY
import ai_service
import bot
import memory_service

sys.stdout.reconfigure(encoding='utf-8')
logging.basicConfig(level=logging.INFO, stream=sys.stdout)

async def test_vulnerabilities():
    print("--- V1.40 TEST: Hedef Hesaplama ---")
    # Simulate a target query
    reply = await ai_service.process_gpa_command("Dönem sonu hedefim 2.50 GNO yapmak.", 1234)
    print("\n[AI RESPONSE]\n", reply)

asyncio.run(test_vulnerabilities())

