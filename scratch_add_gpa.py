import codecs

code = '''
import json
import calculator_service

async def extract_gpa_variables(message: str) -> dict:
    user_memory = memory_service.get_user_memory()
    prompt = f"""Kullanıcının aşağıdaki mesajından ve genel bellekten GNO hesaplaması için gerekli değişkenleri çıkar.
SADECE JSON formatında yanıt ver, başka hiçbir açıklama ekleme.
Eğer kullanıcı mesajında geçmiş AKTS veya mevcut GNO belirtmemişse, bu bilgileri Genel Bellek'ten (user_memory) bul.
Değer bulunamayanlar için 0 (veya 0.0) kullan.

Genel Bellek:
{user_memory}

Kullanıcı Mesajı: {message}

Beklenen JSON Formatı:
{{
    "akts_past": int,
    "gno_current": float,
    "akts_term_total": int,
    "akts_retaken": int,
    "gno_target": float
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
    variables = await extract_gpa_variables(message)
    if not variables:
        return "Matematiksel değişkenleri ayıklayamadım. Lütfen değerleri daha net belirtin."
        
    calc_result = calculator_service.calculate_gpa_target(
        akts_past=variables.get("akts_past", 0),
        gno_current=variables.get("gno_current", 0.0),
        akts_term_total=variables.get("akts_term_total", 0),
        akts_retaken=variables.get("akts_retaken", 0),
        gno_target=variables.get("gno_target", 0.0)
    )
    
    if not calc_result.get("success"):
        return f"Hesaplama sırasında bir hata oluştu: {calc_result.get('error')}"
        
    system_prompt = build_base_system_prompt()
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
'''

with codecs.open('c:/BERK/PACE/ai_service.py', 'r', encoding='utf-8') as f:
    content = f.read()

new_content = content + '\n' + code

with codecs.open('c:/BERK/PACE/ai_service.py', 'w', encoding='utf-8') as f:
    f.write(new_content)
print('SUCCESS')

