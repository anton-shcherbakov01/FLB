import re

def mask_text(text: str) -> str:
    """Скрывает контакты для предпросмотра (Механизм Прозрачности)"""
    text = re.sub(r'@\w+', '********', text)
    text = re.sub(r'(\+7|8|7)[\s-]?\(?\d{3}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}', '[ТЕЛЕФОН СКРЫТ]', text)
    text = re.sub(r'http[s]?://\S+', '[ССЫЛКА СКРЫТА]', text)
    return text