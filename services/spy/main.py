import os
import json
import asyncio
import redis.asyncio as redis
from telethon import TelegramClient, events
from dotenv import load_dotenv

load_dotenv()
API_ID = os.getenv("API_ID")
API_HASH = os.getenv("API_HASH")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost")

# Фильтр мусора на входе
STOP_WORDS = ["продам", "сдам", "куплю", "найдена", "потерял", "отдам", "снимаю"]

client = TelegramClient('spy_session', API_ID, API_HASH)
redis_client = redis.from_url(REDIS_URL)

async def main():
    print("Service A (Spy) запущен...")
    await client.start()
    
    @client.on(events.NewMessage())
    async def handler(event):
        if event.is_bot or event.sender_id == (await client.get_me()).id:
            return

        text = event.message.message
        if not text:
            return
            
        # Грубый фильтр
        if any(word in text.lower() for word in STOP_WORDS):
            return 

        chat = await event.get_chat()
        sender = await event.get_sender()
        
        # Если нет юзернейма, бот не сможет продать контакт (хотя можно продавать ID)
        # В ТЗ: скрываем юзернейм/телефон. Значит юзернейм должен быть.
        username = getattr(sender, 'username', None)
        
        msg_link = f"https://t.me/{chat.username}/{event.id}" if getattr(chat, 'username', None) else ""
        
        payload = {
            "text": text,
            "user_id": sender.id,
            "username": username, # Может быть None, тогда Brain отфильтрует
            "first_name": getattr(sender, 'first_name', 'Неизвестный'),
            "lcd_name": chat.title, 
            "message_link": msg_link,
            "timestamp": event.date.isoformat()
        }

        await redis_client.rpush("raw_messages_queue", json.dumps(payload))
        print(f"[SPY] Сообщение из {chat.title} перехвачено.")

    await client.run_until_disconnected()

if __name__ == '__main__':
    asyncio.run(main())