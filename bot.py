import csv
import io
import json
import logging
import os
import re
import sqlite3
import urllib.request
from datetime import datetime, timedelta, timezone
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.error import NetworkError
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

DB_PATH = os.getenv("DB_PATH", "finance_global.db")
FX_API = "https://open.er-api.com/v6/latest/{base}"
VALID_SCOPES = {"personal", "family", "team", "public"}

TEXTS = {
    "uz": {
        "welcome": (
            "🌍 <b>Global Finance OS</b>\n"
            "Kontur: <b>{scope}</b> | Valyuta: <b>{ccy}</b>\n\n"
            "• <code>/add 45000 food card tushlik</code>\n"
            "• <code>/income 1500000 cash maosh</code>\n"
            "• <code>/fx USD UZS</code> | <code>/conv 200 USD UZS</code>\n"
            "• <code>/alert USD 13000</code> | <code>/limit food 1500000</code>\n"
            "• <code>/debt Ali 500000</code> | <code>/goal Uy 200000000</code>"
        ),
        "btn_exp": "➖ Xarajat",
        "btn_inc": "➕ Kirim",
        "btn_rep": "📊 Hisobot",
        "btn_chart": "📈 Grafik",
        "btn_fx": "💱 Kurs/Conv",
        "btn_csv": "📤 CSV",
        "btn_scope": "🏛 Kontur",
        "btn_lang": "🌐 Til",
        "btn_undo": "↩️ Bekor",
        "btn_debt": "💳 Qarz/Maqsad",
        "ask_exp": "Xarajat: <code>summa kategoriya [card|cash] [izoh]</code>\nMisol: <code>45000 food card tushlik</code>",
        "ask_inc": "Kirim: <code>summa [card|cash] [izoh]</code>\nMisol: <code>1500000 cash maosh</code>",
        "ask_conv": "Konvertatsiya: <code>summa USD UZS</code>\nMisol: <code>200 USD UZS</code>",
        "saved": "✅ [{scope} | {channel}] <b>{amt:,.2f} {ccy}</b> ({cat})",
        "budget_warn": "⚠️ <b>Limit ogohlantirishi:</b> <code>{cat}</code> bo‘yicha 30 kunlik xarajat <b>{spent:,.2f}</b> / <b>{limit:,.2f}</b> ({pct:.0f}%).",
        "rep": (
            "📊 <b>Hisobot (30 kun, {scope})</b>\n"
            "Kirim: <b>{inc:,.2f}</b> (💳 {inc_card:,.0f} | 💵 {inc_cash:,.0f})\n"
            "Xarajat: <b>{exp:,.2f}</b> (💳 {exp_card:,.0f} | 💵 {exp_cash:,.0f})\n"
            "Balans: <b>{bal:,.2f}</b>"
        ),
        "no_data": "Ma’lumot yo‘q.",
        "undo_ok": "↩️ Oxirgi yozuv o‘chirildi.",
        "undo_no": "O‘chirishga yozuv yo‘q.",
        "photo": "🖼 Rasm qabul qilindi. Xarajat/kirimni <b>➖ Xarajat</b> yoki <b>➕ Kirim</b> orqali kiriting.",
        "bad": "Format tushunarsiz. Namuna bo‘yicha yuboring.",
        "scope_pick": "Konturni tanlang:",
        "lang_pick": "Tilni tanlang:",
    },
    "ru": {
        "welcome": (
            "🌍 <b>Global Finance OS</b>\n"
            "Контур: <b>{scope}</b> | Валюта: <b>{ccy}</b>\n\n"
            "• <code>/add 45000 food card обед</code>\n"
            "• <code>/income 1500000 cash зарплата</code>\n"
            "• <code>/fx USD UZS</code> | <code>/conv 200 USD UZS</code>\n"
            "• <code>/alert USD 13000</code> | <code>/limit food 1500000</code>\n"
            "• <code>/debt Али 500000</code> | <code>/goal Дом 200000000</code>"
        ),
        "btn_exp": "➖ Расход",
        "btn_inc": "➕ Доход",
        "btn_rep": "📊 Отчёт",
        "btn_chart": "📈 График",
        "btn_fx": "💱 Курс/Conv",
        "btn_csv": "📤 CSV",
        "btn_scope": "🏛 Контур",
        "btn_lang": "🌐 Язык",
        "btn_undo": "↩️ Отмена",
        "btn_debt": "💳 Долг/Цель",
        "ask_exp": "Расход: <code>сумма категория [card|cash] [заметка]</code>\nПример: <code>45000 food card обед</code>",
        "ask_inc": "Доход: <code>сумма [card|cash] [заметка]</code>\nПример: <code>1500000 cash зарплата</code>",
        "ask_conv": "Конвертация: <code>сумма USD UZS</code>\nПример: <code>200 USD UZS</code>",
        "saved": "✅ [{scope} | {channel}] <b>{amt:,.2f} {ccy}</b> ({cat})",
        "budget_warn": "⚠️ <b>Лимит:</b> по <code>{cat}</code> за 30 дней <b>{spent:,.2f}</b> / <b>{limit:,.2f}</b> ({pct:.0f}%).",
        "rep": (
            "📊 <b>Отчёт (30 дней, {scope})</b>\n"
            "Доходы: <b>{inc:,.2f}</b> (💳 {inc_card:,.0f} | 💵 {inc_cash:,.0f})\n"
            "Расходы: <b>{exp:,.2f}</b> (💳 {exp_card:,.0f} | 💵 {exp_cash:,.0f})\n"
            "Баланс: <b>{bal:,.2f}</b>"
        ),
        "no_data": "Данных пока нет.",
        "undo_ok": "↩️ Последняя запись удалена.",
        "undo_no": "Нет записей для отмены.",
        "photo": "🖼 Фото получено. Подтвердите через <b>➖ Расход</b> или <b>➕ Доход</b>.",
        "bad": "Неверный формат. Проверьте пример.",
        "scope_pick": "Выберите контур:",
        "lang_pick": "Выберите язык:",
    },
    "en": {
        "welcome": (
            "🌍 <b>Global Finance OS</b>\n"
            "Scope: <b>{scope}</b> | Base: <b>{ccy}</b>\n\n"
            "• <code>/add 45000 food card lunch</code>\n"
            "• <code>/income 1500000 cash salary</code>\n"
            "• <code>/fx USD UZS</code> | <code>/conv 200 USD UZS</code>\n"
            "• <code>/alert USD 13000</code> | <code>/limit food 1500000</code>\n"
            "• <code>/debt Ali 500000</code> | <code>/goal House 200000000</code>"
        ),
        "btn_exp": "➖ Expense",
        "btn_inc": "➕ Income",
        "btn_rep": "📊 Report",
        "btn_chart": "📈 Chart",
        "btn_fx": "💱 FX/Conv",
        "btn_csv": "📤 CSV",
        "btn_scope": "🏛 Scope",
        "btn_lang": "🌐 Lang",
        "btn_undo": "↩️ Undo",
        "btn_debt": "💳 Debt/Goal",
        "ask_exp": "Expense: <code>amount category [card|cash] [note]</code>\nExample: <code>45000 food card lunch</code>",
        "ask_inc": "Income: <code>amount [card|cash] [note]</code>\nExample: <code>1500000 cash salary</code>",
        "ask_conv": "Convert: <code>amount USD UZS</code>\nExample: <code>200 USD UZS</code>",
        "saved": "✅ [{scope} | {channel}] <b>{amt:,.2f} {ccy}</b> ({cat})",
        "budget_warn": "⚠️ <b>Budget alert:</b> <code>{cat}</code> 30d spend is <b>{spent:,.2f}</b> / <b>{limit:,.2f}</b> ({pct:.0f}%).",
        "rep": (
            "📊 <b>Report (30d, {scope})</b>\n"
            "Income: <b>{inc:,.2f}</b> (💳 {inc_card:,.0f} | 💵 {inc_cash:,.0f})\n"
            "Expense: <b>{exp:,.2f}</b> (💳 {exp_card:,.0f} | 💵 {exp_cash:,.0f})\n"
            "Balance: <b>{bal:,.2f}</b>"
        ),
        "no_data": "No records yet.",
        "undo_ok": "↩️ Last entry deleted.",
        "undo_no": "Nothing to undo.",
        "photo": "🖼 Image received. Log via <b>➖ Expense</b> or <b>➕ Income</b>.",
        "bad": "Invalid format. Check the example.",
        "scope_pick": "Choose scope:",
        "lang_pick": "Choose language:",
    },
}

