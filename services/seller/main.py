import os
import json
import asyncio
import logging
import asyncpg
import redis.asyncio as redis
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from dotenv import load_dotenv

# Импорт роутера и вспомогательных функций
from services.seller.handlers import router as seller_router
from services.seller.keyboards import get_buy_kb
from services.seller.utils import mask_text
from services.seller.admin import router as admin_router

load_dotenv()

# Настройки логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Конфиги
BOT_TOKEN = os.getenv("BOT_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost")
LEAD_PRICE = 300.0

async def notification_worker(bot: Bot, pool, redis_client):
    """
    Фоновая задача: слушает Redis и рассылает уведомления о новых лидах.
    Реализует МЕХАНИЗМ 1: Прозрачность (маскировка контактов).
    """
    logger.info("Service C (Worker): Запущен слушатель уведомлений...")
    
    while True:
        try:
            # Блокирующее чтение из очереди (ждет, пока Service B что-то пришлет)
            item = await redis_client.blpop("notifications_queue", timeout=5)
            
            if item:
                # item[1] содержит JSON строку
                data = json.loads(item[1])
                
                # 1. Маскируем текст (скрываем телефоны и ссылки)
                masked_text = mask_text(data['raw_text'])
                
                message_text = (
                    f"⚡️ **НОВЫЙ ЗАКАЗ: {data['category']}**\n"
                    f"🏠 ЖК: {data['lcd_name']}\n\n"
                    f"📝 Текст запроса:\n"
                    f"\"{masked_text}\"\n\n"
                    f"💰 Цена контакта: {int(LEAD_PRICE)}₽\n"
                    f"👇 *Нажми кнопку, чтобы купить и увидеть контакты*"
                )

                # 2. Получаем список пользователей для рассылки
                # (В будущем тут можно добавить фильтр по подпискам на ЖК)
                async with pool.acquire() as conn:
                    users = await conn.fetch("""
                        SELECT telegram_id FROM users 
                        WHERE balance >= $1
                    """, LEAD_PRICE)

                # 3. Рассылка
                counter = 0
                for user in users:
                    try:
                        await bot.send_message(
                            chat_id=user['telegram_id'],
                            text=message_text,
                            parse_mode="Markdown",
                            reply_markup=get_buy_kb(data['lead_id'], LEAD_PRICE)
                        )
                        counter += 1
                    except Exception as e:
                        # Юзер заблокировал бота или другая ошибка
                        logger.error(f"Не удалось отправить юзеру {user['telegram_id']}: {e}")
                
                logger.info(f"Рассылка выполнена для {counter} пользователей.")
                
        except Exception as e:
            logger.error(f"Ошибка в воркере: {e}")
            await asyncio.sleep(5) # Ждем немного перед перезапуском цикла при ошибке

async def main():
    logger.info("Запуск Service C (Seller Bot)...")
    
    # 1. Инициализация инфраструктуры
    pool = await asyncpg.create_pool(DATABASE_URL)
    redis_client = redis.from_url(REDIS_URL)
    bot = Bot(token=BOT_TOKEN)
    
    # 2. Настройка Dispatcher
    # Передаем pool и redis_client в workflow_data, 
    # чтобы они были доступны в handlers.py как аргументы функций
    dp = Dispatcher(storage=MemoryStorage())
    dp["pool"] = pool
    dp["redis_client"] = redis_client
    
    # Подключаем роутер с админкой и логикой
    dp.include_router(admin_router)
    dp.include_router(seller_router)

    # 3. Удаляем вебхуки и запускаем
    await bot.delete_webhook(drop_pending_updates=True)
    
    # Запускаем параллельно: опрос бота (Polling) и рассыльщик (Worker)
    await asyncio.gather(
        dp.start_polling(bot),
        notification_worker(bot, pool, redis_client)
    )

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот остановлен.")