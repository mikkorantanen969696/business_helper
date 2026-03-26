import os
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Telegram Bot Configuration
    bot_token: str
    owner_id: int
    
    # Database Configuration
    database_url: str = "postgresql+asyncpg://username:password@localhost:5432/business_helper"
    
    # Application Configuration
    debug: bool = True
    log_level: str = "INFO"
    
    # TimeWeb Configuration (for production)
    timeweb_db_url: Optional[str] = None
    
    # Timezone
    timezone: str = "Europe/Moscow"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

# Global settings instance
settings = Settings()

# Database URL selection
def get_database_url() -> str:
    """Get appropriate database URL based on environment"""
    if settings.timeweb_db_url:
        return settings.timeweb_db_url
    return settings.database_url
