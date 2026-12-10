from pace_runtime import require_safe_runtime

require_safe_runtime()

from functools import lru_cache
from inspect import signature
import os
import re
from openai import AsyncOpenAI
from config import DEEPSEEK_API_KEY, NOTION_DAILY_PAGE_ID
import notion_service
import memory_service
import logging

logger = logging.getLogger(__name__)

DEEPSEEK_DISABLED = "Lütfen DEEPSEEK_API_KEY ortam değişkenini yapılandırın."


@lru_cache(maxsize=1)
def _deepseek_client(key):
    if not key:
        raise RuntimeError(DEEPSEEK_DISABLED)
    # Newer SDK versions infer additional OpenAI credentials from the environment.
    supported = signature(AsyncOpenAI).parameters
    no_ambient_credentials = {
        name: "" for name in ("admin_api_key", "webhook_secret") if name in supported
    }
    return AsyncOpenAI(
        api_key=key, base_url="https://api.deepseek.com",
        organization="", project="", **no_ambient_credentials,
    )


async def _deepseek_completion(**options):
    return await _deepseek_client(DEEPSEEK_API_KEY).chat.completions.create(**options)

chat_histories = {} 
active_courses = {} # chat_id -> (alias, page_id)

def add_to_history(chat_id: int, role: str, content: str):
    if chat_id not in chat_histories:
        chat_histories[chat_id] = []
    chat_histories[chat_id].append({"role": role, "content": content})
    if len(chat_histories[chat_id]) > 10:
        chat_histories[chat_id] = chat_histories[chat_id][-10:]

from datetime import datetime, timedelta, timezone

def get_history(chat_id: int) -> list:
    return chat_histories.get(chat_id, [])

def build_base_system_prompt() -> str:
    user_memory = memory_service.get_user_memory()
    
    # Zaman çapası (Time Anchor) - Logical Day Shift (Gece Kuşu Kalkanı)
    tr_tz = timezone(timedelta(hours=3))
    now = datetime.now(tr_tz)
    days = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    months = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
    
    real_today_str = f"{now.day} {months[now.month-1]} {now.year}, {days[now.weekday()]}"
    current_time_str = now.strftime('%H:%M')
    
    if now.hour < 3:
        logical_now = now - timedelta(days=1)
        logical_day_str = f"{logical_now.day} {months[logical_now.month-1]} {logical_now.year}, {days[logical_now.weekday()]}"
        time_context = f"ŞU ANKİ GERÇEK ZAMAN: {real_today_str} (Saat: {current_time_str}).\nGECE KUŞU KALKANI (DİKKAT): Şu an saat gece 03:00'ü geçmediği için, mesai ve çalışma anlamında gün henüz BİTMEDİ. Kullanıcı senden 'bugünün planını' veya görevlerini istediğinde, mantıksal olarak halen DÜN olan '{logical_day_str}' gününde olduğumuzu varsayacak ve planları buna göre değerlendireceksin. Ancak takvimsel olarak saat veya tarih sorulursa gerçek zamanı ({days[now.weekday()]} gününe bağlayan gece olduğumuzu) belirtebilirsin."
    else:
        time_context = f"ŞU ANKİ ZAMAN: Bugün {real_today_str}. (Saat: {current_time_str}). Planlama ve tarih hesaplamalarını bu referansa göre yap."
    
    return f"""Sen Pace'sin, kullanıcının Akademik Yönetim ve Not Asistanısın.

{time_context}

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

async def generate_response(chat_id: int, prompt: str, system_context: str, *, raise_on_error=False) -> str:
    if not DEEPSEEK_API_KEY:
        return DEEPSEEK_DISABLED
        
    messages = [{"role": "system", "content": system_context}]
    messages.extend(get_history(chat_id))
    messages.append({"role": "user", "content": prompt})
    
    try:
        response = await _deepseek_completion(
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
        if raise_on_error:
            raise
        return f"Üzgünüm, yanıt üretirken bir hata oluştu: {e}"

# --- PROCESS FUNCTIONS ---


async def get_intent(message: str, chat_id: int) -> str:
    if not DEEPSEEK_API_KEY:
        return "NO_SEARCH"
    identity_content = memory_service.get_user_memory()
    mappings = await notion_service.extract_page_mappings(identity_content)
    mappings.update(notion_service.discovered_subpages)
    
    mappings_str = "\n".join([f"- {alias} (ID: {page_id})" for alias, page_id in mappings.items()])
    
    active_ctx = ""
    if chat_id in active_courses:
        alias, page_id = active_courses[chat_id]
        local_content = memory_service.get_course_memory(alias)
        if local_content:
            outline_match = re.search(r"## Topic Outline.*?(?=## Synced Cache|\Z)", local_content, re.DOTALL)
            if outline_match:
                active_ctx = f"Aktif Ders: {alias}\n{outline_match.group(0)}"
    
    intent_extraction_prompt = f"""Kullanıcının aşağıdaki mesajının niyetini analiz et.

