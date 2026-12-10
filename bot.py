if __name__ == "__main__":
    raise SystemExit("Use the isolated launcher described in SAFE_LAUNCH.md.")

from pace_runtime import require_safe_runtime

require_safe_runtime()

import asyncio
from dataclasses import dataclass
import functools
from io import BytesIO
import logging
import time
from uuid import uuid4
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from config import TELEGRAM_BOT_TOKEN, NOTION_API_KEY, DEEPSEEK_API_KEY, PACE_OWNER_TELEGRAM_ID
import ai_service
import memory_service
import notion_service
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

@dataclass(frozen=True)
class DraftRequest:
    draft_id: str
    chat_id: int
    user_id: int
    page_id: str
    expires_at: float


@dataclass(frozen=True)
class PendingDraft:
    request: DraftRequest
    content: str
    expires_at: float


pending_notion_writes: dict[int, DraftRequest | PendingDraft] = {}


def active_draft(chat_id):
    draft = pending_notion_writes.get(chat_id)
    if draft is not None and draft.expires_at <= time.monotonic():
        del pending_notion_writes[chat_id]
        return None
    return draft


async def handle_draft_decision(update, action, draft_id):
    chat_id = update.message.chat_id
    draft = active_draft(chat_id)
    if (not isinstance(draft, PendingDraft)
            or draft.request.draft_id != draft_id
            or draft.request.chat_id != chat_id
            or draft.request.user_id != update.effective_user.id):
        await update.message.reply_text("❌ Bu taslak için geçerli bir onay bulunamadı.")
        return

    # No await between matching and consuming the one-time approval.
    del pending_notion_writes[chat_id]
    if action == "iptal":
        await update.message.reply_text("❌ Notion'a yazma işlemi iptal edildi.")
        return
    status_msg = await update.message.reply_text("⏳ Onay alındı, Notion'a aktarılıyor...")
    await background_commit_task(draft, status_msg)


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
        action, _, draft_id = text.strip().lower().partition(" ")
        if action in {"onayla", "iptal"}:
            await handle_draft_decision(update, action, draft_id.strip())
            return

        intent = await ai_service.get_intent(text, chat_id)
        
        if intent.startswith("APPEND_PAGE:"):
            parts = intent.replace("APPEND_PAGE:", "").split("|CONTENT_TYPE:")
            page_id = notion_service.validated_write_target(parts[0])
            if not page_id:
                logger.warning("Geçersiz veya bilinmeyen Notion yazma hedefi reddedildi.")
                await update.message.reply_text("❌ Yazma hedefi doğrulanamadı; işlem yapılmadı.")
                return
            if active_draft(chat_id) is not None:
                await update.message.reply_text("Önce mevcut taslağın işlemini tamamlayın.")
                return
            request = DraftRequest(
                uuid4().hex, chat_id, update.effective_user.id, page_id,
                time.monotonic() + security.PENDING_WRITE_TTL_SECONDS,
            )
            pending_notion_writes[chat_id] = request
            try:
                status_msg = await update.message.reply_text("⏳ Taslak hazırlanıyor...")
            except BaseException:
                if pending_notion_writes.get(chat_id) is request:
                    del pending_notion_writes[chat_id]
                raise
            asyncio.create_task(background_draft_task(text, request, status_msg))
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

async def background_draft_task(text, request, status_msg):
    try:
        if active_draft(request.chat_id) is not request:
            return
        content = await ai_service.generate_append_content(text, request.chat_id, request.page_id)
        if active_draft(request.chat_id) is not request:
            return
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Empty Notion draft")
        header = f"📝 Notion taslağı (hedef: {request.page_id})"
        instructions = (
            f"Onaylamak için: onayla {request.draft_id}\n"
            f"İptal etmek için: iptal {request.draft_id}"
        )
        preview = f"{header}\n\n{content}\n\n{instructions}"
        if len(preview.encode("utf-16-le")) // 2 <= 4096:
            await status_msg.edit_text(preview, disable_web_page_preview=True)
        else:
            await status_msg.reply_document(
                document=BytesIO(content.encode("utf-8")),
                filename="notion-taslagi.md",
                caption=f"{header}\n\n{instructions}",
            )
        if active_draft(request.chat_id) is request:
            pending_notion_writes[request.chat_id] = PendingDraft(
                request, content, time.monotonic() + security.PENDING_WRITE_TTL_SECONDS
            )
    except Exception:
        logger.warning("Notion taslağı hazırlanamadı veya gösterilemedi.")
        if active_draft(request.chat_id) is request:
            try:
                await status_msg.edit_text("❌ Taslak gösterilemedi. Notion'a yazılmadı.")
            except Exception:
                logger.warning("Taslak durum mesajı güncellenemedi.")
    finally:
        if pending_notion_writes.get(request.chat_id) is request:
            del pending_notion_writes[request.chat_id]


async def background_commit_task(draft, status_msg):
    try:
        success = await notion_service.append_markdown_to_page(draft.request.page_id, draft.content)
        if success:
            await status_msg.edit_text("✅ Analiz başarıyla Notion'a eklendi!")
        else:
            await status_msg.edit_text("❌ İçerik Notion'a eklenirken API hatası oluştu.")
    except Exception:
        logger.error("Notion yazma işlemi tamamlanamadı.")
        await status_msg.edit_text("❌ Notion yazma işlemi tamamlanamadı.")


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
