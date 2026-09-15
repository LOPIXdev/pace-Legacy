import asyncio
from openai import AsyncOpenAI
from config import DEEPSEEK_API_KEY
client = AsyncOpenAI(api_key=DEEPSEEK_API_KEY, base_url='https://api.deepseek.com')

async def main():
    mappings_str = '- transkript & not durumu: 88949209072549419a5805829d5e82b7\n- haftalık & günlük planlar (plans-weekly): 7b5e50e32d0b44d5bfef85af63310b05'
    intent_extraction_prompt = f"""Kullanıcının aşağıdaki mesajının niyetini analiz et.
Elimizde şu Notion sayfaları ve ID'leri var:
{mappings_str}

ctx_text = ""

Görev:
1. Mesaj, elimizdeki Notion sayfalarından (ders, plan, transkript vb.) HERHANGİ BİRİYLE anlamsal olarak ilgiliyse veya o sayfaya geçişi ifade ediyorsa: SADECE "ID: <sayfa_id>|ALIAS: <sayfa_adi>" döndür.
2. Mesaj aktif dersteki belirli bir konunun DETAYINI istiyorsa ve bu konu "Topic Outline" içinde varsa: SADECE "FETCH_BLOCK: <block_id>" döndür. (Eğer o konu outline'da yoksa veya sayfa tamamen isteniyorsa NO_SEARCH dön).
3. Notion'da aranması gereken genel bir kelime ise: SADECE "SEARCH: <arama_kelimesi>" döndür.
4. Mesaj sohbet, genel bağlam veya mevcut Synced Cache'te zaten olabilecek bir takip sorusu ise: SADECE "NO_SEARCH" döndür.

Mesaj: "güncel not durumu sayfasını anlık notiondan oku"
SADECE istenilen formatta yanıt ver (örn: ID: xyz, FETCH_BLOCK: abc, NO_SEARCH vs)."""
    
    response = await client.chat.completions.create(model='deepseek-chat', messages=[{'role': 'user', 'content': intent_extraction_prompt}], temperature=0.0)
    print('OUTPUT:', response.choices[0].message.content)

asyncio.run(main())

