import asyncio
import sys
import os
from urllib.parse import urlparse

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from models import Base
from config import config


def parse_database_url(url):
    """Parse database URL and return components"""
    parsed = urlparse(url)
    db_name = parsed.path[1:]
    return db_name


async def create_database_and_tables():
    """Create database and tables"""
    db_name = parse_database_url(config.DATABASE_URL)

    print(f"Creating database '{db_name}'...")

    # Use same user for database creation
    # Connect to standard postgres database
    temp_url = config.DATABASE_URL.replace(db_name, 'postgres')
    temp_engine = create_async_engine(temp_url, echo=True)

    try:
        async with temp_engine.connect() as conn:
            await conn.execute(text("COMMIT"))
            try:
                await conn.execute(text(f"CREATE DATABASE {db_name}"))
                print(f"Database '{db_name}' created")
            except Exception as e:
                print(f"Database already exists: {e}")
            await conn.commit()
    except Exception as e:
        print(f"Error creating database: {e}")
        print("Trying to create only tables...")
        await create_tables_only()
        return
    finally:
        await temp_engine.dispose()

    # Create tables in target database
    await create_tables_only()


async def create_tables_only():
    """Create only tables (if database exists)"""
    engine = create_async_engine(config.DATABASE_URL, echo=True)

    try:
        async with engine.begin() as conn:
            print("Creating tables...")
            await conn.run_sync(Base.metadata.create_all)
            print("Tables created successfully!")
    except Exception as e:
        print(f"Error creating tables: {e}")
    finally:
        await engine.dispose()


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument('--tables-only', action='store_true',
                        help='Create only tables (database must exist)')

    args = parser.parse_args()

    if args.tables_only:
        asyncio.run(create_tables_only())
    else:
        asyncio.run(create_database_and_tables())