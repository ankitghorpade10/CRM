import os
import sqlite3
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", 3306))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "corporate_work_tracker")
USE_SQLITE_FALLBACK = os.getenv("USE_SQLITE_FALLBACK", "true").lower() == "true"

DB_TYPE = "mysql"
mysql_conn = None


def get_connection():
    """Returns an active MySQL or fallback SQLite database connection."""
    global DB_TYPE
    try:
        import mysql.connector

        conn = mysql.connector.connect(
            host=MYSQL_HOST,
            port=MYSQL_PORT,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_DATABASE,
            autocommit=True,
        )
        DB_TYPE = "mysql"
        return conn
    except Exception as e:
        if USE_SQLITE_FALLBACK:
            DB_TYPE = "sqlite"
            sqlite_path = os.path.join(os.path.dirname(__file__), "work_tracker.db")
            conn = sqlite3.connect(sqlite_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            return conn
        else:
            raise RuntimeError(
                f"Failed to connect to MySQL database at {MYSQL_HOST}:{MYSQL_PORT}: {e}"
            )


def query_all(sql, params=()):
    """Execute SELECT query and return array of dictionaries."""
    conn = get_connection()
    try:
        if DB_TYPE == "mysql":
            cursor = conn.cursor(dictionary=True)
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            cursor.close()
            conn.close()
            return rows
        else:
            # SQLite adaptation: replace %s with ?
            adapted_sql = sql.replace("%s", "?")
            cursor = conn.cursor()
            cursor.execute(adapted_sql, params)
            rows = [dict(row) for row in cursor.fetchall()]
            cursor.close()
            conn.close()
            return rows
    except Exception as err:
        conn.close()
        raise err


def query_one(sql, params=()):
    """Execute SELECT query and return single dictionary row or None."""
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute_stmt(sql, params=()):
    """Execute INSERT/UPDATE/DELETE query and return affected rows / lastrowid."""
    conn = get_connection()
    try:
        if DB_TYPE == "mysql":
            cursor = conn.cursor()
            cursor.execute(sql, params)
            last_id = cursor.lastrowid
            row_count = cursor.rowcount
            cursor.close()
            conn.close()
            return last_id, row_count
        else:
            adapted_sql = sql.replace("%s", "?")
            cursor = conn.cursor()
            cursor.execute(adapted_sql, params)
            conn.commit()
            last_id = cursor.lastrowid
            row_count = cursor.rowcount
            cursor.close()
            conn.close()
            return last_id, row_count
    except Exception as err:
        conn.close()
        raise err


def init_sqlite_schema(conn):
    """Initializes tables and seeds for SQLite fallback."""
    cursor = conn.cursor()
    cursor.executescript(
        """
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
            FOREIGN KEY (session_id) REFERENCES attendance_sessions(id)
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
            FOREIGN KEY (assigned_to) REFERENCES users(id)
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
    """
    )

    # Check if seeded
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        cursor.executescript(
            """
            INSERT INTO users (id, name, email, role, department, title, avatar, expected_start_time) VALUES
            ('usr-1', 'Sarah Jenkins', 'sarah.jenkins@acme.corp', 'manager', 'Engineering', 'VP of Engineering', 'https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=150', '09:00'),
            ('usr-2', 'Priya Sharma', 'priya.sharma@acme.corp', 'employee', 'Core Platform', 'Senior Backend Engineer', 'https://images.unsplash.com/photo-1580489944761-15a19d654956?w=150', '09:00'),
            ('usr-3', 'Alex Rivera', 'alex.rivera@acme.corp', 'employee', 'Core Platform', 'Lead Frontend Developer', 'https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150', '09:00'),
            ('usr-4', 'David Kim', 'david.kim@acme.corp', 'employee', 'DevOps & Infrastructure', 'Cloud DevOps Specialist', 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=150', '09:00'),
            ('usr-5', 'Elena Chen', 'elena.chen@acme.corp', 'employee', 'Quality Assurance', 'Senior QA Automation Engineer', 'https://images.unsplash.com/photo-1544005313-94ddf0286df2?w=150', '09:00'),
            ('usr-6', 'Marcus Vance', 'marcus.vance@acme.corp', 'employee', 'Product & Design', 'UI/UX Product Designer', 'https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=150', '09:30');

            INSERT INTO attendance_sessions (id, user_id, login_time, is_late, late_minutes, total_hours, productive_hours, break_minutes) VALUES
            ('ses-1', 'usr-1', datetime('now', '-4 hours'), 0, 0, 4.0, 3.5, 0),
            ('ses-2', 'usr-2', datetime('now', '-4 hours'), 0, 0, 4.0, 3.5, 15),
            ('ses-3', 'usr-3', datetime('now', '-3 hours'), 1, 25, 3.0, 2.0, 30),
            ('ses-4', 'usr-4', datetime('now', '-3 hours'), 1, 5, 3.0, 1.5, 0),
            ('ses-5', 'usr-5', datetime('now', '-4 hours'), 0, 0, 4.0, 4.0, 0);

            INSERT INTO breaks (id, session_id, break_type, start_time, end_time, duration_minutes) VALUES
            ('brk-1', 'ses-2', 'Coffee Break', datetime('now', '-2 hours'), datetime('now', '-105 minutes'), 15),
            ('brk-2', 'ses-3', 'Lunch', datetime('now', '-30 minutes'), NULL, 0);

            INSERT INTO tasks (id, title, description, assigned_to, priority, status, deadline, progress, estimated_hours, actual_hours_spent, blocked_reason) VALUES
            ('tsk-101', 'Migrate OAuth token service to Redis cluster', 'Ensure token renewal is resilient to regional failover with zero downtime during key rotation.', 'usr-2', 'Critical', 'In Progress', datetime('now', '+8 hours'), 65, 6.0, 3.5, NULL),
            ('tsk-102', 'Design system tokens update for high contrast accessibility', 'Update CSS variables and accessible color contrasts across all input components.', 'usr-3', 'Medium', 'In Progress', datetime('now', '+7 hours'), 40, 4.0, 2.0, NULL),
            ('tsk-103', 'Kubernetes ingress timeout resolution on staging gateway', 'Resolve 504 Gateway Timeout during batch export jobs by increasing proxy buffering limits.', 'usr-4', 'High', 'Blocked', datetime('now', '+4 hours'), 25, 3.0, 1.5, 'Awaiting AWS IAM security group approval from corporate security ops.'),
            ('tsk-104', 'E2E Cypress test suite for multi-factor login flow', 'Automate biometric and TOTP verification test flows across Chrome and Safari.', 'usr-5', 'Medium', 'Done', datetime('now', '+24 hours'), 100, 5.0, 4.2, NULL),
            ('tsk-105', 'Mobile app navigation overhaul wireframes', 'Create high-fidelity interactive Figma wireframes for the bottom navigation and quick-action drawer.', 'usr-6', 'Low', 'To Do', datetime('now', '+48 hours'), 0, 8.0, 0.0, NULL);

            INSERT INTO task_events (id, task_id, user_id, event, note, timestamp) VALUES
            ('evt-1', 'tsk-104', 'usr-5', 'started', 'Started Cypress test setup and fixture mocking', datetime('now', '-3 hours')),
            ('evt-2', 'tsk-101', 'usr-2', 'started', 'Initial scaffolding for Redis connection pooling', datetime('now', '-3 hours')),
            ('evt-3', 'tsk-103', 'usr-4', 'blocked', 'Blocked: IAM role permissions denied for gateway cluster config', datetime('now', '-2 hours')),
            ('evt-4', 'tsk-104', 'usr-5', 'done', 'All 18 test specs passing in CI/CD pipeline', datetime('now', '-1 hour'));

            INSERT INTO activity_pings (user_id, timestamp, task_in_progress_id) VALUES
            ('usr-1', datetime('now', '-30 seconds'), NULL),
            ('usr-2', datetime('now', '-45 seconds'), 'tsk-101'),
            ('usr-3', datetime('now', '-80 seconds'), 'tsk-102'),
            ('usr-4', datetime('now', '-15 minutes'), 'tsk-103'),
            ('usr-5', datetime('now', '-20 seconds'), NULL);
        """
        )
        conn.commit()
    cursor.close()


# Check and initialize on load if using sqlite
try:
    conn = get_connection()
    if DB_TYPE == "sqlite":
        init_sqlite_schema(conn)
    conn.close()
except Exception as e:
    print(f"[DB Notice] {e}")
