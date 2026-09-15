import asyncio
from openai import AsyncOpenAI
from config import DEEPSEEK_API_KEY
import memory_service
import notion_service

client = AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url='https://api.deepseek.com')

async def main():
    identity_content = memory_service.get_user_memory()
    mappings = notion_service.extract_page_mappings(identity_content)
    mappings_str = "\n".join([f"- {alias}: {page_id}" for alias, page_id in mappings.items()])
    
    intent_extraction_prompt = f"""Kullanıcının aşağıdaki mesajının niyetini analiz et.
Elimizde şu Notion sayfaları ve ID'leri var:
{mappings_str}

ctx_text = ""

Görev:
1. Mesaj, elimizdeki Notion sayfalarından (ders, plan, transkript vb.) HERHANGİ BİRİYLE anlamsal olarak ilgiliyse veya o sayfaya geçişi ifade ediyorsa: SADECE "ID: <sayfa_id>|ALIAS: <sayfa_adi>" döndür.
2. Mesaj aktif dersteki belirli bir konunun DETAYINI istiyorsa ve bu konu "Topic Outline" içinde varsa: SADECE "FETCH_BLOCK: <block_id>" döndür. (Eğer o konu outline'da yoksa veya sayfa tamamen isteniyorsa NO_SEARCH dön).
3. Notion'da aranması gereken genel bir kelime ise: SADECE "SEARCH: <arama_kelimesi>" döndür.
4. Mesaj sohbet, genel bağlam veya mevcut Synced Cache'te zaten olabilecek bir takip sorusu ise: SADECE "NO_SEARCH" döndür.

Mesaj: "Dif buders video liste sayfasına git"
SADECE istenilen formatta yanıt ver (örn: ID: xyz, FETCH_BLOCK: abc, NO_SEARCH vs)."""
    
    response = await client.chat.completions.create(model='deepseek-chat', messages=[{'role': 'user', 'content': intent_extraction_prompt}], temperature=0.0)
    print('OUTPUT:', response.choices[0].message.content)

asyncio.run(main())
