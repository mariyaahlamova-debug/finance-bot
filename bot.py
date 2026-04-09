import sqlite3
from datetime import datetime
import asyncio
import os

from aiogram import Bot, Dispatcher, types
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, FSInputFile
from openpyxl import Workbook

TOKEN = os.getenv("TOKEN") or "8727301875:AAFyQ1EACtJfTJJOi6HatYuv2N5PvlfeAnk"

bot = Bot(token=TOKEN)
dp = Dispatcher()

conn = sqlite3.connect("data.db")
cursor = conn.cursor()

# Создаем таблицу, если ее еще нет
cursor.execute("""
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT,
    type TEXT,
    category TEXT,
    amount INTEGER
)
""")
conn.commit()

# Если у тебя была старая таблица без id, этот кусок сам ее исправит
cursor.execute("PRAGMA table_info(records)")
columns = [col[1] for col in cursor.fetchall()]

if "id" not in columns:
    cursor.execute("ALTER TABLE records RENAME TO records_old")
    cursor.execute("""
    CREATE TABLE records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        type TEXT,
        category TEXT,
        amount INTEGER
    )
    """)
    cursor.execute("""
    INSERT INTO records (date, type, category, amount)
    SELECT date, type, category, amount
    FROM records_old
    """)
    cursor.execute("DROP TABLE records_old")
    conn.commit()

main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Доход"), KeyboardButton(text="Расход")],
        [KeyboardButton(text="Посчитать")],
        [KeyboardButton(text="Последние записи"), KeyboardButton(text="Удалить запись")],
        [KeyboardButton(text="Выгрузить в Excel")]
    ],
    resize_keyboard=True
)

income_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="+"), KeyboardButton(text="+ м"), KeyboardButton(text="займ")]
    ],
    resize_keyboard=True
)

expense_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Реклама"), KeyboardButton(text="Еда")],
        [KeyboardButton(text="Расходка"), KeyboardButton(text="Опель")],
        [KeyboardButton(text="Бензин"), KeyboardButton(text="Парковка")],
        [KeyboardButton(text="Штрафы"), KeyboardButton(text="ЗП")],
        [KeyboardButton(text="Таня"), KeyboardButton(text="Связь")],
        [KeyboardButton(text="Прочее"), KeyboardButton(text="Займ")]
    ],
    resize_keyboard=True
)

user_state = {}

ALL_CATEGORIES = [
    "+", "+ м", "займ",
    "Реклама", "Еда", "Расходка", "Опель", "Бензин", "Парковка",
    "Штрафы", "ЗП", "Таня", "Связь", "Прочее", "Займ"
]

