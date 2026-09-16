import codecs

with codecs.open('c:/BERK/PACE/bot.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
for i, line in enumerate(lines):
    if line.startswith("async def handle_message("):
        new_lines.append("pending_notion_writes = {}\n\n")
        new_lines.append(line)
    elif "intent = await ai_service.get_intent(text, chat_id)" in line:
        new_lines.append("""
        # Onay Bekleyen İşlem Kontrolü
        if chat_id in pending_notion_writes:
            lower_text = text.lower().strip()
            if lower_text in ["evet", "onaylıyorum", "onayla", "ekle", "yaz", "ok", "yes"]:
                pending_data = pending_notion_writes.pop(chat_id)
                page_id = pending_data["page_id"]
                content = pending_data["content"]
                status_msg = await update.message.reply_text("⏳ Onay alındı, Notion'a aktarılıyor...")
                asyncio.create_task(background_commit_task(content, page_id, status_msg, notion_service))
                return
            elif lower_text in ["hayır", "iptal", "vazgeç", "no"]:
                pending_notion_writes.pop(chat_id)
                await update.message.reply_text("❌ Notion'a yazma işlemi iptal edildi.")
                return
            else:
                # Kullanıcı doğrudan başka bir şey sorduysa, pending state'i temizle ve devam et
                pending_notion_writes.pop(chat_id)
""")
        new_lines.append(line)
    elif line.strip() == 'status_msg = await update.message.reply_text("⏳ Analiz hazırlanıyor ve Notion\'a işleniyor...")':
        new_lines.append('            status_msg = await update.message.reply_text("⏳ Taslak hazırlanıyor...")\n')
    elif line.strip() == 'asyncio.create_task(background_append_task(text, chat_id, page_id, status_msg, notion_service))':
        new_lines.append('            asyncio.create_task(background_draft_task(text, chat_id, page_id, status_msg, notion_service))\n')
    elif line.startswith("async def background_append_task("):
        # Skip until def main()
        pass
    else:
        new_lines.append(line)

# Let's replace background tasks explicitly
final_lines = []
skip = False
for line in new_lines:
    if line.startswith("async def background_append_task("):
        skip = True
        final_lines.append("""
async def background_draft_task(text, chat_id, page_id, status_msg, notion_service):
    try:
        import ai_service
        content = await ai_service.generate_append_content(text, chat_id, page_id)
        summary = await ai_service.generate_summary(content)
        
        # Taslağı belleğe al
        pending_notion_writes[chat_id] = {"page_id": page_id, "content": content}
        
        await status_msg.edit_text(f"📝 **Notion'a Eklenecek Taslak:**\\n\\n{summary}\\n\\nBu taslağı Notion'a eklememi onaylıyor musun? (Evet/Hayır)")
    except Exception as e:
        await status_msg.edit_text(f"❌ Taslak oluşturulurken hata: {e}")

async def background_commit_task(content, page_id, status_msg, notion_service):
    try:
        success = await notion_service.append_markdown_to_page(page_id, content)
        if success:
            await status_msg.edit_text("✅ Analiz başarıyla Notion'a eklendi!")
        else:
            await status_msg.edit_text("❌ İçerik Notion'a eklenirken API hatası oluştu.")
    except Exception as e:
        await status_msg.edit_text(f"❌ Kritik bir hata oluştu: {e}")
""")
    elif line.startswith("def main():"):
        skip = False
    
    if not skip:
        final_lines.append(line)

with codecs.open('c:/BERK/PACE/bot.py', 'w', encoding='utf-8') as f:
    f.writelines(final_lines)

