import json
import os
import sqlite3
import urllib.request
from datetime import datetime
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

DB_PATH = os.getenv("DB_PATH", "finance_global.db")
FX_API = "https://open.er-api.com/v6/latest/{base}"

I18N = {
    "uz": {
        "start": "🌍 <b>Global Finance OS</b>\nKontur: <b>{scope}</b> | Valyuta: <b>{ccy}</b>\nBuyruqlar: /fx USD UZS, /conv 100 USD UZS, /alert USD 13000, /scope family, /lang",
        "menu": [["➖ Xarajat", "➕ Kirim"], ["💱 Kurs/Conv", "📊 Hisobot"], ["🏛 Kontur", "🌐 Til"]],
        "saved": "✅ {channel} | {amount:,.2f} {ccy} ({cat})",
        "fx": "📈 1 {base} = <b>{rate:,.4f}</b> {quote} ({ts})",
        "conv": "🔄 {amt:,.2f} {src} = <b>{res:,.2f}</b> {dst}",
        "photo": "🖼 Rasm qabul qilindi. OCR/Gemini Vision ulanganda chek/karta/naqd summasi avtomatik ajratiladi.",
    },
    "ru": {
        "start": "🌍 <b>Global Finance OS</b>\nКонтур: <b>{scope}</b> | Валюта: <b>{ccy}</b>\nКоманды: /fx USD UZS, /conv 100 USD UZS, /alert USD 13000, /scope family, /lang",
        "menu": [["➖ Расход", "➕ Доход"], ["💱 Курс/Conv", "📊 Отчёт"], ["🏛 Контур", "🌐 Язык"]],
        "saved": "✅ {channel} | {amount:,.2f} {ccy} ({cat})",
        "fx": "📈 1 {base} = <b>{rate:,.4f}</b> {quote} ({ts})",
        "conv": "🔄 {amt:,.2f} {src} = <b>{res:,.2f}</b> {dst}",
        "photo": "🖼 Фото получено. После подключения OCR/Gemini Vision чек и канал (карта/нал) распознаются автоматически.",
    },
    "en": {
        "start": "🌍 <b>Global Finance OS</b>\nScope: <b>{scope}</b> | Base: <b>{ccy}</b>\nCommands: /fx USD UZS, /conv 100 USD UZS, /alert USD 13000, /scope family, /lang",
        "menu": [["➖ Expense", "➕ Income"], ["💱 FX/Conv", "📊 Report"], ["🏛 Scope", "🌐 Lang"]],
        "saved": "✅ {channel} | {amount:,.2f} {ccy} ({cat})",
        "fx": "📈 1 {base} = <b>{rate:,.4f}</b> {quote} ({ts})",
        "conv": "🔄 {amt:,.2f} {src} = <b>{res:,.2f}</b> {dst}",
        "photo": "🖼 Image received. With OCR/Gemini Vision enabled, receipts, cards, and cash are parsed automatically.",
    },
}


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                user_id INTEGER PRIMARY KEY,
                lang TEXT DEFAULT 'uz',
                scope TEXT DEFAULT 'personal',
                base_ccy TEXT DEFAULT 'UZS'
            );
            CREATE TABLE IF NOT EXISTS ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                scope TEXT NOT NULL,
                kind TEXT NOT NULL,
                channel TEXT NOT NULL,
                amount REAL NOT NULL,
                ccy TEXT NOT NULL,
                category TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS fx_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                ccy TEXT NOT NULL,
                target_uzs REAL NOT NULL,
                active INTEGER DEFAULT 1
            );
            """
        )


def get_profile(uid: int) -> tuple[str, str, str]:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT lang, scope, base_ccy FROM profiles WHERE user_id = ?", (uid,)
        ).fetchone()
        if not row:
            conn.execute("INSERT INTO profiles (user_id) VALUES (?)", (uid,))
            return "uz", "personal", "UZS"
        return row


def fetch_rates(base: str) -> dict:
    url = FX_API.format(base=base.upper())
    with urllib.request.urlopen(url, timeout=10) as resp:
        return json.loads(resp.read().decode())


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang, scope, ccy = get_profile(uid)
    kb = ReplyKeyboardMarkup(I18N[lang]["menu"], resize_keyboard=True)
    await update.message.reply_text(
        I18N[lang]["start"].format(scope=scope, ccy=ccy), parse_mode="HTML", reply_markup=kb
    )


async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    kb = InlineKeyboardMarkup(
        [[
            InlineKeyboardButton("UZ", callback_data="set_lang:uz"),
            InlineKeyboardButton("RU", callback_data="set_lang:ru"),
            InlineKeyboardButton("EN", callback_data="set_lang:en"),
        ]]
    )
    await update.message.reply_text("Language / Язык / Til:", reply_markup=kb)


async def cb_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer()
    code = q.data.split(":")[1]
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO profiles (user_id, lang) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET lang=excluded.lang",
            (q.from_user.id, code),
        )
    await q.edit_message_text(f"OK: {code.upper()}")


async def scope_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("personal | family | team | public")
        return
    scope = context.args[0].lower()
    if scope not in {"personal", "family", "team", "public"}:
        return
    uid = update.effective_user.id
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO profiles (user_id, scope) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET scope=excluded.scope",
            (uid, scope),
        )
    await update.message.reply_text(f"Scope -> {scope}")


async def fx_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang, _, _ = get_profile(uid)
    base = (context.args[0] if context.args else "USD").upper()
    quote = (context.args[1] if len(context.args) > 1 else "UZS").upper()
    data = fetch_rates(base)
    rate = data["rates"].get(quote)
    if rate is None:
        await update.message.reply_text("Currency not found.")
        return
    ts = datetime.utcfromtimestamp(data.get("time_last_update_unix", 0)).strftime("%Y-%m-%d %H:%M")
    await update.message.reply_text(
        I18N[lang]["fx"].format(base=base, quote=quote, rate=rate, ts=ts), parse_mode="HTML"
    )


async def conv_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang, _, _ = get_profile(uid)
    if len(context.args) < 3:
        await update.message.reply_text("/conv 100 USD UZS")
        return
    amt = float(context.args[0])
    src, dst = context.args[1].upper(), context.args[2].upper()
    rate = fetch_rates(src)["rates"].get(dst)
    if rate is None:
        return
    await update.message.reply_text(
        I18N[lang]["conv"].format(amt=amt, src=src, dst=dst, res=amt * rate), parse_mode="HTML"
    )


async def alert_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if len(context.args) < 2:
        await update.message.reply_text("/alert USD 13000")
        return
    ccy, target = context.args[0].upper(), float(context.args[1])
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO fx_alerts (user_id, ccy, target_uzs) VALUES (?, ?, ?)",
            (update.effective_user.id, ccy, target),
        )
    await update.message.reply_text(f"Alert saved: {ccy} >= {target:,.2f} UZS")


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang, _, _ = get_profile(update.effective_user.id)
    await update.message.reply_text(I18N[lang]["photo"])


async def monitor_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT id, user_id, ccy, target_uzs FROM fx_alerts WHERE active = 1"
        ).fetchall()
    if not rows:
        return
    rates = fetch_rates("USD")["rates"]
    for aid, uid, ccy, target in rows:
        cur = rates.get(ccy) if ccy != "USD" else 1.0
        if ccy == "UZS":
            cur = rates.get("UZS", 0.0)
        if cur and cur >= target:
            await context.bot.send_message(uid, f"🔔 FX Alert: {ccy} = {cur:,.2f} (>= {target:,.2f})")
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("UPDATE fx_alerts SET active = 0 WHERE id = ?", (aid,))


def main() -> None:
    token = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Set BOT_TOKEN")
    init_db()
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CallbackQueryHandler(cb_lang, pattern="^set_lang:"))
    app.add_handler(CommandHandler("scope", scope_cmd))
    app.add_handler(CommandHandler("fx", fx_cmd))
    app.add_handler(CommandHandler("conv", conv_cmd))
    app.add_handler(CommandHandler("alert", alert_cmd))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    if app.job_queue:
        app.job_queue.run_repeating(monitor_job, interval=3600, first=30)
    app.run_polling()


if __name__ == "__main__":
    main()
