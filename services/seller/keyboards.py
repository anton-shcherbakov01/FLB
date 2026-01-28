from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

def get_buy_kb(lead_id, price):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🔓 Купить контакт за {int(price)}₽", callback_data=f"buy_{lead_id}")]
    ])

def get_post_buy_kb(lead_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 Лид — мусор (Возврат)", callback_data=f"refund_check_{lead_id}")]
    ])

def get_refund_reasons_kb(lead_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Уже нашел исполнителя", callback_data=f"ref_do_{lead_id}_found")],
        [InlineKeyboardButton(text="Это реклама / Спам", callback_data=f"ref_do_{lead_id}_spam")],
        [InlineKeyboardButton(text="Не отвечает", callback_data=f"ref_do_{lead_id}_silent")],
        [InlineKeyboardButton(text="🔙 Отмена", callback_data=f"cancel_ref_{lead_id}")]
    ])