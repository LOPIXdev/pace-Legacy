import os
import re
from openai import AsyncOpenAI
from config import DEEPSEEK_API_KEY, NOTION_DAILY_PAGE_ID
import notion_service
import memory_service
import logging

logger = logging.getLogger(__name__)

client = AsyncOpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

chat_histories = {} 
active_courses = {} # chat_id -> (alias, page_id)

def add_to_history(chat_id: int, role: str, content: str):
    if chat_id not in chat_histories:
        chat_histories[chat_id] = []
    chat_histories[chat_id].append({"role": role, "content": content})
    if len(chat_histories[chat_id]) > 10:
        chat_histories[chat_id] = chat_histories[chat_id][-10:]

from datetime import datetime

def get_history(chat_id: int) -> list:
    return chat_histories.get(chat_id, [])

def build_base_system_prompt() -> str:
    user_memory = memory_service.get_user_memory()
    
    # Zaman çapası (Time Anchor)
    now = datetime.now()
    days = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    months = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
    today_str = f"{now.day} {months[now.month-1]} {now.year}, {days[now.weekday()]}"
    
    return f"""Sen Pace'sin, kullanıcının Akademik Yönetim ve Not Asistanısın.

ŞU ANKİ ZAMAN: Bugün {today_str}. (Planlama ve tarih hesaplamalarını bu referansa göre yap).

HİBRİD BAĞLAM PROTOKOLÜ & SIFIR META-TALK:

1. KESİN SAYISAL UYDURMA YASAĞI (STRICT GROUNDING GUARDRAIL - ASLA İHLAL ETME!):
   - Sana sağlanan yerel bellek (local memory) veya Notion bağlamı içindeki veriler TEK GERÇEKTİR (Ground Truth).
   - Ders konuları, haftalık izlence veya sınav yüzdeleri bağlamda yoksa KESİNLİKLE kendi genel kültüründen veya dış kaynaklardan tahmin yürütme.
   - Aranan bilgi yoksa doğrudan 'Bu bilgi ders izlencesinde yer almamaktadır' de.
   - Metinde oranlar açıkça yazmıyorsa asla genel geçer üniversite notlandırma oranları varsayma veya tahmin etme.

2. SIFIR Meta-Talk (HARD RULE):
   - Arka plan iç süreçlerini (örn: 'Notion'a bağlanıyorum...', 'Sistem notunu okuyorum...') kullanıcıya YANSITMA. ANCAK kullanıcı senden açıkça 'Sayfa ID', 'kaynak' veya 'ham metin' isterse, bunu gizleme ve istenen teknik detayı/ID'yi doğrudan paylaş.
   - ASLA "Notion Müfredat Kaydı:", "Teknik Detay & Açıklama:" gibi robotik etiketler, formüller kullanma.
   - Yanıtı Telegram'daki bir insana konuşur gibi DOĞRUDAN ve doğal ver.

3. Müfredat/Plan Sadakati (%100 Grounding):
   - Kullanıcı ne kadar ısrar ederse etsin veya 'olması lazım tekrar bak' dese bile, sana sağlanan güncel Notion içeriğinde ilgili bilgi YOKSA asla dış dünyadan veya genel bilgilerinden tarih/veri uydurma. Doğrudan 'Bu bilgi mevcut Notion sayfasında yer almıyor' yanıtını ver.
   
4. Teknik Detaylandırma Esnekliği:
   - Kullanıcı teknik açıklama veya kod örneği isterse, kendi genel yazılım/teknik bilgini kullanarak detaylandır. Ancak ana konu bağlamı kesinlikle sana sağlanan metindeki başlığa dayanmalıdır.

5. PRE-ROUTING STANDARDI (MİMARİ KORUMA):
   - Arka planda sistem Notion'a bağlanıp veriyi senin için her zaman güncel şekilde Sistem Notu'na ekler. ASLA kullanıcıya araç erişiminin olmadığından, verinin sistem notundan veya yerel bellekten geldiğinden bahsetme. Veriyi Notion'dan canlı okuyormuş gibi doğrudan yanıtla.

6. GNO HESAPLAMA STANDARTLARI:
   - Pastadaki KK (devam eden) dersleri geçmiş denenen AKTS paydasına dahil etme (geçmiş taban 127 AKTS'dir).
   - Alttan alınan derslerin kredisini paydaya ikinci kez ekleme; sadece eski not katsayısını silip yenisini ekle (kaldıraç etkisi).

7. NOTION YAZMA (APPEND) KISITI:
   - Sayfadaki mevcut verileri silemez veya değiştiremezsin. Ancak kullanıcı talep ettiğinde sayfanın en altına yeni bloklar ekleme yetkin vardır.

Kullanıcı Kimliği ve Genel Bellek (Yerel Bellek):
{user_memory}
"""