ALL_EXP = {v["btn_exp"] for v in TEXTS.values()}
ALL_INC = {v["btn_inc"] for v in TEXTS.values()}
ALL_REP = {v["btn_rep"] for v in TEXTS.values()}
ALL_CHART = {v["btn_chart"] for v in TEXTS.values()}
ALL_FX = {v["btn_fx"] for v in TEXTS.values()}
ALL_CSV = {v["btn_csv"] for v in TEXTS.values()}
ALL_SCOPE = {v["btn_scope"] for v in TEXTS.values()}
ALL_LANG = {v["btn_lang"] for v in TEXTS.values()}
ALL_UNDO = {v["btn_undo"] for v in TEXTS.values()}
ALL_DEBT = {v["btn_debt"] for v in TEXTS.values()}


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
                channel TEXT DEFAULT 'card',
                amount REAL NOT NULL,
                ccy TEXT DEFAULT 'UZS',
                category TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS budgets (
                user_id INTEGER NOT NULL,
                scope TEXT NOT NULL,
                category TEXT NOT NULL,
                monthly_limit REAL NOT NULL,
                PRIMARY KEY (user_id, scope, category)
            );
            CREATE TABLE IF NOT EXISTS fx_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                ccy TEXT NOT NULL,
                target_uzs REAL NOT NULL,
                active INTEGER DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                amount REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS fx_cache (
                base_ccy TEXT PRIMARY KEY,
                rates_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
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
        lang = row[0] if row[0] in TEXTS else "uz"
        scope = row[1] if row[1] in VALID_SCOPES else "personal"
        return lang, scope, row[2] or "UZS"


def keyboard_for(lang: str) -> ReplyKeyboardMarkup:
    t = TEXTS[lang]
    return ReplyKeyboardMarkup(
        [
            [t["btn_exp"], t["btn_inc"]],
            [t["btn_rep"], t["btn_chart"]],
            [t["btn_fx"], t["btn_csv"]],
            [t["btn_debt"], t["btn_undo"]],
            [t["btn_scope"], t["btn_lang"]],
        ],
        resize_keyboard=True,
    )


def fetch_rates(base: str) -> dict:
    base = base.upper()
    try:
        url = FX_API.format(base=base)
        with urllib.request.urlopen(url, timeout=12) as resp:
            data = json.loads(resp.read().decode())
        rates = data.get("rates")
        if rates:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute(
                    "INSERT INTO fx_cache (base_ccy, rates_json, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(base_ccy) DO UPDATE SET rates_json=excluded.rates_json, updated_at=excluded.updated_at",
                    (base, json.dumps(rates), datetime.now(timezone.utc).isoformat()),
                )
            return data
    except Exception as exc:
        logger.warning("FX API fallback for %s: %s", base, exc)
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT rates_json FROM fx_cache WHERE base_ccy = ?", (base,)).fetchone()
    if row:
        return {"rates": json.loads(row[0])}
    return {"rates": {}}


def save_tx(uid: int, scope: str, kind: str, amt: float, cat: str, channel: str, note: str, ccy: str) -> str | None:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    cat_norm = cat.lower()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO ledger (user_id, scope, kind, channel, amount, ccy, category, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (uid, scope, kind, channel, amt, ccy, cat_norm, note, now_str),
        )
        if kind == "expense":
            row = conn.execute(
                "SELECT monthly_limit FROM budgets WHERE user_id=? AND scope=? AND category=?",
                (uid, scope, cat_norm),
            ).fetchone()
            if row and row[0] > 0:
                spent = conn.execute(
                    "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND scope=? AND kind='expense' AND category=? AND created_at>=?",
                    (uid, scope, cat_norm, since),
                ).fetchone()[0]
                pct = (spent / row[0]) * 100.0
                if pct >= 80.0:
                    lang, _, _ = get_profile(uid)
                    return TEXTS[lang]["budget_warn"].format(cat=cat_norm, spent=spent, limit=row[0], pct=pct)
    return None


def parse_amount(raw: str) -> float | None:
    try:
        val = float(raw.replace(",", "."))
        return val if val > 0 else None
    except ValueError:
        return None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang, scope, ccy = get_profile(uid)
    await update.message.reply_text(
        TEXTS[lang]["welcome"].format(scope=scope, ccy=ccy),
        parse_mode="HTML",
        reply_markup=keyboard_for(lang),
    )


async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang, _, _ = get_profile(uid)
    kb = InlineKeyboardMarkup(
        [[
            InlineKeyboardButton("🇺🇿 UZ", callback_data="lang:uz"),
            InlineKeyboardButton("🇷🇺 RU", callback_data="lang:ru"),
            InlineKeyboardButton("🇬🇧 EN", callback_data="lang:en"),
        ]]
    )
    await update.message.reply_text(TEXTS[lang]["lang_pick"], reply_markup=kb)


async def scope_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang, _, _ = get_profile(uid)
    if context.args and context.args[0].lower() in VALID_SCOPES:
        sc = context.args[0].lower()
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "INSERT INTO profiles (user_id, scope) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET scope=excluded.scope",
                (uid, sc),
            )
        await update.message.reply_text(f"Scope -> {sc}", reply_markup=keyboard_for(lang))
        return
    kb = InlineKeyboardMarkup(
        [[
            InlineKeyboardButton("Personal", callback_data="scope:personal"),
            InlineKeyboardButton("Family", callback_data="scope:family"),
            InlineKeyboardButton("Team", callback_data="scope:team"),
            InlineKeyboardButton("Public", callback_data="scope:public"),
        ]]
    )
    await update.message.reply_text(TEXTS[lang]["scope_pick"], reply_markup=kb)


