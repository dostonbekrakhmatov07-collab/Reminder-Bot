import json
import threading
import time
from datetime import datetime, timedelta
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
import asyncio

TASKS_FILE = "tasks.json"
CATEGORIES = ["🏫 Учёба", "🏆 Спорт", "👨‍💻 Работа", "🛒 Покупки", "❤️ Личное"]

# ------------------------ Работа с файлами ------------------------

def load_tasks():
    try:
        with open(TASKS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return []

def save_tasks(tasks):
    with open(TASKS_FILE, "w", encoding="utf-8") as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)

# ------------------------ Напоминание ------------------------

def schedule_reminder(app, chat_id, text, remind_time):
    def reminder():
        while True:
            if datetime.now() >= remind_time:
                app.bot.send_message(chat_id, f"🔔 Напоминание: {text}")
                break
            time.sleep(5)
    threading.Thread(target=reminder, daemon=True).start()

# ------------------------ Клавиатуры ------------------------

def gen_date_kb():
    now = datetime.now()
    days = [[(now + timedelta(days=i)).strftime("%Y-%m-%d")] for i in range(7)]
    return ReplyKeyboardMarkup(days, resize_keyboard=True)

def gen_time_kb():
    times = []
    for h in range(24):
        times.append([f"{h:02d}:00", f"{h:02d}:30"])
    return ReplyKeyboardMarkup(times, resize_keyboard=True)
CATEGORY_KB = ReplyKeyboardMarkup([[c] for c in CATEGORIES], resize_keyboard=True)

# ------------------------ Статистика ------------------------

def get_stats(tasks):
    total = len(tasks)
    done = len([t for t in tasks if t.get("done")])
    overdue = len([t for t in tasks if not t.get("done") and datetime.strptime(t['time'], "%Y-%m-%d %H:%M") < datetime.now()])
    return total, done, overdue

# ------------------------ Команды бота ------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    main_kb = ReplyKeyboardMarkup([
        ["➕ Добавить задачу", "📋 Мои задачи"],
        ["📂 Фильтр по категории", "✔ Выполненные задачи"],
        ["📊 Статистика", "❌ Удалить задачу"]
    ], resize_keyboard=True)
    await update.message.reply_text("Привет! Я твой бот-напоминалка. Что делаем?", reply_markup=main_kb)

async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    chat_id = update.message.chat_id
    tasks = load_tasks()

    if text == "➕ Добавить задачу":
        context.user_data['add_mode'] = 'text'
        await update.message.reply_text("Введи текст задачи:")
        return

    if context.user_data.get('add_mode') == 'text':
        context.user_data['task_text'] = text
        context.user_data['add_mode'] = 'category'
        await update.message.reply_text("Выбери категорию:", reply_markup=CATEGORY_KB)
        return

    if context.user_data.get('add_mode') == 'category':
        if text not in CATEGORIES:
            await update.message.reply_text("Выбери категорию из кнопок.")
            return
        context.user_data['category'] = text
        context.user_data['add_mode'] = 'date'
        await update.message.reply_text("Выбери дату:", reply_markup=gen_date_kb())
        return

    if context.user_data.get('add_mode') == 'date':
        context.user_data['date'] = text
        context.user_data['add_mode'] = 'time'
        await update.message.reply_text("Теперь выбери время:", reply_markup=gen_time_kb())
        return

    if context.user_data.get('add_mode') == 'time':
        dt_str = f"{context.user_data['date']} {text}"
        try:
            remind_time = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
        except:
            await update.message.reply_text("Неверное время, попробуй снова.")
            return

        task = {
            "chat_id": chat_id,
            "text": context.user_data['task_text'],
            "category": context.user_data['category'],
            "time": dt_str,
            "done": False
        }

        tasks.append(task)
        save_tasks(tasks)
        app = context.application
        schedule_reminder(app, chat_id, task['text'], remind_time)

        await update.message.reply_text("Задача добавлена ✔", reply_markup=ReplyKeyboardRemove())
        context.user_data.clear()
        return

    if text == "📋 Мои задачи":
        active = [t for t in tasks if not t['done']]
        if not active:
            await update.message.reply_text("Активных задач нет.")
            return
        msg = "📌 Твои задачи:\n" + "\n".join([f"{i+1}) {t['text']} — {t['time']} ({t['category']})" for i, t in enumerate(active)])
        await update.message.reply_text(msg)
        return

    if text == "📂 Фильтр по категории":
        await update.message.reply_text("Выбери категорию:", reply_markup=CATEGORY_KB)
        context.user_data['filter'] = True
        return

    if context.user_data.get('filter'):
        if text not in CATEGORIES:
            await update.message.reply_text("Выбери категорию из кнопок.")
            return
        filtered = [t for t in tasks if t['category'] == text and not t['done']]
        if not filtered:
            await update.message.reply_text("В этой категории нет задач.", reply_markup=ReplyKeyboardRemove())
        else:
            msg = f"📂 Задачи категории {text}:\n" + "\n".join([f"• {t['text']} — {t['time']}" for t in filtered])
            await update.message.reply_text(msg, reply_markup=ReplyKeyboardRemove())
        context.user_data['filter'] = False
        return

    if text == "📊 Статистика":
        total, done, overdue = get_stats(tasks)
        msg = f"📊 Статистика задач:\nВсего: {total}\nВыполнено: {done}\nПросрочено: {overdue}"
        await update.message.reply_text(msg)
        return

    if text == "✔ Выполненные задачи":
        undone = [t for t in tasks if not t['done']]
        if not undone:
            await update.message.reply_text("Нет активных задач.")
            return
        msg = "Введите номер задачи для отметки выполненной:\n" + "\n".join([f"{i+1}) {t['text']} — {t['time']}" for i, t in enumerate(undone)])
        context.user_data['done_mode'] = True
        await update.message.reply_text(msg)
        return

    if context.user_data.get('done_mode'):
        try:
            idx = int(text) - 1
            active = [t for t in tasks if not t['done']]
            task = active[idx]
            task['done'] = True
            save_tasks(tasks)
            await update.message.reply_text("Отмечено как выполненное ✔")
        except:
            await update.message.reply_text("Неверный номер.")
        context.user_data['done_mode'] = False
        return

    if text == "❌ Удалить задачу":
        if not tasks:
            await update.message.reply_text("Удалять нечего.")
            return
        msg = "Напиши номер задачи для удаления:\n" + "\n".join([f"{i+1}) {t['text']} — {t['time']}" for i, t in enumerate(tasks)])
        context.user_data['del_mode'] = True
        await update.message.reply_text(msg)
        return

    if context.user_data.get('del_mode'):
        try:
            idx = int(text) - 1
            deleted = tasks.pop(idx)
            save_tasks(tasks)
            await update.message.reply_text(f"Удалено: {deleted['text']}")
        except:
            await update.message.reply_text("Неверный номер.")
        context.user_data['del_mode'] = False
        return

# ---------------- Запуск ----------------

if __name__ == "__main__":
    app = ApplicationBuilder().token("8297753520:AAGk_9SLQFz_JkO9cclQbJ8h9J0AVErguBg").build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    print("Бот запущен...")
    app.run_polling()

