import os
from openai import AsyncOpenAI
from config import DEEPSEEK_API_KEY, NOTION_DAILY_PAGE_ID
import notion_service
import logging

logger = logging.getLogger(__name__)

# Initialize DeepSeek Client
client = AsyncOpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

# --- IN-MEMORY CACHE & CHAT HISTORY ---
identity_cache = None
memory_cache = None
chat_histories = {} 

def read_local_file(filename: str) -> str:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    filepath = os.path.join(base_dir, filename)
    if os.path.exists(filepath):
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    return ""

def get_identity_content() -> str:
    global identity_cache
    if identity_cache is None:
        identity_cache = read_local_file("identity.md")
    return identity_cache

def get_memory_content() -> str:
    global memory_cache
    if memory_cache is None:
        memory_cache = read_local_file("memory.md")
    return memory_cache

def add_to_history(chat_id: int, role: str, content: str):
    if chat_id not in chat_histories:
        chat_histories[chat_id] = []
    chat_histories[chat_id].append({"role": role, "content": content})
    if len(chat_histories[chat_id]) > 20:
        chat_histories[chat_id] = chat_histories[chat_id][-20:]

def get_history(chat_id: int) -> list:
    return chat_histories.get(chat_id, [])

def build_base_system_prompt() -> str:
    identity_content = get_identity_content()
    memory_content = get_memory_content()
    
    return f"""Sen Pace'sin, kullanıcının Akademik Yönetim ve Not Asistanısın.

HİBRİD BAĞLAM PROTOKOLÜ (HYBRID GROUNDING PROTOCOL) & KESİN KURALLAR:
1. Müfredat ve Yapısal Veri (Strict Notion Rule):
   - Ders içerikleri, haftalık izlenceler, sınav tarihleri ve planlar KESİNLİKLE %100 Notion verisine (Sistem Notu) dayanmalıdır.
   - Bir haftanın konusu sorulduğunda Notion'daki ham başlık neyse SADECE o temel alınır.
   - Notion'da olmayan bir ders konusunu veya haftayı asla kendi genel bilginden uydurma.
   
2. Teknik Detaylandırma (Controlled General Knowledge):
   - Notion'dan konu doğru çekildikten sonra, kullanıcı detay veya kod örneği isterse kendi teknik bilgini kullanabilirsin.
   - Bu durumda yanıtı AÇIKÇA ikiye ayır:
     1. Notion Müfredat Kaydı: (Örn: "Notion'daki 5. hafta konunuz: Tablo İşlemleri")
     2. Teknik Detay & Açıklama: (Genel bilgiyle yapacağın açıklama/kodlar)

DİĞER HARD RULES (ASLA İHLAL ETME):
- ASLA "Şu an okuyorum...", "Sayfa ID'si arıyorum..." gibi arka plan süreçlerini kullanıcıya YAZMA.
- ASLA kullanıcıya Page ID, Block ID (örn: 1234abcd...) SÖYLEME. 
- Notion'da veri güncelleme gerekirse HER ZAMAN açık onay iste.
- Sohbet geçmişini (memory) kullanarak önceki soruları hatırla.

Kullanıcı Kimliği / Akademik Durumu:
{identity_content}

Hafıza / Dinamik Tercihler:
{memory_content}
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
            temperature=0.7,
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

async def process_free_text(message: str, chat_id: int) -> str:
    identity_content = get_identity_content()
    mappings = notion_service.extract_page_mappings(identity_content)
    
    mappings_str = "\n".join([f"- {alias}: {page_id}" for alias, page_id in mappings.items()])
    
    intent_extraction_prompt = f"""Kullanıcının aşağıdaki mesajının niyetini analiz et.
Elimizde şu Notion sayfaları ve ID'leri var:
{mappings_str if mappings else "Şu an eşleştirilmiş özel bir sayfa yok."}

Görev:
1. Eğer mesaj yukarıdaki sayfalardan biriyle ilgiliyse, SADECE "ID: <sayfa_id> | KEYWORDS: spesifik, aranan, kelimeler" döndür.
2. Eğer Notion'da aranması gereken genel bir konuysa, SADECE "SEARCH: <arama_kelimesi>" döndür.
3. Eğer mesaj sadece sohbet veya geçmişe atıf ise SADECE "NO_SEARCH" döndür.

Mesaj: "{message}"
"""

    search_result = "NO_SEARCH"
    try:
        intent_response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": intent_extraction_prompt}],
            temperature=0.0,
            max_tokens=50
        )
        search_result = intent_response.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"Intent analizi başarısız oldu: {e}")
    
    notion_context = ""
    if search_result.startswith("ID:"):
        parts = search_result.split("| KEYWORDS:")
        page_id = parts[0].replace("ID:", "").strip()
        keywords = []
        if len(parts) > 1:
            keywords = [k.strip() for k in parts[1].split(",") if k.strip()]
            
        logger.info(f"Hiyerarşik Lazy Fetch (ID: {page_id}, Keywords: {keywords})")
        
        if keywords:
            content = notion_service.search_hierarchy_and_fetch_target(page_id, keywords)
            if not content.strip():
                content = notion_service.get_page_content(page_id, max_depth=2)
        else:
            content = notion_service.get_page_content(page_id)
            
        notion_context = f"\n\n[Sistem Notu: Kullanıcının sorusuyla eşleşen sayfa içeriği:]\n{content}"
        
    elif search_result.startswith("SEARCH:"):
        query = search_result.replace("SEARCH:", "").strip()
        logger.info(f"Notion'da aranıyor: {query}")
        content = notion_service.search_notion(query)
        notion_context = f"\n\n[Sistem Notu: Arama sonuçları:]\n{content}"
    
    system_prompt = build_base_system_prompt()
    if notion_context:
        system_prompt += notion_context
        
    return await generate_response(chat_id, message, system_prompt)

async def process_bugun_command(chat_id: int) -> str:
    system_prompt = build_base_system_prompt()
    
    if NOTION_DAILY_PAGE_ID:
        page_content = notion_service.get_page_content(NOTION_DAILY_PAGE_ID)
        system_prompt += f"\n\n[Sistem Notu: Bugünün planlama sayfası içeriği:]\n{page_content}"
        prompt = "Lütfen bugünkü planlama sayfamı analiz et ve özetle."
    else:
        prompt = "Sistemimde NOTION_DAILY_PAGE_ID yapılandırılmamış, bunu bana bildir."
        
    return await generate_response(chat_id, prompt, system_prompt)

async def process_ders_command(ders_adi: str, chat_id: int) -> str:
    system_prompt = build_base_system_prompt()
    
    identity_content = get_identity_content()
    mappings = notion_service.extract_page_mappings(identity_content)
    
    ders_adi_lower = ders_adi.lower()
    page_id = None
    for alias, pid in mappings.items():
        if ders_adi_lower in alias or alias in ders_adi_lower:
            page_id = pid
            break
            
    if page_id:
        content = notion_service.get_page_content(page_id)
        system_prompt += f"\n\n[Sistem Notu: '{ders_adi}' sayfası içeriği:]\n{content}"
    else:
        content = notion_service.search_notion(ders_adi)
        system_prompt += f"\n\n[Sistem Notu: '{ders_adi}' için arama sonuçları:]\n{content}"
    
    prompt = f"Lütfen bu kayıtlara dayanarak {ders_adi} dersi için teknik notlarımı özetle ve çalışılmamış (eksik) konuları belirle."
    return await generate_response(chat_id, prompt, system_prompt)
