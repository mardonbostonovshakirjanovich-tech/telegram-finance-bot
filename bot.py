import os
import sqlite3
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

DB_PATH = "finance.db"


def init_db() -> None:
    """Initialize SQLite database and transactions table."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                tx_type TEXT NOT NULL CHECK(tx_type IN ('expense', 'income')),
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def add_transaction(
    user_id: int, tx_type: str, amount: float, category: str, note: str = ""
) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO transactions (user_id, tx_type, amount, category, note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, tx_type, amount, category.lower(), note),
        )
        conn.commit()


def get_summary(user_id: int) -> tuple[float, float, list[tuple[str, float]]]:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE user_id = ? AND tx_type = 'income'",
            (user_id,),
        )
        income = cur.fetchone()[0]

        cur.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE user_id = ? AND tx_type = 'expense'",
            (user_id,),
        )
        expense = cur.fetchone()[0]

        cur.execute(
            """
            SELECT category, SUM(amount)
            FROM transactions
            WHERE user_id = ? AND tx_type = 'expense'
            GROUP BY category
            ORDER BY SUM(amount) DESC
            """,
            (user_id,),
        )
        categories = cur.fetchall()
    return income, expense, categories


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "💰 Finance Tracker Bot\n\n"
        "Commands:\n"
        "/add <amount> <category> [note] — Add expense\n"
        "/income <amount> [note] — Add income\n"
        "/summary — View balance & category breakdown"
    )


async def add_expense(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args
    if len(args) < 2:
        await update.message.reply_text("Usage: /add <amount> <category> [note]")
        return
    try:
        amount = float(args[0])
    except ValueError:
        await update.message.reply_text("Amount must be a number.")
        return

    category = args[1]
    note = " ".join(args[2:])
    add_transaction(update.effective_user.id, "expense", amount, category, note)
    await update.message.reply_text(f"✅ Logged expense: {amount:,.2f} ({category})")


async def add_income(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args
    if len(args) < 1:
        await update.message.reply_text("Usage: /income <amount> [note]")
        return
    try:
        amount = float(args[0])
    except ValueError:
        await update.message.reply_text("Amount must be a number.")
        return

    note = " ".join(args[1:])
    add_transaction(update.effective_user.id, "income", amount, "income", note)
    await update.message.reply_text(f"✅ Logged income: {amount:,.2f}")


async def summary(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    income, expense, categories = get_summary(update.effective_user.id)
    balance = income - expense

    lines = [
        "📊 Financial Summary",
        f"Income:  {income:,.2f}",
        f"Expense: {expense:,.2f}",
        f"Balance: {balance:,.2f}",
    ]
    if categories:
        lines.append("\nExpenses by category:")
        for cat, total in categories:
            lines.append(f"• {cat}: {total:,.2f}")

    await update.message.reply_text("\n".join(lines))


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN environment variable first.")

    init_db()
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("add", add_expense))
    app.add_handler(CommandHandler("income", add_income))
    app.add_handler(CommandHandler("summary", summary))

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
