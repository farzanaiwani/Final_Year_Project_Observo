"""
Database Migration Runner
Applies all SQL migration files in the migrations directory
"""
import asyncpg
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME")

DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"


async def run_migrations():
    """
    Run all SQL migration files in order
    """
    print("=" * 60)
    print("Database Migration Runner")
    print("=" * 60)
    
    # Connect to database
    try:
        conn = await asyncpg.connect(DATABASE_URL)
        print(f"✓ Connected to database: {DB_NAME}")
    except Exception as e:
        print(f"✗ Failed to connect to database: {e}")
        return
    
    # Get all .sql files in migrations directory
    migrations_dir = Path(__file__).parent
    sql_files = sorted(migrations_dir.glob("*.sql"))
    
    if not sql_files:
        print("\nNo migration files found.")
        await conn.close()
        return
    
    print(f"\nFound {len(sql_files)} migration file(s):")
    for sql_file in sql_files:
        print(f"  - {sql_file.name}")
    
    print("\n" + "=" * 60)
    print("Applying Migrations...")
    print("=" * 60)
    
    # Run each migration
    for sql_file in sql_files:
        try:
            print(f"\n[Running] {sql_file.name}...")
            
            # Read SQL file
            with open(sql_file, 'r', encoding='utf-8') as f:
                sql_content = f.read()
            
            # Execute migration
            await conn.execute(sql_content)
            print(f"✓ Successfully applied: {sql_file.name}")
            
        except Exception as e:
            print(f"✗ Failed to apply {sql_file.name}: {e}")
            # Continue with other migrations
    
    # Close connection
    await conn.close()
    
    print("\n" + "=" * 60)
    print("Migration Complete")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(run_migrations())

