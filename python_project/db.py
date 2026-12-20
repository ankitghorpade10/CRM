```python
import os
import sqlite3
import mysql.connector
from dotenv import load_dotenv

load_dotenv()

# =====================================
# DATABASE CONFIGURATION
# =====================================

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", 3306))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DATABASE = os.getenv(
    "MYSQL_DATABASE",
    "corporate_work_tracker"
)

ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()

USE_SQLITE_FALLBACK = (
    os.getenv(
        "USE_SQLITE_FALLBACK",
        "true" if ENVIRONMENT == "development" else "false"
    ).lower() == "true"
)

DB_TYPE = "mysql"


# =====================================
# DATABASE CONNECTION
# =====================================

def get_connection():

    global DB_TYPE

    try:

        conn = mysql.connector.connect(
            host=MYSQL_HOST,
            port=MYSQL_PORT,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_DATABASE,
            autocommit=True,
            connection_timeout=10
        )

        DB_TYPE = "mysql"

        return conn

    except Exception as e:

        if USE_SQLITE_FALLBACK:

            print("[DB] MySQL unavailable. Using SQLite.")

            DB_TYPE = "sqlite"

            sqlite_path = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "work_tracker.db"
            )

            conn = sqlite3.connect(
                sqlite_path,
                check_same_thread=False
            )

            conn.row_factory = sqlite3.Row

            return conn

        raise RuntimeError(
            f"MySQL connection failed: {e}"
        )


# =====================================
# SELECT MULTIPLE RECORDS
# =====================================

def query_all(sql, params=()):

    conn = get_connection()

    try:

        if DB_TYPE == "mysql":

            cursor = conn.cursor(dictionary=True)

            cursor.execute(sql, params)

            rows = cursor.fetchall()

        else:

            adapted_sql = sql.replace("%s", "?")

            cursor = conn.cursor()

            cursor.execute(adapted_sql, params)

            rows = [
                dict(row)
                for row in cursor.fetchall()
            ]

        return rows

    finally:

        cursor.close()
        conn.close()


# =====================================
# SELECT SINGLE RECORD
# =====================================

def query_one(sql, params=()):

    rows = query_all(sql, params)

    return rows[0] if rows else None


# =====================================
# INSERT / UPDATE / DELETE
# =====================================

def execute_stmt(sql, params=()):

    conn = get_connection()

    try:

        if DB_TYPE == "mysql":

            cursor = conn.cursor()

            cursor.execute(sql, params)

            last_id = cursor.lastrowid

            row_count = cursor.rowcount

        else:

            adapted_sql = sql.replace("%s", "?")

            cursor = conn.cursor()

            cursor.execute(adapted_sql, params)

            conn.commit()

            last_id = cursor.lastrowid

            row_count = cursor.rowcount

        return last_id, row_count

    except Exception:

        if DB_TYPE == "sqlite":
            conn.rollback()

        raise

    finally:

        cursor.close()
        conn.close()


# =====================================
# SQLITE DATABASE SCHEMA
# =====================================

def init_sqlite_schema(conn):

    cursor = conn.cursor()

    cursor.executescript("""

        CREATE TABLE IF NOT EXISTS users (

            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            role TEXT NOT NULL DEFAULT 'employee',
            department TEXT NOT NULL,
            title TEXT NOT NULL,
            avatar TEXT DEFAULT '',
            expected_start_time TEXT DEFAULT '09:00',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP

        );


        CREATE TABLE IF NOT EXISTS attendance_sessions (

            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            login_time TIMESTAMP NOT NULL,
            logout_time TIMESTAMP NULL,
            is_late INTEGER DEFAULT 0,
            late_minutes INTEGER DEFAULT 0,
            total_hours REAL DEFAULT 0.0,
            productive_hours REAL DEFAULT 0.0,
            break_minutes INTEGER DEFAULT 0,
            idle_minutes INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (user_id) REFERENCES users(id)

        );


        CREATE TABLE IF NOT EXISTS breaks (

            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            break_type TEXT NOT NULL DEFAULT 'Coffee Break',
            start_time TIMESTAMP NOT NULL,
            end_time TIMESTAMP NULL,
            duration_minutes INTEGER DEFAULT 0,

            FOREIGN KEY (session_id)
            REFERENCES attendance_sessions(id)

        );


        CREATE TABLE IF NOT EXISTS tasks (

            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT,
            assigned_to TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'Medium',
            status TEXT NOT NULL DEFAULT 'To Do',
            deadline TIMESTAMP NOT NULL,
            progress INTEGER NOT NULL DEFAULT 0,
            estimated_hours REAL DEFAULT 4.0,
            actual_hours_spent REAL DEFAULT 0.0,
            blocked_reason TEXT NULL,
            completed_at TIMESTAMP NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (assigned_to)
            REFERENCES users(id)

        );


        CREATE TABLE IF NOT EXISTS task_events (

            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            event TEXT NOT NULL,
            note TEXT NULL,
            timestamp TIMESTAMP NOT NULL

        );


        CREATE TABLE IF NOT EXISTS activity_pings (

            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            timestamp TIMESTAMP NOT NULL,
            task_in_progress_id TEXT NULL

        );

    """)

    conn.commit()

    cursor.close()


# =====================================
# DATABASE INITIALIZATION
# =====================================

try:

    conn = get_connection()

    if DB_TYPE == "sqlite":

        init_sqlite_schema(conn)

    conn.close()

    print(f"[DB] Connected successfully: {DB_TYPE}")

except Exception as e:

    print(f"[DB ERROR] {e}")

    if ENVIRONMENT == "production":

        raise
```