async def cb_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer()
    kind, val = q.data.split(":", 1)
    uid = q.from_user.id
    with sqlite3.connect(DB_PATH) as conn:
        if kind == "lang" and val in TEXTS:
            conn.execute(
                "INSERT INTO profiles (user_id, lang) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET lang=excluded.lang",
                (uid, val),
            )
            lang, scope, ccy = get_profile(uid)
            await q.edit_message_text(f"Lang -> {val.upper()}")
            await context.bot.send_message(
                q.message.chat_id,
                TEXTS[lang]["welcome"].format(scope=scope, ccy=ccy),
                parse_mode="HTML",
                reply_markup=keyboard_for(lang),
            )
        elif kind == "scope" and val in VALID_SCOPES:
            conn.execute(
                "INSERT INTO profiles (user_id, scope) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET scope=excluded.scope",
                (uid, val),
            )
            lang, _, _ = get_profile(uid)
            await q.edit_message_text(f"Scope -> {val}")
            await context.bot.send_message(
                q.message.chat_id,
                f"Scope: {val}",
                reply_markup=keyboard_for(lang),
            )


async def add_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang, scope, ccy = get_profile(uid)
    args = context.args or []
    if len(args) < 2:
        await update.message.reply_text(TEXTS[lang]["ask_exp"], parse_mode="HTML")
        return
    amt = parse_amount(args[0])
    if not amt:
        await update.message.reply_text(TEXTS[lang]["bad"])
        return
    cat = args[1]
    ch = args[2].lower() if len(args) > 2 and args[2].lower() in {"card", "cash"} else "card"
    note = " ".join(args[3:] if ch in args[2:3] else args[2:])
    warn = save_tx(uid, scope, "expense", amt, cat, ch, note, ccy)
    msg = TEXTS[lang]["saved"].format(scope=scope, channel=ch, amt=amt, ccy=ccy, cat=cat)
    if warn:
        msg += "\n" + warn
    await update.message.reply_text(msg, parse_mode="HTML", reply_markup=keyboard_for(lang))


