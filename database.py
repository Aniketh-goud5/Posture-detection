import sqlite3
from datetime import datetime
from typing import List, Optional, Tuple

DB_PATH = "posture.db"


def get_connection():
    return sqlite3.connect(DB_PATH)


# user management

def signup(username: str, password: str) -> bool:
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, password))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def login(username: str, password: str) -> bool:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM users WHERE username=? AND password=?", (username, password))
    found = cur.fetchone() is not None
    conn.close()
    return found


def user_exists(username: str) -> bool:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM users WHERE username=? LIMIT 1", (username,))
    found = cur.fetchone() is not None
    conn.close()
    return found


# posture exercises

def get_exercises(issue_name: str) -> List[Tuple[str, str, str]]:
    conn = get_connection()
    cur = conn.cursor()
    # GROUP BY de-duplicates rows if init_db.py has been run multiple times.
    cur.execute(
        """
        SELECT name, description, gif
        FROM exercises
        WHERE issue=?
        GROUP BY name
        ORDER BY name
        """,
        (issue_name,)
    )
    results = cur.fetchall()
    conn.close()
    return results


def get_all_exercises() -> List[Tuple[str, str, str, str]]:
    """Return a de-duplicated exercise catalog as (issue, name, description, gif)."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT e.issue, e.name, e.description, e.gif
        FROM exercises e
        INNER JOIN (
            SELECT MIN(id) AS keep_id
            FROM exercises
            GROUP BY issue, name
        ) d ON d.keep_id = e.id
        ORDER BY e.issue, e.name
        """
    )
    data = cur.fetchall()
    conn.close()
    return data


# history

def save_score(username: str, score: int) -> None:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT INTO history (username, score) VALUES (?, ?)", (username, score))
    conn.commit()
    conn.close()


def get_history(username: str) -> List[Tuple[int, str]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT score, date FROM history WHERE username=? ORDER BY date DESC",
        (username,)
    )
    data = cur.fetchall()
    conn.close()
    return data


# exercise tracking

def log_exercise(username: str, exercise_name: str, completed_at: Optional[datetime] = None) -> bool:
    """Mark an exercise as completed; prevent duplicate logs for the same exercise on the same day."""
    conn = get_connection()
    cur = conn.cursor()
    ts = completed_at or datetime.now()
    date_str = ts.strftime("%Y-%m-%d %H:%M:%S")
    day_str = ts.strftime("%Y-%m-%d")

    cur.execute(
        """
        SELECT 1
        FROM exercise_completions
        WHERE username=? AND exercise_name=? AND date(date)=?
        LIMIT 1
        """,
        (username, exercise_name, day_str)
    )
    if cur.fetchone():
        conn.close()
        return False

    cur.execute(
        "INSERT INTO exercise_completions (username, exercise_name, date) VALUES (?, ?, ?)",
        (username, exercise_name, date_str)
    )
    conn.commit()
    conn.close()
    return True


def get_completed_exercises(username: str) -> List[Tuple[str, str]]:
    """Get all completed exercises with dates."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT exercise_name, date FROM exercise_completions WHERE username=? ORDER BY date DESC",
        (username,)
    )
    data = cur.fetchall()
    conn.close()
    return data
