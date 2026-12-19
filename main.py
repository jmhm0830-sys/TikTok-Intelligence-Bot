import asyncio
import logging
from html import unescape

import httpx
import os
import re
import sqlite3
from datetime import datetime, timezone
from urllib.parse import urlparse

from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, TypeHandler, ContextTypes, filters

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
# Prevent httpx INFO logs from printing Telegram API URLs containing the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)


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


async def log_incoming_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Log delivery without storing message text, usernames, or bot credentials.
    user = update.effective_user
    message = update.effective_message
    log.info(
        "Telegram update received: update_id=%s user_id=%s message_id=%s type=%s",
        update.update_id,
        user.id if user else None,
        message.message_id if message else None,
        "command" if message and message.text and message.text.startswith("/") else
        "text" if message and message.text else "other",
    )


async def diagnose(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    try:
        info = await context.bot.get_webhook_info()
        webhook_host = urlparse(info.url).hostname if info.url else "غير مضبوط"
        lines = [
            "فحص اتصال البوت:",
            f"• Telegram API: متصل (تم تنفيذ الأمر بنجاح)",
            f"• عنوان الخدمة: {webhook_host or 'غير مضبوط'}",
            f"• تحديثات معلّقة: {info.pending_update_count}",
            f"• الاتصالات القصوى: {info.max_connections or 'غير محدد'}",
        ]
        if info.last_error_message:
            lines.append(f"• آخر خطأ من Telegram: {info.last_error_message}")
            if info.last_error_date:
                lines.append(
                    "• وقت آخر خطأ: "
                    + info.last_error_date.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
                )
        else:
            lines.append("• آخر خطأ توصيل: لا يوجد خطأ مسجل حالياً")
        lines.append(
            "\nإذا كان الفحص ناجحاً وما زال /start لا يرد، راجع سجلات Render "
            "وابحث عن السطر: Telegram update received."
        )
        await update.effective_message.reply_text("\n".join(lines))
    except Exception:
        log.exception("Webhook diagnostic failed")
        await update.effective_message.reply_text(
            "تعذر إكمال فحص Webhook. افتح سجلات Render وابحث عن Webhook diagnostic failed."
        )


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
        "/about - حدود البيانات والخصوصية\n"
        "/account - خطوات فحص حالة حسابك من داخل TikTok\n"
        "/diagnose - فحص اتصال البوت وWebhook"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    await update.message.reply_text(
        "طريقة الاستخدام: أرسل رابط الملف الشخصي أو @username.\n"
        "الأوامر: /start /history /about /account /diagnose.\n"
        "لا توجد واجهة عامة موثوقة تكشف البلاغات أو المخالفات الداخلية لحسابات الآخرين. لا يعرض البوت أرقاماً مخمّنة."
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


async def account_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await owner_guard(update):
        return
    await update.effective_message.reply_text(
        "فحص حالة حساب TikTok من الحساب نفسه:\\n\\n"
        "1) افتح تطبيق TikTok وسجّل الدخول إلى الحساب المطلوب.\\n"
        "2) الملف الشخصي ← ☰ ← Settings and privacy.\\n"
        "3) افتح Account status لمراجعة حالة الحساب والتنبيهات الظاهرة لك.\\n"
        "4) راجع Inbox ← System notifications ← Account updates لأي إشعارات مخالفة.\\n"
        "5) لمعرفة بلد/منطقة الحساب المرتبطة بالتسجيل: Profile ← ☰ ← Settings and privacy ← Account ← Account information ← Account region (إذا ظهر الخيار).\\n\\n"
        "مهم: Account region هو بلد/منطقة الحساب وليس موقع الشخص الحالي أو GPS. الموقع الحالي الدقيق لا يظهر للبوت.\\n"
        "تاريخ إنشاء الحساب وسجل تواريخ تغيير الاسم و@username لا تظهر للعامة بشكل موثوق. يمكنك طلب نسخة بيانات حسابك من Account ← Download your data، وقد تحتوي على بعض سجلات الحساب دون ضمان وجود تاريخ الإنشاء أو كل تغييرات الاسم.\\n"
        "إذا أردت مساعدتي في قراءة بيانات حسابك، أرسل ملف التصدير بعد حذف البيانات الخاصة التي لا تريد مشاركتها؛ ولا ترسل كلمة المرور أو رموز الدخول."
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


def extract_public_profile(html: str, username: str):
    import json
    scripts = re.findall(
        r"""<script[^>]*id=["'](?:SIGI_STATE|__UNIVERSAL_DATA_FOR_REHYDRATION__)["'][^>]*>(.*?)</script>""",
        html, flags=re.I | re.S
    )
    roots = []
    for raw in scripts:
        try:
            roots.append(json.loads(unescape(raw.strip())))
        except (ValueError, TypeError):
            pass

    def walk(value):
        if isinstance(value, dict):
            yield value
            for child in value.values():
                yield from walk(child)
        elif isinstance(value, list):
            for child in value:
                yield from walk(child)

    user = None
    stats = {}
    for root in roots:
        for node in walk(root):
            info = node.get("userInfo") if isinstance(node, dict) else None
            if isinstance(info, dict) and isinstance(info.get("user"), dict):
                candidate = info["user"]
                if str(candidate.get("uniqueId", username)).lower() == username.lower():
                    user, stats = candidate, info.get("stats") or {}
                    break
            users = node.get("users") if isinstance(node, dict) else None
            if isinstance(users, dict):
                candidate = next((v for k, v in users.items()
                                  if k.lower() == username.lower() and isinstance(v, dict)), None)
                if candidate:
                    user = candidate
                    break
        if user:
            break
    if not user:
        return None

    def get(obj, *keys):
        if not isinstance(obj, dict):
            return None
        return next((obj[k] for k in keys if obj.get(k) not in (None, "")), None)

    return {
        "username": get(user, "uniqueId", "username") or username,
        "user_id": get(user, "id", "uid"),
        "nickname": get(user, "nickname", "displayName"),
        "bio": get(user, "signature", "bioDescription", "bio"),
        "verified": get(user, "verified", "isVerified"),
        "private": get(user, "privateAccount", "isPrivate"),
        "avatar": get(user, "avatarLarger", "avatarMedium", "avatarThumb"),
        "bio_link": get(user, "bioLink", "bio_url", "bioUrl"),
        "followers": get(stats, "followerCount", "follower_count"),
        "following": get(stats, "followingCount", "following_count"),
        "likes": get(stats, "heartCount", "likesCount", "likes_count"),
        "videos": get(stats, "videoCount", "video_count"),
        "friends": get(stats, "friendCount", "friend_count"),
    }


async def fetch_public_profile(profile_url: str):
    """Read public profile JSON when TikTok includes it; fall back to official oEmbed."""
    username = profile_url.rsplit("/@", 1)[-1].split("/", 1)[0]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/json",
        "Referer": "https://www.tiktok.com/",
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0), headers=headers, follow_redirects=True) as client:
            page = await client.get(profile_url)
            if page.status_code == 200:
                profile = extract_public_profile(page.text, username)
                if profile:
                    profile["source"] = "TikTok public profile page"
                    profile["author_url"] = profile_url
                    return profile, None

            response = await client.get("https://www.tiktok.com/oembed",
                                        params={"url": profile_url},
                                        headers={"Accept": "application/json"})
            response.raise_for_status()
            data = response.json()

        if not isinstance(data, dict):
            return None, "أعاد TikTok استجابة غير مفهومة."
        embed_html = data.get("html", "") or ""
        match = re.search(r"""data-unique-id=["']([^"']+)["']""", embed_html)
        return {
            "username": match.group(1) if match else username,
            "title": unescape(str(data.get("title", ""))).strip(),
            "author_name": unescape(str(data.get("author_name", ""))).strip(),
            "author_url": str(data.get("author_url", "")).strip(),
            "source": "TikTok official Creator Profile oEmbed",
        }, None
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        log.warning("TikTok profile lookup returned HTTP %s", status)
        if status == 429:
            msg = "TikTok حدّ من الطلبات مؤقتاً (429). انتظر قليلاً."
        elif status == 403:
            msg = "TikTok منع الوصول إلى الصفحة (403)."
        elif status == 404:
            msg = "لم تتوفر صفحة لهذا الرابط (404). تحقق من اسم المستخدم."
        elif 500 <= status <= 599:
            msg = "خوادم TikTok تواجه مشكلة مؤقتة."
        else:
            msg = f"تعذر الفحص بسبب استجابة TikTok (HTTP {status})."
        return None, msg
    except httpx.TimeoutException:
        return None, "انتهت مهلة الاتصال بـ TikTok."
    except httpx.RequestError as exc:
        log.warning("TikTok network error: %s", type(exc).__name__)
        return None, "تعذر الاتصال بصفحة TikTok حالياً."
    except (ValueError, TypeError, AttributeError) as exc:
        log.warning("TikTok parsing failed: %s", type(exc).__name__)
        return None, "تعذر قراءة بيانات صفحة TikTok العامة."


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
    await update.message.reply_text("جاري جلب بيانات الملف العام من TikTok...")
    profile, error = await fetch_public_profile(profile_url)

    if profile:
        # Never present a different account's profile as the requested account.
        actual_username = str(profile.get("username") or "").lstrip("@").lower()
        requested_username = username.lstrip("@").lower()
        if actual_username != requested_username:
            await update.effective_message.reply_text(
                "تعذر تأكيد أن البيانات تخص اسم المستخدم المطلوب. لم أعرض التقرير لتجنب خلط الحسابات."
            )
            return

        def shown(value):
            return str(value) if value is not None and value != "" else "غير متاح"

        rows = [
            ("اسم المستخدم", "@" + shown(profile.get("username"))),
            ("الاسم الظاهر", shown(profile.get("nickname") or profile.get("author_name"))),
            ("TikTok ID", shown(profile.get("user_id"))),
            ("المتابعون", shown(profile.get("followers"))),
            ("المتابَعون", shown(profile.get("following"))),
            ("إجمالي الإعجابات", shown(profile.get("likes"))),
            ("عدد الفيديوهات", shown(profile.get("videos"))),
            ("الأصدقاء", shown(profile.get("friends"))),
            ("موثّق", shown(profile.get("verified"))),
            ("حساب خاص", shown(profile.get("private"))),
            ("النبذة", shown(profile.get("bio"))),
            ("رابط النبذة", shown(profile.get("bio_link"))),
            ("الدولة الحالية", "غير متاحة من البيانات العامة"),
            ("دولة إنشاء الحساب", "غير متاحة من البيانات العامة"),
            ("رابط الملف", profile.get("author_url") or profile_url),
            ("مصدر البيانات", profile.get("source", "TikTok public page")),
            ("وقت الفحص UTC", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")),
        ]
        lines = [
            "🎯 تقرير TikTok Intelligence",
            "┌──────────────────────",
        ]
        for label, value in rows:
            lines.append(f"│ {label}: {value}")
        lines.extend([
            "└──────────────────────",
            "",
            "ملاحظة: لا يعرض TikTok الموقع الحالي أو دولة إنشاء الحساب ضمن بيانات الملف العام. لن يتم تخمين الدولة أو نسبتها للحساب دون مصدر موثوق.",
        ])
        await update.effective_message.reply_text("\n".join(lines), disable_web_page_preview=True)
    else:
        await update.effective_message.reply_text(
            f"🎯 تقرير @{username}\n\n"
            f"• رابط الملف: {profile_url}\n"
            f"• نتيجة الفحص: {error}\n\n"
            "لم أستخدم مواقع وسيطة أو أساليب تجاوز. جرّب لاحقاً أو أرسل رابطاً عاماً صحيحاً."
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
    app.add_handler(CommandHandler("account", account_status))
    app.add_handler(CommandHandler("history", history))
    app.add_handler(CommandHandler("diagnose", diagnose))
    # A later handler group logs every update after command/message handlers run.
    app.add_handler(TypeHandler(Update, log_incoming_update), group=1)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_error_handler(error_handler)

    webhook_path = BOT_TOKEN
    webhook_url = f"{PUBLIC_URL}/{webhook_path}"
    log.info("Starting owner-only Telegram bot webhook; public host=%s", urlparse(PUBLIC_URL).hostname)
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
