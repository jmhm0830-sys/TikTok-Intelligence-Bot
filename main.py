import asyncio
import logging
import os
import re
import sqlite3
from datetime import datetime, timezone
from urllib.parse import urlparse

from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_TELEGRAM_ID", "8779376319"))
DB_PATH = os.getenv("DATABASE_PATH", "/tmp/bot_history.db")
PORT = int(os.getenv("PORT", "10000"))
PUBLIC_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=os.getenv("LOG_LEVEL", "INFO"),
)
log = logging.getLogger("tiktok-intelligence-bot")


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS searches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER NOT NULL,
                query TEXT NOT NULL,
                searched_at TEXT NOT NULL
            )
        """)
        conn.commit()


def is_owner(update: Update) -> bool:
    return bool(update.effective_user and update.effective_user.id == OWNER_ID)


async def owner_guard(update: Update) -> bool:
    if not is_owner(update):
        if update.effective_message:
            await update.effective_message.reply_text("هذا البوت خاص وغير متاح لهذا الحساب.")
        return False
    return True


def normalize_tiktok_input(raw: str):
    value = raw.strip()
    if not value:
        return None
    if value.startswith("@"):
        username = value[1:]
        if re.fullmatch(r"[A-Za-z0-9._]{2,24}", username):
            return f"https://www.tiktok.com/@{username}"
        return None
    parsed = urlparse(value if "://" in value else "https://" + value)
    if parsed.netloc.lower() not in {"tiktok.com", "www.tiktok.com", "m.tiktok.com"}:
        return None
    if not parsed.path.startswith("/@"):
        return None
    return f"https://www.tiktok.com{parsed.path.rstrip('/')}"


def save_search(query: str):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO searches(owner_id, query, searched_at) VALUES (?, ?, ?)",
            (OWNER_ID, query, datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    await update.message.reply_text(
        "أهلاً بك في بوت TikTok Intelligence الخاص بك.\n\n"
        "أرسل رابط حساب تيك توك أو اسم المستخدم مثل @username.\n"
        "سأعرض ما يمكن التحقق منه من معلومات عامة، ولن أخمّن الأرقام أو البيانات المخفية.\n\n"
        "الأوامر:\n"
        "/help - المساعدة\n"
        "/history - آخر عمليات البحث\n"
        "/about - حدود البيانات والخصوصية"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    await update.message.reply_text(
        "طريقة الاستخدام: أرسل رابط الملف الشخصي أو @username.\n"
        "ملاحظة: إحصائيات المتابعين والإعجابات ومشاهدات الفيديو ليست متاحة "
        "للاستخراج العام المضمون عبر واجهة تيك توك الرسمية المفتوحة."
    )


async def about(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    await update.message.reply_text(
        "الخصوصية والقيود:\n"
        "• لا يمكن معرفة العدد الحقيقي للبلاغات على حسابات الآخرين أو هوية المبلّغين.\n"
        "• لا يمكن الوصول إلى المخالفات الداخلية أو بيانات الحساب الخاصة.\n"
        "• يمكن لصاحب الحساب مراجعة حالة الحساب والتنبيهات من داخل TikTok / Account Status.\n"
        "• لن نستخدم تجاوز تسجيل الدخول أو جمع بيانات خاصة أو وسائل تخالف شروط المنصة.\n"
        "• يمكن إضافة تكامل رسمي معتمد لاحقاً إذا توفرت صلاحيات API المناسبة."
    )


async def history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT query, searched_at FROM searches ORDER BY id DESC LIMIT 10"
        ).fetchall()
    if not rows:
        await update.message.reply_text("لا يوجد سجل بحث حتى الآن.")
        return
    lines = ["آخر عمليات البحث:"]
    for query, when in rows:
        lines.append(f"• {query} — {when[:19].replace('T', ' ')} UTC")
    await update.message.reply_text("\n".join(lines))


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    raw = update.message.text or ""
    profile_url = normalize_tiktok_input(raw)
    if not profile_url:
        await update.message.reply_text(
            "أرسل رابط ملف شخصي صحيح من TikTok أو اسم مستخدم مثل @username."
        )
        return
    save_search(profile_url)
    username = profile_url.rsplit("/@", 1)[-1]
    await update.message.reply_text(
        f"تم تسجيل طلب البحث عن @{username}.\n\n"
        f"رابط الملف الشخصي: {profile_url}\n\n"
        "حالة البيانات: لم يتم جلب إحصائيات موثوقة لهذا الحساب بعد. "
        "تيك توك لا يتيح واجهة عامة مفتوحة تضمن إظهار المتابعين والإعجابات "
        "والبلاغات والمخالفات لكل حساب. لن أعرض أرقاماً غير متحققة.\n\n"
        "للحصول على بيانات الحساب الداخلية، افتح TikTok من الحساب نفسه "
        "ثم الملف الشخصي ← ☰ ← Settings and privacy ← Account status."
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.exception("Unhandled bot error", exc_info=context.error)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN environment variable")
    if not PUBLIC_URL:
        raise RuntimeError("Missing RENDER_EXTERNAL_URL environment variable")
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("about", about))
    app.add_handler(CommandHandler("history", history))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_error_handler(error_handler)

    webhook_path = BOT_TOKEN
    webhook_url = f"{PUBLIC_URL}/{webhook_path}"
    log.info("Starting owner-only Telegram bot webhook at %s", PUBLIC_URL)
    # Python 3.14 no longer creates the main-thread event loop implicitly.
    asyncio.set_event_loop(asyncio.new_event_loop())
    app.run_webhook(
        listen="0.0.0.0",
        port=PORT,
        url_path=webhook_path,
        webhook_url=webhook_url,
        drop_pending_updates=True,
        bootstrap_retries=-1,
    )


if __name__ == "__main__":
    main()
