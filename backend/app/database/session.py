import logging
from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.engine import Engine
from app.core.config import settings

logger = logging.getLogger("uvicorn.error")

Base = declarative_base()

def get_engine():
    """
    Intelligent multi-dialect database engine:
    1. Checks for Supabase / PostgreSQL (DATABASE_URL or SUPABASE_DB_URL)
    2. Checks for MySQL if selected_dialect == "mysql"
    3. Seamlessly falls back to SQLite if remote databases are offline
    """
    selected_dialect = settings.DB_DIALECT.lower()
    postgres_url = settings.POSTGRES_URL

    # 1. Supabase / PostgreSQL Connection
    if selected_dialect in ("postgres", "postgresql", "supabase") or bool(postgres_url):
        try:
            logger.info("[DATABASE] Attempting connection to Supabase / PostgreSQL...")
            pg_engine = create_engine(
                postgres_url,
                pool_pre_ping=True,
                pool_recycle=300,
                connect_args={"connect_timeout": 5},
            )
            with pg_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("[DATABASE] Successfully connected to Supabase / PostgreSQL database!")
            return pg_engine, "postgresql"
        except Exception as e:
            logger.warning(
                f"[DATABASE NOTICE] Supabase/PostgreSQL connection failed ({str(e)}). "
                f"Falling back to SQLite database ({settings.SQLITE_DB_PATH})."
            )

    # 2. MySQL Connection
    if selected_dialect == "mysql":
        try:
            logger.info(f"Attempting connection to MySQL: {settings.MYSQL_HOST}:{settings.MYSQL_PORT}/{settings.MYSQL_DATABASE}")
            mysql_engine = create_engine(
                settings.MYSQL_URL,
                pool_pre_ping=True,
                pool_recycle=3600,
                pool_size=10,
                max_overflow=20
            )
            # Test connection
            with mysql_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("[DATABASE] Successfully connected to MySQL database (ai_valet_db)!")
            return mysql_engine, "mysql"
        except Exception as e:
            logger.warning(
                f"[DATABASE NOTICE] MySQL connection failed ({str(e)}). "
                f"Activating automated SQLite fallback storage ({settings.SQLITE_DB_PATH}) for seamless execution."
            )
    
    # SQLite Fallback Engine
    logger.info(f"[DATABASE] Using SQLite database: {settings.SQLITE_DB_PATH}")
    sqlite_engine = create_engine(
        settings.SQLITE_URL,
        connect_args={"check_same_thread": False}
    )
    
    # Enable SQLite Foreign Keys
    @event.listens_for(sqlite_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return sqlite_engine, "sqlite"

engine, ACTIVE_DIALECT = get_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    """Dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
