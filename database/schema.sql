-- Таблица пользователей
CREATE TABLE IF NOT EXISTS users (
    telegram_id BIGINT PRIMARY KEY,
    username VARCHAR(255),
    full_name VARCHAR(255),
    balance DECIMAL(10, 2) DEFAULT 0.00,
    subscribed_lcds TEXT[], -- Подписки на ЖК
    registration_date TIMESTAMP DEFAULT NOW()
);

-- Таблица лидов
CREATE TABLE IF NOT EXISTS leads (
    id SERIAL PRIMARY KEY,
    raw_text TEXT,               -- Полный текст
    user_id BIGINT,              -- ID автора объявления
    username VARCHAR(255),       -- @username автора
    first_name VARCHAR(255),
    lcd_name VARCHAR(255),
    message_link VARCHAR(512),
    
    -- AI поля
    ai_summary VARCHAR(512),
    category VARCHAR(100),
    
    status VARCHAR(20) DEFAULT 'new', -- 'new', 'sold', 'returned'
    buyer_id BIGINT REFERENCES users(telegram_id),
    sold_at TIMESTAMP,           -- Время покупки (для отсчета 15 минут)
    created_at TIMESTAMP DEFAULT NOW()
);

-- Таблица возвратов (Механизм 2)
CREATE TABLE IF NOT EXISTS refunds (
    id SERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(telegram_id),
    lead_id INTEGER REFERENCES leads(id),
    reason VARCHAR(50),          -- 'executor_found', 'spam', 'silent'
    amount DECIMAL(10, 2),       -- Сумма возврата
    created_at TIMESTAMP DEFAULT NOW()
);

-- Индексы
CREATE INDEX idx_leads_status ON leads(status);
CREATE INDEX idx_refunds_user_date ON refunds(user_id, created_at);