Mevcut Notion Sayfaları Haritası (Katalog):
{mappings_str if mappings else 'Yok'}

ctx_text = f"Şu an aktif olan bağlam (Oturumdaki Ders Outline'ı):\n{active_ctx}" if active_ctx else ""

Görev:
1. Mesaj, elimizdeki Notion Haritası'ndaki HERHANGİ BİR sayfayla anlamsal olarak (kısaltmalar, eşanlamlılar, sokak ağzı dahil) eşleşiyorsa: SADECE "ID: <sayfa_id>|ALIAS: <sayfa_adi>" döndür. 
   - ÖRNEK: Kullanıcı "dif notları" veya "dif çıkmışlar" derse ve haritada "p2.1 / dif plan" varsa, aradaki bağı sen kur ve o sayfanın ID'sini döndür.
   - ÖNEMLİ İSTİSNA: Kullanıcı "akademik takvim", "takvim" vb. kelimeler kullanırsa, bunu doğrudan Transkript & Not Durumu sayfasına eşle ve SADECE "ID: 88949209072549419a5805829d5e82b7|ALIAS: transkript & not durumu" döndür.
2. Mesaj aktif dersteki belirli bir konunun DETAYINI istiyorsa ve bu konu "Topic Outline" içinde varsa: SADECE "FETCH_BLOCK: <block_id>" döndür. (Eğer o konu outline'da yoksa veya sayfa tamamen isteniyorsa NO_SEARCH dön).
3. Mesaj Katalog'daki HİÇBİR sayfayla anlamsal olarak bağdaşmıyorsa ve Notion'da aranması gereken yepyeni, bilinmeyen genel bir kelime ise: SADECE "SEARCH: <arama_kelimesi>" döndür.
4. Kullanıcı açıkça bir Notion sayfasına analiz/not/yazı eklenmesini (yazılmasını) istediğinde: SADECE "APPEND_PAGE: <page_id>|CONTENT_TYPE: <konu/analiz>" döndür.
  - ÖNEMLİ İSTİSNA: Kullanıcı "buraya yaz", "sohbete yaz", "Notion'a değil", "Notion'a yazma", "ekrana yaz" gibi ifadeler kullanıyorsa KESİNLİKLE APPEND_PAGE döndürme! Doğrudan "NO_SEARCH" döndür.
5. Mesaj sohbet, genel bağlam veya mevcut Synced Cache'te zaten olabilecek bir takip sorusu ise: SADECE "NO_SEARCH" döndür.
6. Kullanıcı GNO, GPA, not ortalaması hedefi veya kredi hesaplaması gibi matematiksel bir hesap istiyorsa: SADECE "CALCULATE_GPA" döndür.

Mesaj: "{message}"
SADECE istenilen formatta yanıt ver (örn: ID: xyz, FETCH_BLOCK: abc, NO_SEARCH vs)."""

    try:
        intent_response = await _deepseek_completion(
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
    if not DEEPSEEK_API_KEY:
        return DEEPSEEK_DISABLED
    notion_context = ""
    
    if search_result.startswith("ID:"):
        parts = search_result.replace("ID:", "").split("|ALIAS:")
        page_id = notion_service.normalize_notion_id(parts[0])
        alias = parts[1].strip() if len(parts) > 1 else page_id
        if not page_id:
            logger.warning("Niyet çıktısındaki geçersiz Notion ID yok sayıldı.")
            return await generate_response(chat_id, message, build_base_system_prompt())
        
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
        block_id = notion_service.normalize_notion_id(search_result.replace("FETCH_BLOCK:", ""))
        if not block_id:
            logger.warning("Niyet çıktısındaki geçersiz blok ID yok sayıldı.")
            return await generate_response(chat_id, message, build_base_system_prompt())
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
    if not DEEPSEEK_API_KEY:
        return DEEPSEEK_DISABLED
    system_prompt = build_base_system_prompt()
    
    if NOTION_DAILY_PAGE_ID:
        page_content = await notion_service.get_cached_page_content(NOTION_DAILY_PAGE_ID, force_refresh=True)
        system_prompt += f"\n\n[Sistem Notu: Bugünün planlama sayfası içeriği:]\n{page_content}"
        prompt = "Lütfen bugünkü planlama sayfamı özetle."
    else:
        prompt = "Sistemimde NOTION_DAILY_PAGE_ID yapılandırılmamış, bunu bana bildir."
        
    return await generate_response(chat_id, prompt, system_prompt)

async def process_ders_command(ders_adi: str, chat_id: int) -> str:
    if not DEEPSEEK_API_KEY:
        return DEEPSEEK_DISABLED
    system_prompt = build_base_system_prompt()
    
    identity_content = memory_service.get_user_memory()
    mappings = await notion_service.extract_page_mappings(identity_content)
    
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
    if not DEEPSEEK_API_KEY:
        raise RuntimeError(DEEPSEEK_DISABLED)
    content = await notion_service.get_cached_page_content(page_id, force_refresh=True)
    prompt = f"""Kullanıcı senden aşağıdaki sayfanın EN ALTINA bir içerik eklemeni/yazmanı istiyor.
SADECE Notion'a doğrudan eklenecek içeriği Markdown formatında yaz. Hiçbir meta-açıklama, 'İşte analiz:' veya '```markdown' kod bloğu ekleme. Doğrudan yazılacak metni ver.

Kullanıcının İsteği: {message}

Mevcut Sayfa İçeriği:
{content}
"""
    return await generate_response(
        chat_id, prompt, "Sen bir Notion yazıcısısın. Sadece eklenecek içeriği üret.",
        raise_on_error=True,
    )

async def generate_summary(content: str) -> str:
    if not DEEPSEEK_API_KEY:
        return DEEPSEEK_DISABLED
    try:
        response = await _deepseek_completion(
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

def parse_static_memory_variables(memory_text: str) -> dict:
    # Markdown formatlarını (yıldız, alt çizgi vs.) temizle ki regex takılmasın
    clean_text = memory_text.replace('*', '').replace('_', '')
    
    akts_past_match = re.search(r'(?i)geçmiş\s*akts\s*[:\-\=]\s*(\d+)', clean_text)
    gno_match = re.search(r'(?i)mevcut\s*gno\s*[:\-\=]\s*(\d[\.\,]\d+)', clean_text)
    akts_term_match = re.search(r'(?i)aktif\s*dönem\s*akts\s*[:\-\=]\s*(\d+)', clean_text)
    akts_retaken_match = re.search(r'(?i)alttan\s*akts\s*[:\-\=]\s*(\d+)', clean_text)
    
    return {
        "akts_past": int(akts_past_match.group(1)) if akts_past_match else 0,
        "gno_current": float(gno_match.group(1).replace(',', '.')) if gno_match else 0.0,
        "akts_term_total": int(akts_term_match.group(1)) if akts_term_match else 0,
        "akts_retaken": int(akts_retaken_match.group(1)) if akts_retaken_match else 0
    }

async def extract_gpa_variables(message: str, chat_id: int) -> dict:
    if not DEEPSEEK_API_KEY:
        return {}
    prompt = f"""Sen bir JSON çıkarıcısın. SADECE kullanıcının SON MESAJINDA açıkça belirttiği sayısal değerleri JSON formatında dön.
KURAL: Kullanıcının mesajında açıkça geçmeyen alanlar için KESİNLİKLE sayı uydurma veya arama yapma, o alanları null olarak bırak.
Kullanıcı "2.50 yapmak için" diyorsa calculation_type "target", "AA alırsam GNO'm kaç olur" diyorsa calculation_type "simulate" yap.

Kullanıcı Mesajı: {message}

Beklenen JSON Formatı:
{{
    "akts_past": int veya null,
    "gno_current": float veya null,
    "akts_term_total": int veya null,
    "akts_retaken": int veya null,
    "gno_target": float veya null,
    "term_gpa_simulated": float veya null,
    "calculation_type": "target veya simulate"
}}
"""
    try:
        response = await _deepseek_completion(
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
    if not DEEPSEEK_API_KEY:
        return DEEPSEEK_DISABLED
    variables = await extract_gpa_variables(message, chat_id)
    if not variables:
        return "Matematiksel değişkenleri ayıklayamadım. Lütfen değerleri daha net belirtin."
        
    # Bellekten güncel değerleri Regex ile çek
    memory_text = memory_service.get_user_memory()
    static_vars = parse_static_memory_variables(memory_text)
    
    # LLM null döndüyse, statik bellekten tamamla (Fallback)
    akts_past = variables.get("akts_past") if variables.get("akts_past") is not None else static_vars["akts_past"]
    gno_current = variables.get("gno_current") if variables.get("gno_current") is not None else static_vars["gno_current"]
    akts_term_total = variables.get("akts_term_total") if variables.get("akts_term_total") is not None else static_vars["akts_term_total"]
    akts_retaken = variables.get("akts_retaken") if variables.get("akts_retaken") is not None else static_vars["akts_retaken"]
        
    # Mevcut değişken atamalarını güvenli hale getir
    raw_simulated = variables.get("term_gpa_simulated")
    term_gpa_simulated = float(raw_simulated) if raw_simulated is not None else 0.0
    
    if variables.get("calculation_type") == "simulate":
        calc_result = calculator_service.simulate_forward_gpa(
            akts_past=akts_past,
            gno_current=gno_current,
            akts_term_total=akts_term_total,
            akts_retaken=akts_retaken,
            term_gpa_simulated=term_gpa_simulated
        )
        if not calc_result.get("success"):
            return f"Hesaplama sırasında bir hata oluştu: {calc_result.get('error')}"
    else:
        calc_result = calculator_service.calculate_gpa_target(
            akts_past=akts_past,
            gno_current=gno_current,
            akts_term_total=akts_term_total,
            akts_retaken=akts_retaken,
            gno_target=variables.get("gno_target", 0.0)
        )
        if not calc_result.get("success"):
            return f"Hesaplama sırasında bir hata oluştu: {calc_result.get('error')}"
            
    # Veri şemasını formatla
    calc_json = json.dumps(calc_result, indent=2, ensure_ascii=False)
    
    # Sadece GPA için özel izole edilmiş ve sözcü moduna çekilmiş System Prompt
    spokesperson_prompt = f"""Sen bir Veri Sözcüsüsün (Data Presenter). Sana verilen JSON verisindeki 'status', 'difficulty_band' ve 'verified_distribution_scenario' alanları %100 kesinleşmiş, Python tarafından onaylanmış matematiksel gerçeklerdir.
GÖREVİN: Bu veriyi asla yargılama, kendi mantığınla 'bu imkansız' veya 'çok zor' gibi yorumlar katma. Sadece sana verilen JSON nesnesindeki gerçekleri Berk'e net, kararlı ve motive edici bir dille aktar.

Veri Şeması:
{calc_json}
"""
    
    # Zero-shot çağrısı (Geçmiş sohbet yok)
    try:
        response = await _deepseek_completion(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": spokesperson_prompt},
                {"role": "user", "content": message}
            ],
            temperature=0.1,
            max_tokens=800
        )
        assistant_reply = response.choices[0].message.content
        
        # GNO sorgusunu sohbet geçmişine yine de ekleyelim ki sonraki genel sohbetlerde bağlam kopmasın
        add_to_history(chat_id, "user", message)
        add_to_history(chat_id, "assistant", assistant_reply)
        
        return assistant_reply
    except Exception as e:
        logger.error(f"GPA Sözcü LLM hatası: {e}")
        return f"Üzgünüm, analiz üretirken bir hata oluştu: {e}"
