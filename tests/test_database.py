import os
import sqlite3
from database import get_connection, signup, login, save_score, get_history


def setup_test_db(tmp_path, monkeypatch):
    # create temporary database file
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("CREATE TABLE users (username TEXT PRIMARY KEY, password TEXT)")
    cur.execute("CREATE TABLE history (username TEXT, score INTEGER, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    conn.close()
    # monkeypatch the DB_PATH variable
    import database
    monkeypatch.setattr(database, "DB_PATH", str(db_path))
    return str(db_path)


def test_signup_and_login(tmp_path, monkeypatch):
    setup_test_db(tmp_path, monkeypatch)
    assert signup("alice", "pass")
    assert not signup("alice", "pass2")  # duplicate
    assert login("alice", "pass")
    assert not login("bob", "pass")


def test_history(tmp_path, monkeypatch):
    setup_test_db(tmp_path, monkeypatch)
    signup("alice", "pw")
    save_score("alice", 90)
    save_score("alice", 80)
    hist = get_history("alice")
    assert len(hist) == 2
    assert hist[0][0] == 80 or hist[0][0] == 90