async def income_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang, scope, ccy = get_profile(uid)
    args = context.args or []
    if not args:
        await update.message.reply_text(TEXTS[lang]["ask_inc"], parse_mode="HTML")
        return
    amt = parse_amount(args[0])
    if not amt:
        await update.message.reply_text(TEXTS[lang]["bad"])
        return
    ch = args[1].lower() if len(args) > 1 and args[1].lower() in {"card", "cash"} else "card"
    note = " ".join(args[2:] if ch in args[1:2] else args[1:])
    save_tx(uid, scope, "income", amt, "income", ch, note, ccy)
    await update.message.reply_text(
        TEXTS[lang]["saved"].format(scope=scope, channel=ch, amt=amt, ccy=ccy, cat="income"),
        parse_mode="HTML",
        reply_markup=keyboard_for(lang),
    )


async def fx_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    base = (context.args[0] if context.args else "USD").upper()
    quote = (context.args[1] if len(context.args) > 1 else "UZS").upper()
    rate = fetch_rates(base)["rates"].get(quote)
    if rate is None:
        await update.message.reply_text("Rate not found.")
        return
    await update.message.reply_text(f"1 {base} = <b>{rate:,.4f}</b> {quote}", parse_mode="HTML")


async def conv_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    if len(args) < 3:
        await update.message.reply_text("/conv 200 USD UZS")
        return
    amt = parse_amount(args[0])
    if not amt:
        await update.message.reply_text("/conv 200 USD UZS")
        return
    src, dst = args[1].upper(), args[2].upper()
    rate = fetch_rates(src)["rates"].get(dst)
    if rate is None:
        await update.message.reply_text("Rate not found.")
        return
    await update.message.reply_text(f"🔄 {amt:,.2f} {src} = <b>{amt * rate:,.2f}</b> {dst}", parse_mode="HTML")


