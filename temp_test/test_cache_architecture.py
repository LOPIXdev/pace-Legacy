import asyncio
import ai_service
import memory_service
import os
import sys
import codecs

if sys.stdout.encoding != 'utf-8':
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')

async def main():
    chat_id = 888888 # Fake chat id for cache testing
    
    print("=== ADIM 1: SKELETON OLUŞTURMA ===")
    # web tasarımı sayfa id
    page_id = "188b4b23-99ee-4271-a566-fca3fdbea230" 
    
    # Fake bir outline (test amaçlı LLM'i block_id'ye yönlendirmek için)
    outline = {
        "HTML Medya Etiketleri Detayları": page_id  # Gerçek block ID yerine sayfa id veriyoruz test için
    }
    memory_service.create_skeleton_cache("web_tasar_m_", page_id, outline)
    print("Skeleton oluşturuldu.")
    
    # Active course'u ayarla ki sistem bilsin
    ai_service.active_courses[chat_id] = ("web_tasar_m_", page_id)
    
    print("\n=== ADIM 2: CACHE-MISS TESTİ (CANLI ÇEKİM) ===")
    q1 = "HTML Medya Etiketleri Detayları nelerdir?"
    print(f"\nSoru 1: {q1}")
    r1 = await ai_service.process_free_text(q1, chat_id)
    print(f"Yanıt 1: {r1}")
    
    print("\n[DELTA KONTROLÜ]")
    content = memory_service.get_course_memory("web_tasar_m_")
    if "Auto-Synced" in content:
        print("✅ Delta append başarıyla çalıştı ve veriler önbelleğe yazıldı!")
    else:
        print("❌ Delta append başarısız.")
        
    print("\n=== ADIM 3: CACHE-HIT TESTİ (YERELDEN OKUMA) ===")
    q2 = "peki medya etiketlerinde resim nasıl ekleniyor?"
    print(f"\nSoru 2: {q2}")
    r2 = await ai_service.process_free_text(q2, chat_id)
    print(f"Yanıt 2: {r2}")
    
    print("\n=== TÜM TESTLER TAMAMLANDI ===")

if __name__ == "__main__":
    asyncio.run(main())