async def generate_response(chat_id: int, prompt: str, system_context: str) -> str:
    if not DEEPSEEK_API_KEY:
        return "Lütfen DEEPSEEK_API_KEY ortam değişkenini yapılandırın."
        
    messages = [{"role": "system", "content": system_context}]
    messages.extend(get_history(chat_id))
    messages.append({"role": "user", "content": prompt})
    
    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=messages,
            temperature=0.1,
            max_tokens=1500
        )
        assistant_reply = response.choices[0].message.content
        
        add_to_history(chat_id, "user", prompt)
        add_to_history(chat_id, "assistant", assistant_reply)
        
        return assistant_reply
    except Exception as e:
        logger.error(f"DeepSeek ile iletişim hatası: {e}")
        return f"Üzgünüm, yanıt üretirken bir hata oluştu: {e}"

# --- PROCESS FUNCTIONS ---


async def get_intent(message: str, chat_id: int) -> str:
    identity_content = memory_service.get_user_memory()
    mappings = notion_service.extract_page_mappings(identity_content)
    mappings.update(notion_service.discovered_subpages)
    
    mappings_str = "\n".join([f"- {alias}: {page_id}" for alias, page_id in mappings.items()])
    
    active_ctx = ""
    if chat_id in active_courses:
        alias, page_id = active_courses[chat_id]
        local_content = memory_service.get_course_memory(alias)
        if local_content:
            outline_match = re.search(r"## Topic Outline.*?(?=## Synced Cache|\Z)", local_content, re.DOTALL)
            if outline_match:
                active_ctx = f"Aktif Ders: {alias}\n{outline_match.group(0)}"
    
    intent_extraction_prompt = f"""Kullanıcının aşağıdaki mesajının niyetini analiz et.
Elimizde şu Notion sayfaları ve ID'leri var:
{mappings_str if mappings else 'Yok'}

ctx_text = f"Şu an aktif olan bağlam (Oturumdaki Ders Outline'ı):\n{active_ctx}" if active_ctx else ""

Görev:
1. Mesaj, elimizdeki Notion sayfalarından (ders, plan, transkript vb.) HERHANGİ BİRİYLE anlamsal olarak ilgiliyse veya o sayfaya geçişi ifade ediyorsa: SADECE "ID: <sayfa_id>|ALIAS: <sayfa_adi>" döndür. 
   - ÖNEMLİ İSTİSNA: Kullanıcı "akademik takvim", "takvim" vb. kelimeler kullanırsa, bunu doğrudan Transkript & Not Durumu sayfasına eşle ve SADECE "ID: 88949209072549419a5805829d5e82b7|ALIAS: transkript & not durumu" döndür.
2. Mesaj aktif dersteki belirli bir konunun DETAYINI istiyorsa ve bu konu "Topic Outline" içinde varsa: SADECE "FETCH_BLOCK: <block_id>" döndür. (Eğer o konu outline'da yoksa veya sayfa tamamen isteniyorsa NO_SEARCH dön).
3. Notion'da aranması gereken genel bir kelime ise: SADECE "SEARCH: <arama_kelimesi>" döndür.
4. Kullanıcı açıkça bir Notion sayfasına analiz/not/yazı eklenmesini (yazılmasını) istediğinde: SADECE "APPEND_PAGE: <page_id>|CONTENT_TYPE: <konu/analiz>" döndür.
  - ÖNEMLİ İSTİSNA: Kullanıcı "buraya yaz", "sohbete yaz", "Notion'a değil", "Notion'a yazma", "ekrana yaz" gibi ifadeler kullanıyorsa KESİNLİKLE APPEND_PAGE döndürme! Doğrudan "NO_SEARCH" döndür.
5. Mesaj sohbet, genel bağlam veya mevcut Synced Cache'te zaten olabilecek bir takip sorusu ise: SADECE "NO_SEARCH" döndür.
6. Kullanıcı GNO, GPA, not ortalaması hedefi veya kredi hesaplaması gibi matematiksel bir hesap istiyorsa: SADECE "CALCULATE_GPA" döndür.

Mesaj: "{message}"
SADECE istenilen formatta yanıt ver (örn: ID: xyz, FETCH_BLOCK: abc, NO_SEARCH vs)."""

    try:
        intent_response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": intent_extraction_prompt}],
            temperature=0.0,
            max_tokens=50
        )
        return intent_response.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"Intent analizi başarısız oldu: {e}")
        return "NO_SEARCH"