@dp.message()
async def handler(message: types.Message):
    text = message.text
    user_id = message.from_user.id

    if user_id not in user_state:
        user_state[user_id] = {}

    # Старт
    if text == "/start":
        user_state[user_id] = {}
        await message.answer("Выбери действие", reply_markup=main_kb)

    # Доход
    elif text == "Доход":
        user_state[user_id] = {"mode": "add", "type": "Доход"}
        await message.answer("Выбери категорию дохода", reply_markup=income_kb)

    # Расход
    elif text == "Расход":
        user_state[user_id] = {"mode": "add", "type": "Расход"}
        await message.answer("Выбери категорию расхода", reply_markup=expense_kb)

    # Выбор категории
    elif text in ALL_CATEGORIES:
        if user_state[user_id].get("mode") == "add":
            user_state[user_id]["category"] = text
            await message.answer("Введи сумму", reply_markup=main_kb)

    # Сохранение суммы
    elif text.isdigit() and user_state[user_id].get("mode") == "add":
        state = user_state[user_id]
        if "type" in state and "category" in state:
            date = datetime.now().strftime("%d.%m.%Y")
            cursor.execute(
                "INSERT INTO records (date, type, category, amount) VALUES (?, ?, ?, ?)",
                (date, state["type"], state["category"], int(text))
            )
            conn.commit()
            user_state[user_id] = {}
            await message.answer("Сохранено", reply_markup=main_kb)
        else:
            await message.answer("Сначала выбери Доход или Расход", reply_markup=main_kb)

    # Посчитать
    elif text == "Посчитать":
        rows = cursor.execute("SELECT type, category, amount FROM records").fetchall()
        total = 0
        loans = 0

        for rec_type, category, amount in rows:
            if rec_type == "Доход":
                total += amount
                if category == "займ":
                    loans += amount
            elif rec_type == "Расход":
                total -= amount
                if category == "Займ":
                    loans -= amount

        await message.answer(f"{total} (займ {loans})", reply_markup=main_kb)

    # Последние записи
    elif text == "Последние записи":
        rows = cursor.execute("""
            SELECT id, date, type, category, amount
            FROM records
            ORDER BY id DESC
            LIMIT 10
        """).fetchall()

        if not rows:
            await message.answer("Записей пока нет", reply_markup=main_kb)
        else:
            lines = ["Последние записи:"]
            for rec_id, date, rec_type, category, amount in rows:
                lines.append(f"{rec_id}. {date} | {rec_type} | {category} | {amount}")
            await message.answer("\n".join(lines), reply_markup=main_kb)

    # Удалить запись
    elif text == "Удалить запись":
        rows = cursor.execute("""
            SELECT id, date, type, category, amount
            FROM records
            ORDER BY id DESC
            LIMIT 10
        """).fetchall()

        if not rows:
            await message.answer("Удалять пока нечего", reply_markup=main_kb)
        else:
            user_state[user_id] = {"mode": "delete"}
            lines = ["Отправь номер записи, которую надо удалить:"]
            for rec_id, date, rec_type, category, amount in rows:
                lines.append(f"{rec_id}. {date} | {rec_type} | {category} | {amount}")
            await message.answer("\n".join(lines), reply_markup=main_kb)

    # Если пользователь прислал номер для удаления
    elif text.isdigit() and user_state[user_id].get("mode") == "delete":
        rec_id = int(text)

        row = cursor.execute(
            "SELECT id, date, type, category, amount FROM records WHERE id = ?",
            (rec_id,)
        ).fetchone()

        if row is None:
            await message.answer("Такой записи нет", reply_markup=main_kb)
        else:
            cursor.execute("DELETE FROM records WHERE id = ?", (rec_id,))
            conn.commit()
            user_state[user_id] = {}
            await message.answer(f"Запись {rec_id} удалена", reply_markup=main_kb)

    # Выгрузить в Excel
    elif text == "Выгрузить в Excel":
        wb = Workbook()
        ws = wb.active
        ws.title = "Отчет"

        headers = [
            "Дата", "+", "+ м", "займ",
            "Реклама", "Еда", "Расходка", "Опель", "Бензин", "Парковка",
            "Штрафы", "ЗП", "Таня", "Связь", "Прочее", "Займ"
        ]
        ws.append(headers)

        data = {}
        rows = cursor.execute("SELECT date, type, category, amount FROM records").fetchall()

        for date, rec_type, category, amount in rows:
            if date not in data:
                data[date] = {h: 0 for h in headers[1:]}
            if category in data[date]:
                data[date][category] += amount

        for date in data:
            row = [date] + [data[date][h] for h in headers[1:]]
            ws.append(row)

        # Строка ИТОГО
        totals = {h: 0 for h in headers[1:]}
        for date in data:
            for h in headers[1:]:
                totals[h] += data[date][h]

        total_row = ["ИТОГО"] + [totals[h] for h in headers[1:]]
        ws.append(total_row)

        file_name = "report.xlsx"
        wb.save(file_name)

        await message.answer_document(FSInputFile(file_name), reply_markup=main_kb)

    else:
        await message.answer("Нажми нужную кнопку", reply_markup=main_kb)

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())