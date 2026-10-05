#!/usr/bin/env python3
"""
Database Initialization Script
Sets up PostgreSQL database, creates tables, and initializes data
Run this once before starting the application

Usage:
    python -m backend.setup_layer.init_database
    python -m backend.setup_layer.init_database --drop-existing  (to reset database)
"""

import os
import sys
import argparse
import psycopg2
import logging
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def read_sql_file(filepath: str) -> str:
    """Read SQL file content"""
    with open(filepath, 'r') as f:
        return f.read()


def connect_to_database(host: str, port: int, user: str, password: str) -> psycopg2.extensions.connection:
    """Connect to PostgreSQL server (default postgres database)"""
    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database="postgres"
        )
        logger.info(f"âœ… Connected to PostgreSQL server at {host}:{port}")
        return conn
    except Exception as e:
        logger.error(f"âŒ Failed to connect to PostgreSQL: {e}")
        raise


def create_database(conn, db_name: str):
    """Create database if it doesn't exist"""
    try:
        cursor = conn.cursor()
        
        # Check if database exists
        cursor.execute(f"SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
        exists = cursor.fetchone()
        
        if not exists:
            cursor.execute(f"CREATE DATABASE {db_name}")
            logger.info(f"âœ… Created database: {db_name}")
        else:
            logger.info(f"âœ… Database already exists: {db_name}")
        
        cursor.close()
        conn.commit()
    except Exception as e:
        logger.error(f"âŒ Failed to create database: {e}")
        raise


def create_extensions(conn):
    """Create required PostgreSQL extensions"""
    try:
        cursor = conn.cursor()
        
        extensions = [
            "uuid-ossp",      # For UUID generation
            "pg_trgm",        # For text search
            "citext",         # For case-insensitive text
        ]
        
        for ext in extensions:
            try:
                # Quote extension names to handle hyphens (e.g., uuid-ossp)
                cursor.execute(f'CREATE EXTENSION IF NOT EXISTS "{ext}"')
                logger.info(f"âœ… Extension created/exists: {ext}")
            except psycopg2.errors.DuplicateObject:
                logger.info(f"âœ… Extension already exists: {ext}")
        
        cursor.close()
        conn.commit()
    except Exception as e:
        logger.error(f"âŒ Failed to create extensions: {e}")
        raise


def init_schema(conn, schema_file: str):
    """Initialize database schema"""
    try:
        cursor = conn.cursor()
        
        # Read schema file
        with open(schema_file, 'r') as f:
            schema_sql = f.read()
        
        # Execute schema
        cursor.execute(schema_sql)
        logger.info(f"âœ… Schema initialized from {schema_file}")
        
        cursor.close()
        conn.commit()
    except Exception as e:
        logger.error(f"âŒ Failed to initialize schema: {e}")
        raise


def seed_data(conn):
    """Insert initial data"""
    try:
        cursor = conn.cursor()
        
        # Create default user quota
        cursor.execute("""
            INSERT INTO storage_quota (user_id, quota_bytes, used_bytes, file_count)
            VALUES ('default_user', 10737418240, 0, 0)
            ON CONFLICT (user_id) DO NOTHING
        """)
        
        logger.info(f"âœ… Initial data seeded")
        
        cursor.close()
        conn.commit()
    except Exception as e:
        logger.error(f"âŒ Failed to seed data: {e}")
        # Non-fatal error
        pass


def drop_database(conn, db_name: str):
    """Drop database (WARNING: destructive!)"""
    try:
        cursor = conn.cursor()
        
        # Terminate connections to database
        cursor.execute(f"""
            SELECT pg_terminate_backend(pg_stat_activity.pid)
            FROM pg_stat_activity
            WHERE pg_stat_activity.datname = %s
            AND pid <> pg_backend_pid()
        """, (db_name,))
        
        # Drop database
        cursor.execute(f"DROP DATABASE IF EXISTS {db_name}")
        logger.info(f"âœ… Database dropped: {db_name}")
        
        cursor.close()
        conn.commit()
    except Exception as e:
        logger.error(f"âŒ Failed to drop database: {e}")
        raise


def main():
    """Main function"""
    parser = argparse.ArgumentParser(description="Initialize Daniel AI database")
    parser.add_argument("--drop-existing", action="store_true", help="Drop existing database first")
    parser.add_argument("--host", default=os.getenv("DB_HOST", "localhost"), help="Database host")
    parser.add_argument("--port", type=int, default=int(os.getenv("DB_PORT", "5432")), help="Database port")
    parser.add_argument("--user", default=os.getenv("DB_USER", "postgres"), help="Database user")
    parser.add_argument("--password", default=os.getenv("DB_PASSWORD", "postgres"), help="Database password")
    parser.add_argument("--db-name", default=os.getenv("DB_NAME", "daniel_ai"), help="Database name")
    
    args = parser.parse_args()
    
    logger.info("="*70)
    logger.info("ðŸ—„ï¸  Daniel AI Database Initialization")
    logger.info("="*70)
    
    try:
        # Connect to PostgreSQL
        conn = connect_to_database(args.host, args.port, args.user, args.password)
        
        # Drop existing database if requested
        if args.drop_existing:
            logger.warning("âš ï¸  Dropping existing database...")
            drop_database(conn, args.db_name)
            conn.close()
            # Reconnect
            conn = connect_to_database(args.host, args.port, args.user, args.password)
        
        # Create database
        create_database(conn, args.db_name)
        conn.close()
        
        # Connect to new database
        logger.info(f"Connecting to database: {args.db_name}")
        conn = psycopg2.connect(
            host=args.host,
            port=args.port,
            database=args.db_name,
            user=args.user,
            password=args.password
        )
        
        # Create extensions
        create_extensions(conn)
        
        # Initialize schema
        repo_root = Path(__file__).resolve().parents[2]
        schema_file = repo_root / "brain" / "file_data_layer" / "database_schema.sql"
        init_schema(conn, str(schema_file))
        
        # Seed initial data
        seed_data(conn)
        
        # Close connection
        conn.close()
        
        logger.info("="*70)
        logger.info("âœ… Database initialization complete!")
        logger.info("="*70)
        logger.info("")
        logger.info("Next steps:")
        logger.info("1. Set up environment variables:")
        logger.info("   export DB_HOST=localhost")
        logger.info("   export DB_PORT=5432")
        logger.info("   export DB_NAME=daniel_ai")
        logger.info("   export DB_USER=daniel_user")
        logger.info("   export DB_PASSWORD=your_secure_password")
        logger.info("")
        logger.info("2. Configure storage service:")
        logger.info("   export STORAGE_SERVICE=s3")
        logger.info("   export AWS_S3_BUCKET=daniel-ai-files")
        logger.info("   export AWS_REGION=us-east-1")
        logger.info("   export AWS_ACCESS_KEY_ID=your_key")
        logger.info("   export AWS_SECRET_ACCESS_KEY=your_secret")
        logger.info("")
        logger.info("3. Install required packages:")
        logger.info("   pip install psycopg2-binary boto3")
        logger.info("")
        logger.info("4. Start the application:")
        logger.info("   python -m backend.runtime_layer.api_server")
        logger.info("")
        
        return 0
    
    except Exception as e:
        logger.error(f"âŒ Database initialization failed: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