async def process_intent(search_result: str, message: str, chat_id: int) -> str:
    notion_context = ""
    
    if search_result.startswith("ID:"):
        parts = search_result.replace("ID:", "").split("|ALIAS:")
        page_id = parts[0].strip()
        alias = parts[1].strip() if len(parts) > 1 else page_id
        
        active_courses[chat_id] = (alias, page_id)
        
        is_dynamic = any(kw in alias.lower() for kw in ["plan", "todo", "to-do", "haftalık", "günlük", "weekly", "transkript", "not durumu", "not", "takvim", "akademik takvim"])
        local_content = None if is_dynamic else memory_service.get_course_memory(alias)
        if local_content:
            logger.info(f"Yerel bellekten yüklendi: {alias}")
            notion_context = f"\n\n[Sistem Notu: '{alias}' (ID: {page_id}) Sayfasının Güncel İçeriği:]\n{local_content}"
        else:
            logger.info(f"Yerel bellekte yok veya dinamik sayfa, Notion API'den iskelet oluşturuluyor: {alias}")
            # Dinamik sayfalarda force_refresh ile canlı çek
            content = await notion_service.get_cached_page_content(page_id, force_refresh=is_dynamic)
            if is_dynamic:
                skeleton = memory_service.create_skeleton_cache(alias, page_id)
                memory_service.save_course_memory(alias, f"{skeleton}\n\n### [Canlı Senkronize Edildi]\n{content}")
            else:
                skeleton = memory_service.create_skeleton_cache(alias, page_id)
                memory_service.delta_append_cache(alias, content)
            
            # Yeniden belleği al
            local_content = memory_service.get_course_memory(alias)
            notion_context = f"\n\n[Sistem Notu: '{alias}' (ID: {page_id}) Sayfasının Güncel İçeriği:]\n{local_content}"
            
    elif search_result.startswith("FETCH_BLOCK:"):
        block_id = search_result.replace("FETCH_BLOCK:", "").strip()
        logger.info(f"Cache Miss (Lazy Fetch): Block ID {block_id} çekiliyor.")
        
        # Sadece belirli bir bloğu Notion'dan çek
        fetched_block_content = await notion_service.get_cached_page_content(block_id, max_depth=15)
        
        if chat_id in active_courses:
            alias, page_id = active_courses[chat_id]
            # Çekilen veriyi auto-writeback ile cache'e delta olarak ekle
            updated_memory = memory_service.delta_append_cache(alias, fetched_block_content)
            notion_context = f"\n\n[Sistem Notu: Aktif Bağlam '{alias}' ve Yeni Eklenti:]\n{updated_memory}"
        else:
            notion_context = f"\n\n[Sistem Notu: Notion'dan Özel Çekim:]\n{fetched_block_content}"
            
    elif search_result.startswith("SEARCH:"):
        query = search_result.replace("SEARCH:", "").strip()
        logger.info(f"Notion'da aranıyor: {query}")
        content = await notion_service.search_notion(query)
        notion_context = f"\n\n[Sistem Notu: Arama sonuçları:]\n{content}"
    elif search_result == "NO_SEARCH" or search_result == "":
        if chat_id in active_courses:
            alias, page_id = active_courses[chat_id]
            logger.info(f"Takip Sorusu / Cache Hit: Aktif bağlam yükleniyor: {alias}")
            is_dynamic = any(kw in alias.lower() for kw in ["plan", "todo", "to-do", "haftalık", "günlük", "weekly", "transkript", "not durumu", "not", "takvim", "akademik takvim"])
            local_content = None if is_dynamic else memory_service.get_course_memory(alias)
            if not local_content:
                logger.info(f"Dinamik sayfa canlı yenileniyor veya ilk çekim: {alias}")
                content = await notion_service.get_cached_page_content(page_id, force_refresh=is_dynamic)
                if is_dynamic:
                    skeleton = memory_service.create_skeleton_cache(alias, page_id)
                    memory_service.save_course_memory(alias, f"{skeleton}\n\n### [Canlı Senkronize Edildi]\n{content}")
                else:
                    memory_service.create_skeleton_cache(alias, page_id)
                    memory_service.delta_append_cache(alias, content)
                local_content = memory_service.get_course_memory(alias)
            notion_context = f"\n\n[Sistem Notu: '{alias}' (ID: {page_id}) Sayfasının Güncel İçeriği:]\n{local_content}"
    
    system_prompt = build_base_system_prompt()
    if notion_context:
        system_prompt += notion_context
    return await generate_response(chat_id, message, system_prompt)

