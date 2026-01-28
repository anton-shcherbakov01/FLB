import os
import json
import asyncio
import asyncpg
import redis.asyncio as redis
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
DATABASE_URL = os.getenv("DATABASE_URL")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost")

aclient = AsyncOpenAI(api_key=OPENAI_API_KEY)
redis_client = redis.from_url(REDIS_URL)

SYSTEM_PROMPT = """
Ты — диспетчер строительных заказов. Твоя задача — найти запрос на услуги.
Категории: "Ремонт", "Электрика", "Сантехника", "Мебель", "Клининг".
Если сообщение — это просьба посоветовать мастера или поиск исполнителя, верни JSON:
{"is_lead": true, "category": "...", "summary": "краткая суть (напр: нужно положить плитку 20м2)"}
Если это реклама, продажа вещей, вопросы 'где купить' или флуд — верни {"is_lead": false}.
"""

async def process_message(pool, msg_data):
    if not msg_data['username']:
        return # Без контакта не продать

    text = msg_data['text']
    user_id = msg_data['user_id']
    
    # Дедупликация (1 лид от юзера в 24 часа)
    cache_key = f"last_lead:{user_id}"
    if await redis_client.get(cache_key):
        return

    try:
        response = await aclient.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text}
            ],
            response_format={"type": "json_object"}
        )
        result = json.loads(response.choices[0].message.content)
    except Exception as e:
        print(f"[ERROR] AI: {e}")
        return

    if result.get("is_lead"):
        print(f"[BRAIN] Лид: {result['summary']}")
        
        async with pool.acquire() as conn:
            row = await conn.fetchrow("""
                INSERT INTO leads (raw_text, user_id, username, first_name, lcd_name, message_link, ai_summary, category)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                RETURNING id
            """, text, user_id, msg_data['username'], msg_data['first_name'], 
               msg_data['lcd_name'], msg_data['message_link'], 
               result['summary'], result['category'])
            
            # Ставим блок на юзера
            await redis_client.setex(cache_key, 86400, "1")
            
            # Уведомляем продавца
            notification = {
                "lead_id": row['id'],
                "lcd_name": msg_data['lcd_name'],
                "category": result['category'],
                "summary": result['summary'],
                "raw_text": text # Передаем полный текст для прозрачности
            }
            await redis_client.rpush("notifications_queue", json.dumps(notification))

async def main():
    print("Service B (Brain) запущен...")
    pool = await asyncpg.create_pool(DATABASE_URL)
    
    while True:
        item = await redis_client.blpop("raw_messages_queue", timeout=0)
        if item:
            msg_data = json.loads(item[1])
            asyncio.create_task(process_message(pool, msg_data))

if __name__ == '__main__':
    asyncio.run(main())