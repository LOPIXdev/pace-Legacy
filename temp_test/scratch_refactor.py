import codecs
import re

code = '''
async def get_intent(message: str, chat_id: int) -> str:
    identity_content = memory_service.get_user_memory()
    mappings = notion_service.extract_page_mappings(identity_content)
    mappings.update(notion_service.discovered_subpages)
    
    mappings_str = "\\n".join([f"- {alias}: {page_id}" for alias, page_id in mappings.items()])
    
    active_ctx = ""
    if chat_id in active_courses:
        alias, page_id = active_courses[chat_id]
        local_content = memory_service.get_course_memory(alias)
        if local_content:
            outline_match = re.search(r"## Topic Outline.*?(?=## Synced Cache|\\Z)", local_content, re.DOTALL)
            if outline_match:
                active_ctx = f"Aktif Ders: {alias}\\n{outline_match.group(0)}"
    
    intent_extraction_prompt = f"""Kullanıcının aşağıdaki mesajının niyetini analiz et.
Elimizde şu Notion sayfaları ve ID'leri var:
{mappings_str if mappings else 'Yok'}

ctx_text = f"Şu an aktif olan bağlam (Oturumdaki Ders Outline'ı):\\n{active_ctx}" if active_ctx else ""

Görev:
1. Mesaj, elimizdeki Notion sayfalarından (ders, plan, transkript vb.) HERHANGİ BİRİYLE anlamsal olarak ilgiliyse veya o sayfaya geçişi ifade ediyorsa: SADECE "ID: <sayfa_id>|ALIAS: <sayfa_adi>" döndür. 
   - ÖNEMLİ İSTİSNA: Kullanıcı "akademik takvim", "takvim" vb. kelimeler kullanırsa, bunu doğrudan Transkript & Not Durumu sayfasına eşle ve SADECE "ID: 88949209072549419a5805829d5e82b7|ALIAS: transkript & not durumu" döndür.
2. Mesaj aktif dersteki belirli bir konunun DETAYINI istiyorsa ve bu konu "Topic Outline" içinde varsa: SADECE "FETCH_BLOCK: <block_id>" döndür. (Eğer o konu outline'da yoksa veya sayfa tamamen isteniyorsa NO_SEARCH dön).
3. Notion'da aranması gereken genel bir kelime ise: SADECE "SEARCH: <arama_kelimesi>" döndür.
4. Kullanıcı açıkça bir Notion sayfasına analiz/not/yazı eklenmesini (yazılmasını) istediğinde: SADECE "APPEND_PAGE: <page_id>|CONTENT_TYPE: <konu/analiz>" döndür.
5. Mesaj sohbet, genel bağlam veya mevcut Synced Cache'te zaten olabilecek bir takip sorusu ise: SADECE "NO_SEARCH" döndür.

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
'''

with codecs.open('c:/BERK/PACE/ai_service.py', 'r', encoding='utf-8') as f:
    content = f.read()

parts = content.split('async def process_free_text(message: str, chat_id: int) -> str:')
if len(parts) > 1:
    before = parts[0]
    after = parts[1]
    
    after_parts = after.split('notion_context = ""', 1)
    if len(after_parts) > 1:
        rest = '    notion_context = ""' + after_parts[1]
        
        # Remove APPEND_PAGE block
        rest = re.sub(r'\s+elif search_result\.startswith\("APPEND_PAGE:"\):.*?elif search_result == "NO_SEARCH" or search_result == "":', '\n    elif search_result == "NO_SEARCH" or search_result == "":', rest, flags=re.DOTALL)
        
        # Remove <APPEND> check logic entirely
        # It's at the end of process_intent
        rest = re.sub(r'\s+response_text = await generate_response\(chat_id, message, system_prompt\).*?return response_text', '\n    return await generate_response(chat_id, message, system_prompt)', rest, flags=re.DOTALL)
        
        new_content = before + code + rest
        
        # Now append generate_append_content and generate_summary
        new_content += '''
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
                {"role": "user", "content": f"Aşağıdaki uzun metni Telegram'da kullanıcıya göstermek üzere 2-3 cümlelik çok kısa ve net bir şekilde özetle:\n\n{content}"}
            ],
            temperature=0.3,
            max_tokens=150
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"Özet üretilemedi: {e}")
        return "Eklenen içeriğin özeti çıkarılamadı."
'''
        with codecs.open('c:/BERK/PACE/ai_service.py', 'w', encoding='utf-8') as f:
            f.write(new_content)
        print('SUCCESS')