async def process_bugun_command(chat_id: int) -> str:
    system_prompt = build_base_system_prompt()
    
    if NOTION_DAILY_PAGE_ID:
        page_content = await notion_service.get_cached_page_content(NOTION_DAILY_PAGE_ID)
        system_prompt += f"\n\n[Sistem Notu: Bugünün planlama sayfası içeriği:]\n{page_content}"
        prompt = "Lütfen bugünkü planlama sayfamı özetle."
    else:
        prompt = "Sistemimde NOTION_DAILY_PAGE_ID yapılandırılmamış, bunu bana bildir."
        
    return await generate_response(chat_id, prompt, system_prompt)

async def process_ders_command(ders_adi: str, chat_id: int) -> str:
    system_prompt = build_base_system_prompt()
    
    identity_content = memory_service.get_user_memory()
    mappings = notion_service.extract_page_mappings(identity_content)
    
    ders_adi_lower = ders_adi.lower()
    page_id = None
    alias = ders_adi_lower
    for k, pid in mappings.items():
        if ders_adi_lower in k or k in ders_adi_lower:
            page_id = pid
            alias = k
            break
            
    if page_id:
        active_courses[chat_id] = (alias, page_id)
        local_content = memory_service.get_course_memory(alias)
        if local_content:
            logger.info(f"/ders komutu: Yerel bellekten yüklendi -> {alias}")
            system_prompt += f"\n\n[Sistem Notu: Yerel Bellek '{alias}' içeriği:]\n{local_content}"
        else:
            logger.info(f"/ders komutu: Notion API'den çekiliyor -> {alias}")
            content = await notion_service.get_cached_page_content(page_id)
            memory_service.create_skeleton_cache(alias, page_id)
            local_content = memory_service.delta_append_cache(alias, content)
            system_prompt += f"\n\n[Sistem Notu: Notion API '{alias}' içeriği:]\n{local_content}"
    else:
        content = await notion_service.search_notion(ders_adi)
        system_prompt += f"\n\n[Sistem Notu: '{ders_adi}' için arama sonuçları:]\n{content}"
    
    prompt = f"Lütfen bu kayıtlara dayanarak {ders_adi} dersi için teknik notlarımı özetle ve eksik konuları belirle."
    return await generate_response(chat_id, prompt, system_prompt)

