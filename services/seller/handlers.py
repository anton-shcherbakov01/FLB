import logging
from datetime import datetime, timedelta
from aiogram import Router, types, F, Bot
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

# Импорты вспомогательных функций из соседних файлов
# Убедись, что файлы keyboards.py и utils.py лежат рядом
from services.seller.keyboards import get_post_buy_kb, get_refund_reasons_kb
from services.seller.utils import mask_text

# Константы (лучше вынести в .env, но для наглядности тут)
LEAD_PRICE = 300.0
REFUND_LIMIT_DAILY = 2
REFUND_TIME_LIMIT_MIN = 15

router = Router()

# --- СТАРТ ---
@router.message(Command("start"))
async def cmd_start(message: Message, pool):
    """Регистрация пользователя"""
    user = message.from_user
    async with pool.acquire() as conn:
        await conn.execute("""
            INSERT INTO users (telegram_id, username, full_name, balance, subscribed_lcds)
            VALUES ($1, $2, $3, 1000.0, '{}') 
            ON CONFLICT (telegram_id) DO NOTHING
        """, user.id, user.username, user.full_name)
    
    await message.answer(
        f"👋 Привет, {user.full_name}!\n"
        f"Ваш баланс: 1000₽ (Бонус).\n\n"
        f"Я буду присылать уведомления, когда соседи в ЖК ищут услуги."
    )

# --- МЕХАНИЗМ ПОКУПКИ ---
@router.callback_query(F.data.startswith("buy_"))
async def buy_lead(callback: CallbackQuery, pool, bot: Bot):
    lead_id = int(callback.data.split("_")[1])
    user_id = callback.from_user.id

    async with pool.acquire() as conn:
        async with conn.transaction():
            # 1. Блокируем строку лида для проверки (чтобы не купили двое одновременно)
            lead = await conn.fetchrow(
                "SELECT status, raw_text, username, message_link FROM leads WHERE id = $1 FOR UPDATE", 
                lead_id
            )
            
            # Проверки
            if not lead:
                await callback.answer("Лид не найден.", show_alert=True)
                return
            if lead['status'] != 'new':
                await callback.answer("Этот заказ уже забрали!", show_alert=True)
                await callback.message.edit_text(f"{callback.message.text}\n\n❌ ПРОДАНО")
                return

            # 2. Проверяем баланс
            user = await conn.fetchrow("SELECT balance FROM users WHERE telegram_id = $1", user_id)
            if user['balance'] < LEAD_PRICE:
                await callback.answer(f"Недостаточно средств. Нужно {LEAD_PRICE}₽", show_alert=True)
                return

            # 3. Списываем деньги и меняем статус
            await conn.execute(
                "UPDATE users SET balance = balance - $1 WHERE telegram_id = $2", 
                LEAD_PRICE, user_id
            )
            await conn.execute(
                "UPDATE leads SET status = 'sold', buyer_id = $1, sold_at = NOW() WHERE id = $2", 
                user_id, lead_id
            )

            # 4. Формируем ответ (открываем контакты)
            full_text = (
                f"✅ **КОНТАКТ ОТКРЫТ**\n"
                f"👤 Клиент: @{lead['username']}\n"
                f"🔗 [Перейти к сообщению]({lead['message_link']})\n\n"
                f"📝 Полный текст:\n{lead['raw_text']}\n\n"
                f"⚠️ *У вас есть {REFUND_TIME_LIMIT_MIN} минут на проверку (возврат).* "
                f"Если клиент не отвечает или это спам — жмите кнопку ниже."
            )
            
            await callback.message.edit_text(
                full_text, 
                parse_mode="Markdown", 
                reply_markup=get_post_buy_kb(lead_id)
            )

# --- МЕХАНИЗМ 2: ПРОВЕРКА ВОЗВРАТА ---
@router.callback_query(F.data.startswith("refund_check_"))
async def check_refund(callback: CallbackQuery, pool):
    lead_id = int(callback.data.split("_")[2])
    user_id = callback.from_user.id
    
    async with pool.acquire() as conn:
        lead = await conn.fetchrow(
            "SELECT sold_at FROM leads WHERE id = $1 AND buyer_id = $2", 
            lead_id, user_id
        )
        
        # 1. Проверка таймера
        if not lead:
            await callback.answer("Ошибка доступа.", show_alert=True)
            return

        time_passed = datetime.now() - lead['sold_at']
        if time_passed > timedelta(minutes=REFUND_TIME_LIMIT_MIN):
            minutes_gone = int(time_passed.total_seconds() / 60)
            await callback.answer(f"⏰ Поздно! Прошло {minutes_gone} мин (Лимит 15 мин).", show_alert=True)
            # Убираем кнопку возврата, оставляем текст
            await callback.message.edit_reply_markup(reply_markup=None)
            return

        # 2. Проверка лимитов на сегодня
        count_today = await conn.fetchval("""
            SELECT COUNT(*) FROM refunds 
            WHERE user_id = $1 AND created_at > CURRENT_DATE
        """, user_id)
        
        if count_today >= REFUND_LIMIT_DAILY:
            await callback.answer("🚫 На сегодня лимит возвратов (2 шт) исчерпан.", show_alert=True)
            return

        # Если все ок, предлагаем выбрать причину
        await callback.message.edit_reply_markup(reply_markup=get_refund_reasons_kb(lead_id))

# --- ВЫПОЛНЕНИЕ ВОЗВРАТА ---
@router.callback_query(F.data.startswith("ref_do_"))
async def execute_refund(callback: CallbackQuery, pool):
    # data format: ref_do_{lead_id}_{reason}
    parts = callback.data.split("_")
    lead_id = int(parts[2])
    reason = parts[3]
    user_id = callback.from_user.id

    async with pool.acquire() as conn:
        async with conn.transaction():
            # Проверяем, не вернули ли уже (race condition check)
            lead = await conn.fetchrow("SELECT status FROM leads WHERE id = $1 FOR UPDATE", lead_id)
            if lead['status'] == 'returned':
                await callback.answer("Уже возвращено.")
                return

            # Возвращаем деньги
            await conn.execute(
                "UPDATE users SET balance = balance + $1 WHERE telegram_id = $2", 
                LEAD_PRICE, user_id
            )
            # Меняем статус лида
            await conn.execute("UPDATE leads SET status = 'returned' WHERE id = $1", lead_id)
            # Записываем лог возврата
            await conn.execute(
                "INSERT INTO refunds (user_id, lead_id, reason, amount) VALUES ($1, $2, $3, $4)",
                user_id, lead_id, reason, LEAD_PRICE
            )

    await callback.message.edit_text(
        f"♻️ **Возврат успешен**\n"
        f"Сумма {LEAD_PRICE}₽ возвращена на баланс.\n"
        f"Причина: {reason}",
        parse_mode="Markdown"
    )
    await callback.answer()

# --- ОТМЕНА ВОЗВРАТА ---
@router.callback_query(F.data.startswith("cancel_ref_"))
async def cancel_refund(callback: CallbackQuery):
    lead_id = int(callback.data.split("_")[2])
    # Возвращаем меню с кнопкой "Лид - мусор" обратно
    await callback.message.edit_reply_markup(reply_markup=get_post_buy_kb(lead_id))