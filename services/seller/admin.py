# services/seller/admin.py
from aiogram import Router, types, F
from aiogram.filters import Command, Filter
from aiogram.types import Message

# Укажи здесь свой ID (можно узнать у @userinfobot)
ADMIN_IDS = [123456789, 987654321]

class IsAdmin(Filter):
    async def __call__(self, message: Message) -> bool:
        return message.from_user.id in ADMIN_IDS

router = Router()
# Применяем фильтр ко всем хендлерам в этом роутере
router.message.filter(IsAdmin())

# --- СТАТИСТИКА ---
@router.message(Command("stats"))
async def cmd_stats(message: Message, pool):
    async with pool.acquire() as conn:
        # Всего юзеров
        users_count = await conn.fetchval("SELECT COUNT(*) FROM users")
        # Всего лидов
        leads_count = await conn.fetchval("SELECT COUNT(*) FROM leads")
        # Продано лидов
        sold_count = await conn.fetchval("SELECT COUNT(*) FROM leads WHERE status = 'sold'")
        # Денег в системе (сумма балансов)
        total_money = await conn.fetchval("SELECT SUM(balance) FROM users") or 0
        
    text = (
        f"📊 **Статистика Бота**\n"
        f"👥 Пользователей: {users_count}\n"
        f"📨 Всего лидов поймано: {leads_count}\n"
        f"💰 Продано контактов: {sold_count}\n"
        f"🏦 Деньги на руках юзеров: {int(total_money)}₽"
    )
    await message.answer(text, parse_mode="Markdown")

# --- ВЫДАЧА БАЛАНСА ---
# Использование: /add_balance 12345678 1000
@router.message(Command("add_balance"))
async def cmd_add_balance(message: Message, pool):
    try:
        args = message.text.split()
        target_user_id = int(args[1])
        amount = float(args[2])
        
        async with pool.acquire() as conn:
            # Проверяем, есть ли такой юзер
            user = await conn.fetchrow("SELECT full_name FROM users WHERE telegram_id = $1", target_user_id)
            if not user:
                await message.answer("❌ Юзер не найден в базе (пусть нажмет /start).")
                return
                
            await conn.execute(
                "UPDATE users SET balance = balance + $1 WHERE telegram_id = $2", 
                amount, target_user_id
            )
            
        await message.answer(f"✅ Баланс пополнен на {amount}₽ пользователю {user['full_name']}")
        
    except (IndexError, ValueError):
        await message.answer("⚠️ Ошибка формата.\nПиши так: `/add_balance ID_ЮЗЕРА СУММА`", parse_mode="Markdown")

# --- БАН ПОЛЬЗОВАТЕЛЯ ---
@router.message(Command("ban"))
async def cmd_ban(message: Message, pool):
    # Тут можно добавить колонку is_banned в таблицу users
    # Пока просто пример
    await message.answer("Функция бана пока не настроена в БД, но хендлер готов.")