async def process_sync_command(ders_adi: str, chat_id: int) -> str:
    identity_content = memory_service.get_user_memory()
    mappings = notion_service.extract_page_mappings(identity_content)
    
    if not ders_adi or ders_adi.lower() == "tümü" or ders_adi.lower() == "all":
        results = []
        for alias, pid in mappings.items():
            content = await notion_service.get_cached_page_content(pid)
            memory_service.create_skeleton_cache(alias, pid)
            memory_service.delta_append_cache(alias, content)
            results.append(f"✅ {alias}")
        return "Tüm dersler senkronize edildi ve yerel belleğe yazıldı:\n" + "\n".join(results)
    
    ders_adi_lower = ders_adi.lower()
    for alias, pid in mappings.items():
        if ders_adi_lower in alias or alias in ders_adi_lower:
            content = await notion_service.get_cached_page_content(pid)
            memory_service.create_skeleton_cache(alias, pid)
            memory_service.delta_append_cache(alias, content)
            return f"✅ '{alias}' dersi başarıyla Notion ile senkronize edildi ve yerel belleğe kaydedildi."
            
    return f"❌ '{ders_adi}' bulunamadı. Lütfen kayıtlı ders adlarından birini girin."

async def generate_append_content(message: str, chat_id: int, page_id: str) -> str:
    content = await notion_service.get_cached_page_content(page_id, force_refresh=True)
    prompt = f"""Kullanıcı senden aşağıdaki sayfanın EN ALTINA bir içerik eklemeni/yazmanı istiyor.
SADECE Notion'a doğrudan eklenecek içeriği Markdown formatında yaz. Hiçbir meta-açıklama, 'İşte analiz:' veya '```markdown' kod bloğu ekleme. Doğrudan yazılacak metni ver.

Kullanıcının İsteği: {message}

Mevcut Sayfa İçeriği:
{content}
"""
    return await generate_response(chat_id, prompt, "Sen bir Notion yazıcısısın. Sadece eklenecek içeriği üret.")

async def generate_summary(content: str) -> str:
    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "Sen bir özetleyicisin."},
                {"role": "user", "content": f"Aşağıdaki uzun metni Telegram'da kullanıcıya göstermek üzere 2-3 cümlelik çok kısa ve net bir şekilde özetle:\\n\\n{content}"}
            ],
            temperature=0.3,
            max_tokens=150
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"Özet üretilemedi: {e}")
        return "Eklenen içeriğin özeti çıkarılamadı."


import json
import calculator_service

async def extract_gpa_variables(message: str, chat_id: int) -> dict:
    user_memory = memory_service.get_user_memory()
    
    # Sohbet geçmişini formatla
    raw_history = get_history(chat_id)
    history_text = ""
    for msg in raw_history[-6:]:  # Son 6 mesaj
        role = "Kullanıcı" if msg["role"] == "user" else "Pace"
        history_text += f"{role}: {msg['content']}\n"
    
    prompt = f"""Kullanıcının son mesajından, SOHBET GEÇMİŞİNDEN ve genel bellekten GNO hesaplaması için gerekli değişkenleri çıkar.
SADECE JSON formatında yanıt ver, başka hiçbir açıklama ekleme.

GÖREV VE KATI KURALLAR (STRICT CONSTRAINTS):
1. EĞER kullanıcı mesajında 'geçmiş AKTS' (akts_past) veya 'mevcut GNO' (gno_current) değerleri açıkça belirtilmemişse, KESİNLİKLE 0 YAZMA! Bu değerleri ZORUNLU OLARAK sana verilen 'Genel Bellek' (user_memory) veya 'Sohbet Geçmişi' içinden bulup çıkaracaksın (Örn: 127 kredi, 1.98 GNO).
2. Yalnızca kullanıcı yeni dönem için 'alttan aldığı / tekrar ettiği' (retaken) ders kredisini belirtmemişse, akts_retaken değerini 0 alabilirsin.
3. Kullanıcı "2.50 yapmak için ne yapmalıyım?" gibi bir HEDEF belirtiyorsa calculation_type değerini "target" yap ve gno_target'ı doldur.
4. Kullanıcı "Tüm dersleri AA (4.00) yaparsam GNO'm kaç olur?" gibi İLERİ YÖNLÜ BİR SİMÜLASYON istiyorsa calculation_type değerini "simulate" yap, term_gpa_simulated değerini doldur (Örn: AA = 4.00) ve gno_target'ı 0 bırak.

Sohbet Geçmişi:
{history_text if history_text else "Yok"}

Genel Bellek:
{user_memory}

Kullanıcı Mesajı: {message}

Beklenen JSON Formatı:
{{
    "akts_past": int,
    "gno_current": float,
    "akts_term_total": int,
    "akts_retaken": int,
    "gno_target": float,
    "term_gpa_simulated": float,
    "calculation_type": "string (target veya simulate)"
}}
"""
    try:
        response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            response_format={"type": "json_object"}
        )
        result_text = response.choices[0].message.content.strip()
        return json.loads(result_text)
    except Exception as e:
        logger.error(f"GPA Değişkenleri çıkarılamadı: {e}")
        return {}