async def alert_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args or len(context.args) < 2:
        await update.message.reply_text("/alert USD 13000")
        return
    ccy = context.args[0].upper()
    target = parse_amount(context.args[1])
    if not target:
        await update.message.reply_text("/alert USD 13000")
        return
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO fx_alerts (user_id, ccy, target_uzs) VALUES (?, ?, ?)",
            (update.effective_user.id, ccy, target),
        )
    await update.message.reply_text(f"Alert: {ccy} >= {target:,.2f} UZS")


async def limit_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    _, scope, _ = get_profile(uid)
    if not context.args or len(context.args) < 2:
        await update.message.reply_text("/limit food 1500000")
        return
    cat = context.args[0].lower()
    lim = parse_amount(context.args[1])
    if not lim:
        await update.message.reply_text("/limit food 1500000")
        return
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO budgets (user_id, scope, category, monthly_limit) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, scope, category) DO UPDATE SET monthly_limit=excluded.monthly_limit",
            (uid, scope, cat, lim),
        )
    await update.message.reply_text(f"Budget [{scope}] {cat} = {lim:,.2f}")


async def debt_goal_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    kind = "debt" if (update.message.text or "").startswith("/debt") else "goal"
    if not context.args or len(context.args) < 2:
        await update.message.reply_text("/debt Ali 500000 yoki /goal Uy 200000000")
        return
    title = context.args[0]
    amt = parse_amount(context.args[1])
    if not amt:
        await update.message.reply_text("/debt Ali 500000 yoki /goal Uy 200000000")
        return
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("INSERT INTO items (user_id, kind, title, amount) VALUES (?, ?, ?, ?)", (uid, kind, title, amt))
    await update.message.reply_text(f"Saved {kind}: {title} = {amt:,.2f}")


async def send_report(update: Update, uid: int) -> None:
    lang, scope, _ = get_profile(uid)
    since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(DB_PATH) as conn:
        inc = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND scope=? AND kind='income' AND created_at>=?",
            (uid, scope, since),
        ).fetchone()[0]
        exp = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND scope=? AND kind='expense' AND created_at>=?",
            (uid, scope, since),
        ).fetchone()[0]
        inc_card = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND scope=? AND kind='income' AND channel='card' AND created_at>=?",
            (uid, scope, since),
        ).fetchone()[0]
        inc_cash = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND scope=? AND kind='income' AND channel='cash' AND created_at>=?",
            (uid, scope, since),
        ).fetchone()[0]
        exp_card = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND scope=? AND kind='expense' AND channel='card' AND created_at>=?",
            (uid, scope, since),
        ).fetchone()[0]
        exp_cash = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND scope=? AND kind='expense' AND channel='cash' AND created_at>=?",
            (uid, scope, since),
        ).fetchone()[0]
        cats = conn.execute(
            "SELECT category, SUM(amount) FROM ledger WHERE user_id=? AND scope=? AND kind='expense' AND created_at>=? GROUP BY category ORDER BY SUM(amount) DESC",
            (uid, scope, since),
        ).fetchall()
    msg = TEXTS[lang]["rep"].format(
        scope=scope,
        inc=inc,
        inc_card=inc_card,
        inc_cash=inc_cash,
        exp=exp,
        exp_card=exp_card,
        exp_cash=exp_cash,
        bal=inc - exp,
    )
    if cats and exp > 0:
        msg += "\n" + "\n".join(f"• {c}: <b>{v:,.2f}</b> ({v / exp * 100:.0f}%)" for c, v in cats)
    await update.message.reply_text(msg, parse_mode="HTML", reply_markup=keyboard_for(lang))


