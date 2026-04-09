# Posture Detection Web App

This Streamlit application analyses user posture from images, stores results in an SQLite database, and provides a dashboard of historical scores and exercises. The project uses MediaPipe for pose detection and OpenCV for image processing.

## Features

- User signup/login with SQLite storage
- Upload image and receive a posture score and identified issues
- Recommended exercises for detected posture problems
- Persistent history with score storage and trend analytics
- Dashboard showing latest score, average, sessions, grade, improvement percent, trend slope
- Session state persistence when switching pages
- Professional UI styling with color coding and custom CSS

## Project Structure

- `app.py` – main Streamlit application (UI glue)
- `database.py` – SQLite wrapper functions for users, history, exercises
- `analysis.py` – posture scoring logic and analytics helpers
- `gifs/` – exercise animations
- `requirements.txt` – Python dependencies

## Setup & Run

```bash
python -m venv venv
source venv/Scripts/activate   # Windows
pip install -r requirements.txt
streamlit run app.py
```

### Running tests

```bash
pip install pytest
pytest tests
```

Navigate to `http://localhost:8501` in your browser. Use the sidebar to create an account or login, then switch between "Analyze" and "Dashboard" pages.

## Improvements for Interview Readiness

1. **Modular codebase**: business logic separated into `database.py` and `analysis.py` for easier testing and maintenance.
2. **Session management**: retains analysis state across navigation until logout.
3. **Professional UI**: custom CSS, color-coded alerts and metrics, responsive layout.
4. **Rich analytics**: added grade system, improvement percentage, and trend slope in dashboard.
5. **Testability**: functions are pure and importable, enabling unit tests (not yet included).
6. **Documentation**: README with clear instructions and project overview.

## Next Steps

- Add unit tests with `pytest` around database and analysis functions.
- Implement environment configuration for database path.
- Package as a Docker container or deploy to Streamlit Cloud.
- Expand dashboard with visual charts (e.g. bar, radar).

Feel free to fork and extend!