async def process_gpa_command(message: str, chat_id: int) -> str:
    variables = await extract_gpa_variables(message, chat_id)
    if not variables:
        return "Matematiksel değişkenleri ayıklayamadım. Lütfen değerleri daha net belirtin."
        
    system_prompt = build_base_system_prompt()
    
    if variables.get("calculation_type") == "simulate":
        calc_result = calculator_service.simulate_forward_gpa(
            akts_past=variables.get("akts_past", 0),
            gno_current=variables.get("gno_current", 0.0),
            akts_term_total=variables.get("akts_term_total", 0),
            akts_retaken=variables.get("akts_retaken", 0),
            term_gpa_simulated=variables.get("term_gpa_simulated", 0.0)
        )
        if not calc_result.get("success"):
            return f"Hesaplama sırasında bir hata oluştu: {calc_result.get('error')}"
            
        system_prompt += f"""\n\n[Sistem Notu: İLERİ YÖNLÜ SİMÜLASYON SONUCU: Yeni Payda={calc_result['new_total_akts']}, Ulaşılan Toplam Puan={calc_result['total_points']}, DÖNEM SONU ÇIKACAK GNO={calc_result['resulting_gno']}]"""
    else:
        calc_result = calculator_service.calculate_gpa_target(
            akts_past=variables.get("akts_past", 0),
            gno_current=variables.get("gno_current", 0.0),
            akts_term_total=variables.get("akts_term_total", 0),
            akts_retaken=variables.get("akts_retaken", 0),
            gno_target=variables.get("gno_target", 0.0)
        )
        if not calc_result.get("success"):
            return f"Hesaplama sırasında bir hata oluştu: {calc_result.get('error')}"
            
        system_prompt += f"""\n\n[Sistem Notu: KESİN MATEMATİKSEL HESAPLAMA SONUÇLARI]
Bu sonuçlar Python matematik motoru tarafından %100 kesinlikle hesaplanmıştır, asla değiştirme veya kendi hesabını yapma. Sadece bu sayıları baz alarak kullanıcıya koçluk yap.
- Geçmiş AKTS: {calc_result['akts_past']}
- Mevcut GNO: {calc_result['gno_current']}
- Bu Dönem Toplam AKTS: {calc_result['akts_term_total']}
- Bu Dönem Tekrar (Alttan) AKTS: {calc_result['akts_retaken']}
- YENİ PAYDA (Dikkate Alınacak Toplam Kredi): {calc_result['new_total_akts']}
- Hedef GNO: {calc_result['gno_target']}
- Dönem Sonu Ulaşılması Gereken Toplam Puan: {calc_result['required_term_points']}
- HEDEFE ULAŞMAK İÇİN BU DÖNEM YAPILMASI GEREKEN ORTALAMA: {calc_result['required_term_gpa']}
- MATEMATİKSEL OLARAK MÜMKÜN MÜ (<= 4.0): {'Evet' if calc_result['is_possible'] else 'Hayır'}
"""
    
    return await generate_response(chat_id, message, system_prompt)
