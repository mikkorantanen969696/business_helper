import os
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Telegram Bot Configuration
    bot_token: str
    owner_id: int
    
    # Database Configuration (по умолчанию — файл SQLite в ./data/, данные сохраняются между перезапусками)
    database_url: str = "sqlite+aiosqlite:///data/business_helper.db"
    
    # Application Configuration
    debug: str = "true"
    log_level: str = "INFO"
    
    @property
    def is_debug(self) -> bool:
        """Convert debug string to boolean"""
        return self.debug.lower() not in ('false', '0', 'no', 'release', 'prod', 'production')
    
    # TimeWeb Configuration (for production)
    timeweb_db_url: Optional[str] = None
    
    # Timezone
    timezone: str = "Europe/Moscow"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

# Global settings instance
settings = Settings()

def _looks_like_placeholder_db_url(url: str) -> bool:
    """Шаблон из документации (@host:port) ломает парсер порта (int('port'))."""
    u = url.lower()
    return "@host:port" in u or "/database_name" in u


# Database URL selection
def get_database_url() -> str:
    """Get appropriate database URL based on environment"""
    if settings.timeweb_db_url and not _looks_like_placeholder_db_url(settings.timeweb_db_url):
        return settings.timeweb_db_url
    return settings.database_url
