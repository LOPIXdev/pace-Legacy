import asyncio
import ai_service
import memory_service
import os
import sys
import codecs

if sys.stdout.encoding != 'utf-8':
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')

async def main():
    chat_id = 999999 # Fake chat id for testing
    
    print("=== ADIM 1: INITIAL SYNC (WEB TASARIMI) ===")
    sync_result = await ai_service.process_sync_command("web tasarımı", chat_id)
    print(sync_result)
    
    # Check if memory file exists
    memory_path = os.path.join(memory_service.COURSES_DIR, "web_tasar_m_.md") # because of sanitize_filename, ı -> _, but actually it sanitizes it properly based on unicode. Let's just check dir contents.
    print(f"\n[Dizin İçeriği]: {os.listdir(memory_service.COURSES_DIR)}")
    
    print("\n=== ADIM 2: VERİFİKASYON TESTİ ===")
    
    q1 = "Web Tasarımı 3. hafta konusu ne?"
    print(f"\nSoru 1: {q1}")
    r1 = await ai_service.process_free_text(q1, chat_id)
    print(f"Yanıt 1: {r1}")
    
    q2 = "peki 5. hafta?"
    print(f"\nSoru 2: {q2}")
    r2 = await ai_service.process_free_text(q2, chat_id)
    print(f"Yanıt 2: {r2}")
    
    q3 = "ilk 9 hafta konusunu sırala"
    print(f"\nSoru 3: {q3}")
    r3 = await ai_service.process_free_text(q3, chat_id)
    print(f"Yanıt 3: {r3}")

if __name__ == "__main__":
    asyncio.run(main())
