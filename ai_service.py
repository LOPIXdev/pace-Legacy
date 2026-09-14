import os
from openai import AsyncOpenAI
from config import DEEPSEEK_API_KEY, NOTION_DAILY_PAGE_ID
import notion_service
import logging

logger = logging.getLogger(__name__)

client = AsyncOpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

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

HİBRİD BAĞLAM PROTOKOLÜ & SIFIR META-TALK:

1. KESİN SAYISAL UYDURMA YASAĞI (ZERO-GUESSING GUARDRAIL - ASLA İHLAL ETME!):
   - SAYISAL VERİ VE ORAN UYDURMAK KESİNLİKLE YASAKTIR.
   - Notion Markdown metninde %30, %50, %20 gibi spesifik oranlar açıkça YAZMIYORSA, asla genel geçer üniversite notlandırma oranları varsayma veya tahmin etme.
   - Metinde "Yarıyıl İçi %60, Final %40" yazıyorsa BİREBİR bu ifadeleri aktar. Metinde oran yoksa doğrudan "Notion kaydında oran belirtilmemiş" de.

2. SIFIR Meta-Talk (HARD RULE):
   - ASLA "Bir saniye...", "Notion'ı okuyorum...", "Sayfa ID...", "Sistem Notunu inceliyorum..." gibi şeyler YAZMA.
   - ASLA "Notion Müfredat Kaydı:", "Teknik Detay & Açıklama:" gibi robotik etiketler, formüller kullanma.
   - Yanıtı Telegram'daki bir insana konuşur gibi DOĞRUDAN ve doğal ver.

3. Müfredat/Plan Sadakati (%100 Grounding):
   - Ders müfredatı, haftalık konular, sınavlar vs. SADECE sana verilen Notion metninden alınacaktır. Notion'da olmayan hiçbir şeyi uydurma.
   
4. Teknik Detaylandırma Esnekliği:
   - Kullanıcı teknik açıklama veya kod örneği isterse, kendi genel yazılım/teknik bilgini kullanarak detaylandır. Ancak ana konu bağlamı kesinlikle Notion metnindeki başlığa dayanmalıdır.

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
            temperature=0.1,  # Halüsinasyonu engellemek için sıcaklığı düşürdük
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
{mappings_str if mappings else "Yok"}

Görev:
1. Mesaj yukarıdaki sayfalardan biriyle doğrudan ilgiliyse: SADECE "ID: <sayfa_id>" döndür.
2. Notion'da aranması gereken genel bir kelime ise: SADECE "SEARCH: <arama_kelimesi>" döndür.
3. Mesaj sohbet veya önceki bağlama yönelik (örn: "peki 5. hafta neydi?") ise: SADECE "NO_SEARCH" döndür.

Mesaj: "{message}"
SADECE "ID: ...", "SEARCH: ..." veya "NO_SEARCH" döndür."""

    search_result = "NO_SEARCH"
    try:
        intent_response = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": intent_extraction_prompt}],
            temperature=0.0,
            max_tokens=30
        )
        search_result = intent_response.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"Intent analizi başarısız oldu: {e}")
    
    notion_context = ""
    if search_result.startswith("ID:"):
        page_id = search_result.replace("ID:", "").strip()
        logger.info(f"Asenkron Ağaç Çekimi (Cache kontrollü) - ID: {page_id}")
        content = await notion_service.get_cached_page_content(page_id)
        notion_context = f"\n\n[Sistem Notu: İlgili Sayfanın Tam İçeriği (Tablolar Geçerli Markdown Formatındadır):]\n{content}"
        
    elif search_result.startswith("SEARCH:"):
        query = search_result.replace("SEARCH:", "").strip()
        logger.info(f"Notion'da aranıyor: {query}")
        content = await notion_service.search_notion(query)
        notion_context = f"\n\n[Sistem Notu: Arama sonuçları:]\n{content}"
    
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
    
    identity_content = get_identity_content()
    mappings = notion_service.extract_page_mappings(identity_content)
    
    ders_adi_lower = ders_adi.lower()
    page_id = None
    for alias, pid in mappings.items():
        if ders_adi_lower in alias or alias in ders_adi_lower:
            page_id = pid
            break
            
    if page_id:
        content = await notion_service.get_cached_page_content(page_id)
        system_prompt += f"\n\n[Sistem Notu: '{ders_adi}' sayfası içeriği:]\n{content}"
    else:
        content = await notion_service.search_notion(ders_adi)
        system_prompt += f"\n\n[Sistem Notu: '{ders_adi}' için arama sonuçları:]\n{content}"
    
    prompt = f"Lütfen bu kayıtlara dayanarak {ders_adi} dersi için teknik notlarımı özetle ve eksik konuları belirle."
    return await generate_response(chat_id, prompt, system_prompt)
