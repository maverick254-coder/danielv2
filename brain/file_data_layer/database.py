# brain/database.py
"""
PostgreSQL Database Connection Manager
Handles all database operations for file storage system
"""

import os
import psycopg2
from psycopg2.pool import SimpleConnectionPool
from psycopg2.extras import RealDictCursor
import logging
from contextlib import contextmanager
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)

class DatabaseManager:
    """Manages PostgreSQL connection pool and database operations"""
    
    def __init__(
        self,
        host: str = os.getenv("DB_HOST", "localhost"),
        port: int = int(os.getenv("DB_PORT", "5432")),
        database: str = os.getenv("DB_NAME", "daniel_ai"),
        user: str = os.getenv("DB_USER", "daniel_user"),
        password: str = os.getenv("DB_PASSWORD", "secure_password"),
        min_connections: int = 2,
        max_connections: int = 10
    ):
        """
        Initialize database connection pool
        
        Args:
            host: Database host
            port: Database port
            database: Database name
            user: Database user
            password: Database password
            min_connections: Minimum pool connections
            max_connections: Maximum pool connections
        """
        self.host = host
        self.port = port
        self.database = database
        self.user = user
        self.password = password
        
        try:
            self.pool = SimpleConnectionPool(
                min_connections,
                max_connections,
                host=host,
                port=port,
                database=database,
                user=user,
                password=password
            )
            logger.info(f"✅ Database connection pool created (min={min_connections}, max={max_connections})")
        except psycopg2.DatabaseError as e:
            logger.error(f"❌ Failed to create connection pool: {e}")
            self.pool = None
    
    @contextmanager
    def get_connection(self):
        """Context manager for database connections"""
        conn = None
        try:
            if not self.pool:
                raise Exception("Connection pool not initialized")
            
            conn = self.pool.getconn()
            yield conn
            conn.commit()
        except psycopg2.DatabaseError as e:
            if conn:
                conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            if conn:
                self.pool.putconn(conn)
    
    @contextmanager
    def get_cursor(self, cursor_factory=RealDictCursor):
        """Context manager for database cursor"""
        with self.get_connection() as conn:
            cursor = conn.cursor(cursor_factory=cursor_factory)
            try:
                yield cursor
                conn.commit()
            except Exception as e:
                conn.rollback()
                logger.error(f"Cursor error: {e}")
                raise
            finally:
                cursor.close()
    
    def execute_query(self, query: str, params: tuple = None) -> List[Dict]:
        """Execute SELECT query and return results"""
        with self.get_cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.fetchall()
    
    def execute_update(self, query: str, params: tuple = None) -> int:
        """Execute INSERT/UPDATE/DELETE query and return affected rows"""
        with self.get_cursor() as cursor:
            cursor.execute(query, params or ())
            return cursor.rowcount
    
    def execute_single(self, query: str, params: tuple = None) -> Optional[Dict]:
        """Execute query and return single result"""
        results = self.execute_query(query, params)
        return results[0] if results else None
    
    def close(self):
        """Close all connections in pool"""
        if self.pool:
            self.pool.closeall()
            logger.info("✅ Database connection pool closed")
    
    def health_check(self) -> bool:
        """Check database connection health"""
        try:
            result = self.execute_single("SELECT 1")
            return result is not None
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False


# Global database manager instance
_db_manager = None

def init_database_manager(
    host: str = None,
    port: int = None,
    database: str = None,
    user: str = None,
    password: str = None,
    **kwargs
) -> DatabaseManager:
    """Initialize global database manager"""
    global _db_manager
    
    params = {
        'host': host or os.getenv("DB_HOST", "localhost"),
        'port': port or int(os.getenv("DB_PORT", "5432")),
        'database': database or os.getenv("DB_NAME", "daniel_ai"),
        'user': user or os.getenv("DB_USER", "daniel_user"),
        'password': password or os.getenv("DB_PASSWORD", "secure_password"),
    }
    params.update(kwargs)
    
    _db_manager = DatabaseManager(**params)
    return _db_manager

def get_database_manager() -> DatabaseManager:
    """Get global database manager instance"""
    global _db_manager
    if _db_manager is None:
        _db_manager = init_database_manager()
    return _db_manager
