import sqlite3

conn = sqlite3.connect("posture.db")
cursor = conn.cursor()

# -------- USERS TABLE --------
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE,
    password TEXT
)
""")

# -------- EXERCISES TABLE --------
cursor.execute("""
CREATE TABLE IF NOT EXISTS exercises (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue TEXT,
    name TEXT,
    description TEXT,
    gif TEXT,
    UNIQUE(issue, name)
)
""")

# -------- HISTORY TABLE (UPDATED WITH USERNAME) --------
cursor.execute("""
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT,
    score INTEGER,
    date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# -------- EXERCISE COMPLETIONS TABLE --------
cursor.execute("""
CREATE TABLE IF NOT EXISTS exercise_completions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT,
    exercise_name TEXT,
    date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# -------- INSERT EXERCISES --------
exercises = [

    ("Forward Head Posture", "Chin Tucks",
     "Pull your chin straight back while keeping your head level. Hold for 5 seconds and repeat 10 times. This strengthens deep neck muscles and improves head alignment.",
     "chin_tuck.gif"),

    ("Forward Head Posture", "Neck Stretch",
     "Gently tilt your head to one side until you feel a stretch. Hold for 15 seconds each side. This reduces neck tightness and improves flexibility.",
     "neck_stretch.gif"),

    ("Slouching", "Back Extension",
     "Sit or stand upright and gently arch your back. Hold for 5–10 seconds and repeat 10 times. Improves spinal extension and posture awareness.",
     "back_extension.gif"),

    ("Slouching", "Cobra Stretch",
     "Lie on your stomach and lift your chest using your arms. Hold for 10 seconds and repeat 5 times. Strengthens lower back and opens chest.",
     "cobra_stretch.gif"),

    ("Rounded Shoulders", "Wall Angels",
     "Stand against a wall and slide your arms up and down while keeping your back flat. Repeat 10–12 reps to improve shoulder mobility.",
     "wall_angels.gif"),

    ("Rounded Shoulders", "Chest Stretch",
     "Place your arm on a wall and rotate your body away. Hold for 15–20 seconds each side. Stretches tight chest muscles.",
     "chest_stretch.mp4"),

    ("Leaning Posture", "Side Plank",
     "Lie on your side and lift your body off the ground. Hold for 20–30 seconds each side. Strengthens core stabilizing muscles.",
     "side_plank.gif"),

    ("Leaning Posture", "Bird Dog",
     "On hands and knees extend opposite arm and leg. Hold 5 seconds and repeat 10 times. Improves balance and posture stability.",
     "bird_dog.gif"),

    ("Neck Tilt", "Neck Side Stretch",
     "Gently tilt your head toward your shoulder. Hold for 15 seconds and repeat 3 times each side. Helps balance neck muscles.",
     "neck_side.gif")
]

# Cleanup legacy duplicates if table existed before UNIQUE constraint.
cursor.execute("""
DELETE FROM exercises
WHERE id NOT IN (
    SELECT MIN(id)
    FROM exercises
    GROUP BY issue, name
)
""")

cursor.executemany(
    "INSERT OR IGNORE INTO exercises (issue, name, description, gif) VALUES (?, ?, ?, ?)",
    exercises
)

conn.commit()
conn.close()

print("Database created successfully with users + history + exercises!")