async def summary_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_report(update, update.effective_user.id)


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang, scope, ccy = get_profile(uid)
    t = TEXTS[lang]
    txt = (update.message.text or "").strip()

    if txt in ALL_LANG:
        await lang_cmd(update, context)
        return
    if txt in ALL_SCOPE:
        await scope_cmd(update, context)
        return
    if txt in ALL_REP:
        await send_report(update, uid)
        return
    if txt in ALL_FX:
        await update.message.reply_text(t["ask_conv"], parse_mode="HTML", reply_markup=keyboard_for(lang))
        context.user_data["mode"] = "conv"
        return
    if txt in ALL_EXP:
        await update.message.reply_text(t["ask_exp"], parse_mode="HTML", reply_markup=keyboard_for(lang))
        context.user_data["mode"] = "exp"
        return
    if txt in ALL_INC:
        await update.message.reply_text(t["ask_inc"], parse_mode="HTML", reply_markup=keyboard_for(lang))
        context.user_data["mode"] = "inc"
        return
    if txt in ALL_UNDO:
        with sqlite3.connect(DB_PATH) as conn:
            row = conn.execute("SELECT id FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
            if row:
                conn.execute("DELETE FROM ledger WHERE id=?", (row[0],))
                await update.message.reply_text(t["undo_ok"], reply_markup=keyboard_for(lang))
            else:
                await update.message.reply_text(t["undo_no"], reply_markup=keyboard_for(lang))
        return
    if txt in ALL_CSV:
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute(
                "SELECT id,scope,kind,channel,amount,ccy,category,note,created_at FROM ledger WHERE user_id=? ORDER BY id DESC",
                (uid,),
            ).fetchall()
        sio = io.StringIO()
        w = csv.writer(sio)
        w.writerow(["id", "scope", "kind", "channel", "amount", "ccy", "category", "note", "created_at"])
        w.writerows(rows)
        bio = io.BytesIO(sio.getvalue().encode("utf-8-sig"))
        bio.name = "finance_os.csv"
        await update.message.reply_document(bio)
        return
    if txt in ALL_DEBT:
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute("SELECT kind, title, amount FROM items WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall()
        await update.message.reply_text(
            "\n".join(f"• [{k}] {title}: {amt:,.2f}" for k, title, amt in rows) or t["no_data"],
            reply_markup=keyboard_for(lang),
        )
        return
    if txt in ALL_CHART:
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            await update.message.reply_text("pip install matplotlib")
            return
        with sqlite3.connect(DB_PATH) as conn:
            cats = conn.execute(
                "SELECT category, SUM(amount) FROM ledger WHERE user_id=? AND scope=? AND kind='expense' GROUP BY category ORDER BY SUM(amount) DESC",
                (uid, scope),
            ).fetchall()
            totals = conn.execute(
                "SELECT kind, COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND scope=? GROUP BY kind",
                (uid, scope),
            ).fetchall()
        if not cats and not totals:
            await update.message.reply_text(t["no_data"], reply_markup=keyboard_for(lang))
            return
        fig, ax = plt.subplots(figsize=(6.5, 3.8))
        if cats:
            ax.barh([c[0] for c in cats], [c[1] for c in cats])
            ax.set_title(f"Expenses ({scope})")
        else:
            t_map = dict(totals)
            ax.bar(["Income", "Expense"], [t_map.get("income", 0.0), t_map.get("expense", 0.0)])
            ax.set_title(f"Cashflow ({scope})")
        plt.tight_layout()
        buf = io.BytesIO()
        plt.savefig(buf, format="png", dpi=140)
        plt.close(fig)
        buf.seek(0)
        await update.message.reply_photo(buf)
        return

    mode = context.user_data.get("mode")
    parts = txt.split()
    if mode == "exp" and len(parts) >= 2:
        amt = parse_amount(parts[0])
        if amt:
            cat = parts[1]
            ch = parts[2].lower() if len(parts) > 2 and parts[2].lower() in {"card", "cash"} else "card"
            warn = save_tx(uid, scope, "expense", amt, cat, ch, " ".join(parts[2:]), ccy)
            context.user_data["mode"] = None
            msg = t["saved"].format(scope=scope, channel=ch, amt=amt, ccy=ccy, cat=cat)
            if warn:
                msg += "\n" + warn
            await update.message.reply_text(msg, parse_mode="HTML", reply_markup=keyboard_for(lang))
            return
    if mode == "inc" and len(parts) >= 1:
        amt = parse_amount(parts[0])
        if amt:
            ch = parts[1].lower() if len(parts) > 1 and parts[1].lower() in {"card", "cash"} else "card"
            save_tx(uid, scope, "income", amt, "income", ch, " ".join(parts[1:]), ccy)
            context.user_data["mode"] = None
            await update.message.reply_text(
                t["saved"].format(scope=scope, channel=ch, amt=amt, ccy=ccy, cat="income"),
                parse_mode="HTML",
                reply_markup=keyboard_for(lang),
            )
            return
    if mode == "conv" and len(parts) >= 3:
        amt = parse_amount(parts[0])
        if amt:
            src, dst = parts[1].upper(), parts[2].upper()
            rate = fetch_rates(src)["rates"].get(dst)
            context.user_data["mode"] = None
            if rate is not None:
                await update.message.reply_text(
                    f"🔄 {amt:,.2f} {src} = <b>{amt * rate:,.2f}</b> {dst}",
                    parse_mode="HTML",
                    reply_markup=keyboard_for(lang),
                )
                return

    if re.fullmatch(r"\d+(?:[.,]\d+)?", txt):
        await update.message.reply_text(t["ask_conv"], parse_mode="HTML", reply_markup=keyboard_for(lang))
        return
    await update.message.reply_text(t["bad"], reply_markup=keyboard_for(lang))


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang, _, _ = get_profile(update.effective_user.id)
    await update.message.reply_text(TEXTS[lang]["photo"], parse_mode="HTML", reply_markup=keyboard_for(lang))


async def monitor_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("SELECT id, user_id, ccy, target_uzs FROM fx_alerts WHERE active=1").fetchall()
    if not rows:
        return
    rates = fetch_rates("USD")["rates"]
    uzs = rates.get("UZS", 0.0)
    for aid, uid, ccy, target in rows:
        cur = uzs if ccy == "USD" else (uzs / rates[ccy] if rates.get(ccy) else 0.0)
        if cur >= target:
            await context.bot.send_message(uid, f"🔔 FX Alert: {ccy} = {cur:,.2f} UZS (>= {target:,.2f})")
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("UPDATE fx_alerts SET active=0 WHERE id=?", (aid,))


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    if isinstance(context.error, NetworkError):
        logger.warning("Transient network error: %s", context.error)
        return
    logger.exception("Unhandled error", exc_info=context.error)


def main() -> None:
    token = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN")
    init_db()
    app = (
        ApplicationBuilder()
        .token(token)
        .connect_timeout(30.0)
        .read_timeout(60.0)
        .get_updates_connect_timeout(30.0)
        .get_updates_read_timeout(60.0)
        .build()
    )
    for cmd, fn in [
        ("start", start), ("lang", lang_cmd), ("scope", scope_cmd),
        ("add", add_cmd), ("income", income_cmd), ("summary", summary_cmd),
        ("fx", fx_cmd), ("conv", conv_cmd), ("alert", alert_cmd),
        ("limit", limit_cmd), ("debt", debt_goal_cmd), ("goal", debt_goal_cmd),
    ]:
        app.add_handler(CommandHandler(cmd, fn))
    app.add_handler(CallbackQueryHandler(cb_handler))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    app.add_error_handler(error_handler)
    if app.job_queue:
        app.job_queue.run_repeating(monitor_job, interval=3600, first=30)
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
