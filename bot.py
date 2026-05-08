from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, ConversationHandler, CallbackQueryHandler
import sqlite3
from datetime import datetime
from threading import Thread
from flask import Flask
import os

# --- راه‌اندازی سرور Flask برای Render ---
flask_app = Flask(__name__)

@flask_app.route('/')
@flask_app.route('/health')
def health():
    return "OK", 200

def run_flask():
    port = int(os.environ.get("PORT", 5000))
    flask_app.run(host="0.0.0.0", port=port)

# --- کد اصلی ربات ---
TOKEN = os.environ.get("TELEGRAM_TOKEN")
if not TOKEN:
    raise ValueError("No TELEGRAM_TOKEN found in environment variables")

# وضعیت‌های مکالمه (بدون تغییر)
SELECTING_DELETE = 1
SELECTING_EDIT = 2
SELECTING_FIELD = 3
EDITING_CATEGORY = 4
EDITING_AMOUNT = 5

# --- صفحه کلید اصلی (بدون تغییر)---
def get_main_keyboard():
    keyboard = [
        [KeyboardButton("➕ Add Expense"), KeyboardButton("📊 Report")],
        [KeyboardButton("📋 Last Expenses"), KeyboardButton("🗑 Delete Expense")],
        [KeyboardButton("✏️ Edit Expense"), KeyboardButton("❓ Help")]
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

# --- دیتابیس و توابع کمکی (بدون تغییر)---
def init_db():
    conn = sqlite3.connect("finance.db")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    category TEXT,
                    amount INTEGER,
                    date TEXT
                )''')
    conn.commit()
    conn.close()
init_db()

# ... (بقیه توابع add_expense, get_total, get_last, get_list, delete_expense, update_expense به همین شکل قبلی) ...
# برای جلوگیری از طولانی شدن کد، توابع میانی حذف شدند. لطفاً توابع get_total, get_last, get_list, delete_expense, update_expense را از کد قبلی خود اینجا قرار دهید.

def add_expense(user_id, category, amount):
    conn = sqlite3.connect("finance.db")
    c = conn.cursor()
    c.execute("INSERT INTO expenses (user_id, category, amount, date) VALUES (?, ?, ?, ?)",
              (user_id, category, amount, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_total(user_id):
    conn = sqlite3.connect("finance.db")
    c = conn.cursor()
    c.execute("SELECT SUM(amount) FROM expenses WHERE user_id = ?", (user_id,))
    total = c.fetchone()[0]
    conn.close()
    return total if total else 0

def get_last(user_id, limit=5):
    conn = sqlite3.connect("finance.db")
    c = conn.cursor()
    c.execute("SELECT category, amount, date FROM expenses WHERE user_id = ? ORDER BY date DESC LIMIT ?", (user_id, limit))
    rows = c.fetchall()
    conn.close()
    return rows

def get_list(user_id, limit=10):
    conn = sqlite3.connect("finance.db")
    c = conn.cursor()
    c.execute("SELECT id, category, amount, date FROM expenses WHERE user_id = ? ORDER BY date DESC LIMIT ?", (user_id, limit))
    rows = c.fetchall()
    conn.close()
    return rows

def delete_expense(exp_id, user_id):
    conn = sqlite3.connect("finance.db")
    c = conn.cursor()
    c.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (exp_id, user_id))
    deleted = c.rowcount > 0
    conn.commit()
    conn.close()
    return deleted

def update_expense(exp_id, user_id, category=None, amount=None):
    conn = sqlite3.connect("finance.db")
    c = conn.cursor()
    if category is not None and amount is not None:
        c.execute("UPDATE expenses SET category = ?, amount = ? WHERE id = ? AND user_id = ?", (category, amount, exp_id, user_id))
    elif category is not None:
        c.execute("UPDATE expenses SET category = ? WHERE id = ? AND user_id = ?", (category, exp_id, user_id))
    elif amount is not None:
        c.execute("UPDATE expenses SET amount = ? WHERE id = ? AND user_id = ?", (amount, exp_id, user_id))
    else:
        return False
    updated = c.rowcount > 0
    conn.commit()
    conn.close()
    return updated

# --- توابع اصلی ربات (بدون تغییر، فقط اضافه شدن import os و حذف TOKEN داخلی)---
# ... (بقیه توابع start, help_command, report, last, del_start, del_confirm, edit_start, edit_choose, select_field, edit_category, edit_amount, handle_buttons به همین شکل قبلی) ...
async def start(update, context):
    await update.message.reply_text("Hello! I am your finance bot. Use buttons below.", reply_markup=get_main_keyboard())

async def help_command(update, context):
    await update.message.reply_text(
        "Commands:\n/start, /help, /report, /last\n\n"
        "To add expense: send description and amount (e.g., 'bread 20')\n"
        "I will suggest a category. You can confirm or change it."
    )

async def report(update, context):
    total = get_total(update.effective_user.id)
    if total:
        await update.message.reply_text(f"📊 Total expenses: {total}")
    else:
        await update.message.reply_text("No expenses yet.")

async def last(update, context):
    expenses = get_last(update.effective_user.id)
    if not expenses:
        await update.message.reply_text("No expenses.")
        return
    msg = "📋 *Last 5 expenses:*\n"
    for cat, amt, date in expenses:
        msg += f"• {cat}: {amt} ({date[:10]})\n"
    await update.message.reply_text(msg, parse_mode="Markdown")


async def del_start(update, context):
    user_id = update.effective_user.id
    lst = get_list(user_id)
    if not lst:
        await update.message.reply_text("Nothing to delete.")
        return ConversationHandler.END
    msg = "Send number of expense to delete:\n"
    btns = []
    for i, (eid, cat, amt, date) in enumerate(lst, 1):
        msg += f"{i}. {cat}: {amt} ({date[:10]})\n"
        btns.append([KeyboardButton(str(i))])
    context.user_data['del_list'] = lst
    await update.message.reply_text(msg, reply_markup=ReplyKeyboardMarkup(btns, one_time_keyboard=True, resize_keyboard=True))
    return SELECTING_DELETE

async def del_confirm(update, context):
    try:
        choice = int(update.message.text)
        lst = context.user_data.get('del_list', [])
        if 1 <= choice <= len(lst):
            eid = lst[choice-1][0]
            if delete_expense(eid, update.effective_user.id):
                await update.message.reply_text("✅ Deleted.")
            else:
                await update.message.reply_text("❌ Failed.")
        else:
            await update.message.reply_text("Invalid number.")
    except:
        await update.message.reply_text("Send a number.")
    await update.message.reply_text("Main menu:", reply_markup=get_main_keyboard())
    return ConversationHandler.END

async def edit_start(update, context):
    user_id = update.effective_user.id
    lst = get_list(user_id)
    if not lst:
        await update.message.reply_text("Nothing to edit.")
        return ConversationHandler.END
    msg = "Send number of expense to edit:\n"
    btns = []
    for i, (eid, cat, amt, date) in enumerate(lst, 1):
        msg += f"{i}. {cat}: {amt} ({date[:10]})\n"
        btns.append([KeyboardButton(str(i))])
    context.user_data['edit_list'] = lst
    await update.message.reply_text(msg, reply_markup=ReplyKeyboardMarkup(btns, one_time_keyboard=True, resize_keyboard=True))
    return SELECTING_EDIT

async def edit_choose(update, context):
    try:
        choice = int(update.message.text)
        lst = context.user_data.get('edit_list', [])
        if 1 <= choice <= len(lst):
            eid = lst[choice-1][0]
            context.user_data['editing_id'] = eid
            kb = [[KeyboardButton("Category"), KeyboardButton("Amount")]]
            await update.message.reply_text("What do you want to edit?", reply_markup=ReplyKeyboardMarkup(kb, one_time_keyboard=True, resize_keyboard=True))
            return SELECTING_FIELD
        else:
            await update.message.reply_text("Invalid number.")
            return ConversationHandler.END
    except:
        await update.message.reply_text("Send a number.")
        return ConversationHandler.END

async def select_field(update, context):
    text = update.message.text
    if text == "Category":
        await update.message.reply_text("Send the new category name (e.g., 'food'):")
        return EDITING_CATEGORY
    elif text == "Amount":
        await update.message.reply_text("Send the new amount (number):")
        return EDITING_AMOUNT
    else:
        await update.message.reply_text("Please choose Category or Amount.")
        return SELECTING_FIELD

async def edit_category(update, context):
    new_cat = update.message.text.strip()
    eid = context.user_data.get('editing_id')
    user_id = update.effective_user.id
    if update_expense(eid, user_id, category=new_cat):
        await update.message.reply_text(f"✅ Category changed to '{new_cat}'.")
    else:
        await update.message.reply_text("❌ Update failed.")
    await update.message.reply_text("Main menu:", reply_markup=get_main_keyboard())
    return ConversationHandler.END

async def edit_amount(update, context):
    try:
        new_amt = int(update.message.text.strip())
        eid = context.user_data.get('editing_id')
        user_id = update.effective_user.id
        if update_expense(eid, user_id, amount=new_amt):
            await update.message.reply_text(f"✅ Amount changed to {new_amt}.")
        else:
            await update.message.reply_text("❌ Update failed.")
    except ValueError:
        await update.message.reply_text("Amount must be a number.")
    await update.message.reply_text("Main menu:", reply_markup=get_main_keyboard())
    return ConversationHandler.END

# --- هندلر دکمه‌ها و تابع اصلی ---
async def handle_buttons(update, context):
    text = update.message.text
    if text == "➕ Add Expense":
        await update.message.reply_text("Send expense as: description amount (e.g., 'bread 20')")
    elif text == "📊 Report":
        await report(update, context)
    elif text == "📋 Last Expenses":
        await last(update, context)
    elif text == "❓ Help":
        await help_command(update, context)
    else:
        await record(update, context) # فرض بر این است که تابع record وجود دارد

async def record(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text.strip()
    parts = text.rsplit(' ', 1)
    if len(parts) < 2:
        await update.message.reply_text("Please send expense as: description amount (e.g., 'bread 20')")
        return
    description = parts[0]
    try:
        amount = int(parts[1])
    except ValueError:
        await update.message.reply_text("Amount must be a number.")
        return

    # در اینجا می‌توانید تابع دسته‌بندی خود را قرار دهید (suggest_category)
    suggested_cat = "other" # فعلا یک مقدار پیش‌فرض
    context.user_data['pending_expense'] = {
        'user_id': user_id,
        'description': description,
        'amount': amount,
        'suggested_cat': suggested_cat
    }
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"✅ Yes ({suggested_cat})", callback_data="confirm_yes"),
        InlineKeyboardButton("❌ No, change", callback_data="confirm_no")]
    ])
    await update.message.reply_text(
        f"I think this is '{suggested_cat}'. Is that correct?",
        reply_markup=keyboard
    )

async def category_confirmation_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    pending = context.user_data.get('pending_expense')
    if not pending:
        await query.edit_message_text("Session expired. Please send expense again.")
        return

    user_id = pending['user_id']
    amount = pending['amount']
    description = pending['description']

    if data == "confirm_yes":
        category = pending['suggested_cat']
        add_expense(user_id, category, amount)
        await query.edit_message_text(f"✅ Recorded: {category} = {amount} (for '{description}')")
        del context.user_data['pending_expense']
    elif data == "confirm_no":
        await query.edit_message_text("Please enter the correct category name (e.g., 'food', 'transport', 'shopping', etc.):")
        context.user_data['awaiting_manual_category'] = pending

async def manual_category_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if 'awaiting_manual_category' not in context.user_data:
        return
    pending = context.user_data.pop('awaiting_manual_category')
    user_id = update.effective_user.id
    if user_id != pending['user_id']:
        await update.message.reply_text("Please use /start to begin.")
        return
    category = update.message.text.strip().lower()
    amount = pending['amount']
    description = pending['description']
    add_expense(user_id, category, amount)
    await update.message.reply_text(f"✅ Recorded with your category: {category} = {amount} (for '{description}')")
    if 'pending_expense' in context.user_data:
        del context.user_data['pending_expense']


def main():
    # راه‌اندازی ربات در یک Thread جداگانه
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("report", report))
    app.add_handler(CommandHandler("last", last))
    
    app.add_handler(CallbackQueryHandler(category_confirmation_callback, pattern="^confirm_"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, manual_category_handler), group=1)
    
    delete_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^🗑 Delete Expense$"), del_start)],
        states={SELECTING_DELETE: [MessageHandler(filters.TEXT & ~filters.COMMAND, del_confirm)]},
        fallbacks=[]
    )
    app.add_handler(delete_conv)
    
    edit_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^✏️ Edit Expense$"), edit_start)],
        states={
            SELECTING_EDIT: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_choose)],
            SELECTING_FIELD: [MessageHandler(filters.TEXT & ~filters.COMMAND, select_field)],
            EDITING_CATEGORY: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_category)],
            EDITING_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_amount)],
        },
        fallbacks=[]
    )
    app.add_handler(edit_conv)
    
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_buttons), group=2)
    
    print("Bot is polling...")
    app.run_polling()

if __name__ == "__main__":
    # اجرای Flask در یک thread جداگانه
    flask_thread = Thread(target=run_flask)
    flask_thread.start()
    # اجرای ربات در thread اصلی
    main()