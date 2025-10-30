import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    BOT_TOKEN: str = os.getenv('BOT_TOKEN')
    ADMIN_IDS: list = field(default_factory=lambda: [int(x.strip()) for x in os.getenv('ADMIN_IDS').split(',')])

    # Для Docker используем service name как host
    DATABASE_HOST: str = os.getenv('POSTGRES_HOST', 'localhost')
    DATABASE_PORT: str = os.getenv('POSTGRES_PORT', '5432')
    DATABASE_NAME: str = os.getenv('POSTGRES_DB', 'mydb')
    DATABASE_USER: str = os.getenv('POSTGRES_USER', 'mydb')
    DATABASE_PASSWORD: str = os.getenv('POSTGRES_PASSWORD', 'password')

    @property
    def DATABASE_URL(self) -> str:
        return f"postgresql+asyncpg://{self.DATABASE_USER}:{self.DATABASE_PASSWORD}@{self.DATABASE_HOST}:{self.DATABASE_PORT}/{self.DATABASE_NAME}"


config = Config()



