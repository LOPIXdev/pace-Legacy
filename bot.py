import logging
import time
import functools
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from config import TELEGRAM_BOT_TOKEN, NOTION_API_KEY, DEEPSEEK_API_KEY, PACE_OWNER_TELEGRAM_ID
import ai_service
import memory_service
import security

# Logging yapılandırması
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)
security.install_log_redaction((TELEGRAM_BOT_TOKEN, NOTION_API_KEY, DEEPSEEK_API_KEY))

def owner_only(handler):
    """Fail closed: ignore every update that is not from the owner in a private chat."""
    @functools.wraps(handler)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not security.is_authorized(update, PACE_OWNER_TELEGRAM_ID):
            logger.warning("Yetkisiz güncelleme yok sayıldı.")
            return
        return await handler(update, context)
    return wrapper

@owner_only
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle the /start command."""
    welcome_text = (
        "Merhaba! Ben Pace, Akademik Yönetim ve Not Asistanın.\n\n"
        "Kullanabileceğin komutlar:\n"
        "/bugun - Günlük planlama sayfanı özetler.\n"
        "/ders <ders_adi> - İlgili dersin notlarını ve eksik konularını getirir.\n"
        "/refresh - Önbelleği temizler ve canlı Notion verisi çeker.\n\n"
        "Bunlar dışında bana doğal dille sorular sorabilirsin, senin için Notion'dan gerekli verileri bulup yanıtlayacağım."
    )
    await update.message.reply_text(welcome_text)

@owner_only
async def bugun_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle the /bugun command."""
    chat_id = update.message.chat_id
    await update.message.reply_text("Bugünkü planın getiriliyor, lütfen bekle...")
    
    try:
        response = await ai_service.process_bugun_command(chat_id)
        await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Error in /bugun: {e}")
        await update.message.reply_text("Günlük plan getirilirken bir hata oluştu.")

@owner_only
async def ders_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle the /ders command."""
    chat_id = update.message.chat_id
    if not context.args:
        await update.message.reply_text("Lütfen bir ders adı belirtin. Örnek: /ders Matematik")
        return
        
    ders_adi = " ".join(context.args)
    await update.message.reply_text(f"'{ders_adi}' için notlar aranıyor ve analiz ediliyor, lütfen bekle...")
    
    try:
        response = await ai_service.process_ders_command(ders_adi, chat_id)
        await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Error in /ders: {e}")
        await update.message.reply_text("Ders notları getirilirken bir hata oluştu.")

@owner_only
async def sync_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle the /sync command."""
    chat_id = update.message.chat_id
    if not context.args:
        await update.message.reply_text("Lütfen senkronize edilecek ders adını veya 'tümü' yazın. Örnek: /sync web tasarımı")
        return
        
    ders_adi = " ".join(context.args)
    await update.message.reply_text(f"'{ders_adi}' için Notion'dan güncel veriler çekiliyor ve yerel bellek tazeleniyor...")
    
    try:
        response = await ai_service.process_sync_command(ders_adi, chat_id)
        await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Error in /sync: {e}")
        await update.message.reply_text("Senkronizasyon sırasında bir hata oluştu.")

@owner_only
async def refresh_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle the /refresh or /clear_cache command."""
    try:
        memory_service.clear_all_caches()
        await update.message.reply_text("Önbellek ve yerel hafıza temizlendi! Bir sonraki sorgunda canlı Notion verisi çekilecek.")
    except Exception as e:
        logger.error(f"Error in /refresh: {e}")
        await update.message.reply_text("Önbellek temizlenirken bir hata oluştu.")

pending_notion_writes = {}

@owner_only
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle normal free-text messages."""
    text = update.message.text
    chat_id = update.message.chat_id
    if not text:
        return
    if len(text) > security.MAX_MESSAGE_CHARS:
        await update.message.reply_text("Mesaj çok uzun.")
        return

    try:
        import asyncio
        import notion_service
        

        # Onay Bekleyen İşlem Kontrolü
        pending = pending_notion_writes.get(chat_id)
        if pending and (time.monotonic() - pending["created"] > security.PENDING_WRITE_TTL_SECONDS
                        or pending["user_id"] != update.effective_user.id):
            pending_notion_writes.pop(chat_id, None)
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
        intent = await ai_service.get_intent(text, chat_id)
        
        if intent.startswith("APPEND_PAGE:"):
            parts = intent.replace("APPEND_PAGE:", "").split("|CONTENT_TYPE:")
            page_id = notion_service.validated_write_target(parts[0])
            if not page_id:
                logger.warning("Geçersiz veya bilinmeyen Notion yazma hedefi reddedildi.")
                await update.message.reply_text("❌ Yazma hedefi doğrulanamadı; işlem yapılmadı.")
                return
            status_msg = await update.message.reply_text("⏳ Taslak hazırlanıyor...")
            
            asyncio.create_task(background_draft_task(text, chat_id, page_id, status_msg, notion_service, update.effective_user.id))
        elif intent == "CALCULATE_GPA":
            await update.message.reply_text("⏳ GNO ve kaldıraç hesaplamaları yapılıyor...")
            response = await ai_service.process_gpa_command(text, chat_id)
            await update.message.reply_text(response)
        else:
            status_msg = await update.message.reply_text("⏳ Zihinsel bağlam kuruluyor, Notion kırılımları taranıyor (Bu işlem sayfa büyüklüğüne göre birkaç saniye sürebilir)...")
            await context.bot.send_chat_action(chat_id=chat_id, action='typing')
            response = await ai_service.process_intent(intent, text, chat_id)
            try:
                await status_msg.delete()
            except:
                pass
            await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Error handling message: {e}")
        await update.message.reply_text("Mesaj işlenirken bir hata oluştu.")

async def background_draft_task(text, chat_id, page_id, status_msg, notion_service, user_id):
    try:
        import ai_service
        content = await ai_service.generate_append_content(text, chat_id, page_id)
        summary = await ai_service.generate_summary(content)
        
        # Taslağı belleğe al
        pending_notion_writes[chat_id] = {"page_id": page_id, "content": content, "user_id": user_id, "created": time.monotonic()}
        
        await status_msg.edit_text(f"📝 **Notion'a Eklenecek Taslak (hedef: {page_id}):**\n\n{summary}\n\nBu taslağı Notion'a eklememi onaylıyor musun? (Evet/Hayır)")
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

def main():
    """Start the bot."""
    if not TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN yapılandırılmamış. .env dosyasını kontrol edin.")
        return
    if PACE_OWNER_TELEGRAM_ID is None:
        logger.error("PACE_OWNER_TELEGRAM_ID yapılandırılmamış; bot güvenli şekilde devre dışı.")
        return
    owner_filter = filters.User(user_id=PACE_OWNER_TELEGRAM_ID) & filters.ChatType.PRIVATE

    application = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    # Komut İşleyicileri
    application.add_handler(CommandHandler("start", start, filters=owner_filter))
    application.add_handler(CommandHandler("bugun", bugun_command, filters=owner_filter))
    application.add_handler(CommandHandler("ders", ders_command, filters=owner_filter))
    application.add_handler(CommandHandler("sync", sync_command, filters=owner_filter))
    application.add_handler(CommandHandler("refresh", refresh_command, filters=owner_filter))
    application.add_handler(CommandHandler("clear_cache", refresh_command, filters=owner_filter))

    # Serbest metin mesaj işleyicisi (Komutlar hariç her şey)
    application.add_handler(MessageHandler(owner_filter & filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Bot başlatılıyor...")
    application.run_polling(allowed_updates=[Update.MESSAGE])

if __name__ == '__main__':
    main()
