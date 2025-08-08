import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import ChatMemberUpdated
from dotenv import load_dotenv
import sqlite3
import asyncio
import os


# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Загружаем переменные из .env
load_dotenv()

# Получаем токен
TOKEN = os.getenv('BOT_TOKEN')  # Автоматически берет из .env
bot = Bot(token=TOKEN)
dp = Dispatcher()

# Простая база данных
conn = sqlite3.connect('tracker.db')
cursor = conn.cursor()

cursor.execute('''CREATE TABLE IF NOT EXISTS links (
    link TEXT PRIMARY KEY,
    creator_id INTEGER,
    join_count INTEGER DEFAULT 0
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER,
    link TEXT,
    PRIMARY KEY (user_id, link)
)''')
conn.commit()

@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "Привет! Просто отправь мне инвайт-ссылку на канал/чат, "
        "и я буду считать сколько людей по ней подписалось.\n\n"
        "Проверить статистику: /stats"
    )

@dp.message(lambda msg: msg.text and msg.text.startswith("https://t.me/"))
async def handle_link(message: types.Message):
    link = message.text.strip()
    user_id = message.from_user.id
    
    try:
        # Добавляем ссылку в базу
        cursor.execute(
            "INSERT OR IGNORE INTO links (link, creator_id) VALUES (?, ?)",
            (link, user_id)
        )
        conn.commit()
        
        await message.answer(f"🔗 Начинаю отслеживать ссылку: {link}")
        
    except Exception as e:
        logger.error(f"Ошибка добавления ссылки: {e}")
        await message.answer("❌ Не удалось добавить ссылку")

@dp.message(Command("stats"))
async def show_stats(message: types.Message):
    try:
        cursor.execute(
            "SELECT link, join_count FROM links WHERE creator_id=?",
            (message.from_user.id,)
        )
        stats = cursor.fetchall()
        
        if not stats:
            await message.answer("📭 У вас нет отслеживаемых ссылок")
            return
            
        text = "📊 Ваши ссылки и статистика:\n\n"
        for link, count in stats:
            text += f"🔗 {link}\n👥 Подписчиков: {count}\n\n"
        
        await message.answer(text)
        
    except Exception as e:
        logger.error(f"Ошибка статистики: {e}")
        await message.answer("❌ Ошибка получения статистики")

@dp.chat_member()
async def track_new_member(event: ChatMemberUpdated):
    if event.new_chat_member.status == "member":
        try:
            user_id = event.new_chat_member.user.id
            
            # Получаем все ссылки для уведомления
            cursor.execute("SELECT link FROM links")
            links = cursor.fetchall()
            
            if not links:
                return
                
            for (link,) in links:
                # Проверяем дубликаты
                cursor.execute(
                    "SELECT 1 FROM users WHERE user_id=? AND link=?",
                    (user_id, link)
                )
                if not cursor.fetchone():
                    # Обновляем статистику
                    cursor.execute(
                        "UPDATE links SET join_count = join_count + 1 WHERE link=?",
                        (link,)
                    )
                    cursor.execute(
                        "INSERT INTO users (user_id, link) VALUES (?, ?)",
                        (user_id, link)
                    )
                    conn.commit()
                    
                    # Уведомляем создателя
                    cursor.execute(
                        "SELECT creator_id FROM links WHERE link=?",
                        (link,)
                    )
                    creator_id = cursor.fetchone()[0]
                    
                    try:
                        await bot.send_message(
                            creator_id,
                            f"🎉 Новый подписчик!\n"
                            f"🔗 По ссылке: {link}\n"
                            f"👤 Пользователь: @{event.new_chat_member.user.username or 'без username'}"
                        )
                    except Exception as e:
                        logger.error(f"Ошибка уведомления: {e}")
                        
        except Exception as e:
            logger.error(f"Ошибка отслеживания: {e}")

async def main():
    await dp.start_polling(bot)

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен")
    finally:

        conn.close()
