import streamlit as st
import cv2
import numpy as np
import mediapipe as mp
from PIL import Image
import html
import base64
import hashlib
import hmac
import os
import statistics
from collections import Counter
from datetime import datetime, timedelta

from database import (
    signup,
    login,
    get_exercises,
    get_all_exercises,
    save_score,
    get_history,
    log_exercise,
    get_completed_exercises,
    user_exists,
)
from analysis import grade_score, compute_trend, calculate_score_and_issues, calculate_streak, calculate_completion_rate
from ai_insights import generate_posture_insights
from report import generate_report

AUTH_QUERY_KEY = "auth"


def _auth_secret() -> bytes:
    return os.getenv("POSTURE_APP_AUTH_SECRET", "posture-app-local-secret").encode("utf-8")


def _make_auth_token(username: str) -> str:
    encoded_name = base64.urlsafe_b64encode(username.encode("utf-8")).decode("utf-8").rstrip("=")
    signature = hmac.new(_auth_secret(), encoded_name.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{encoded_name}.{signature}"


def _decode_auth_token(token: str):
    if not token or "." not in token:
        return None
    encoded_name, signature = token.split(".", 1)
    expected = hmac.new(_auth_secret(), encoded_name.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(signature, expected):
        return None
    padding = "=" * (-len(encoded_name) % 4)
    try:
        username = base64.urlsafe_b64decode((encoded_name + padding).encode("utf-8")).decode("utf-8")
    except Exception:
        return None
    return username or None


def restore_auth_from_query():
    if "user" in st.session_state:
        return
    token = st.query_params.get(AUTH_QUERY_KEY)
    username = _decode_auth_token(token) if token else None
    if username and user_exists(username):
        st.session_state["user"] = username


def remember_login(username: str):
    st.query_params[AUTH_QUERY_KEY] = _make_auth_token(username)


def forget_login():
    try:
        del st.query_params[AUTH_QUERY_KEY]
    except Exception:
        pass


def logout():
    forget_login()
    for key in ["user", "analyze"]:
        if key in st.session_state:
            del st.session_state[key]
    st.rerun()


def get_latest_stats(username):
    data = get_history(username)
    if not data:
        return None
    scores = [row[0] for row in data]
    latest = scores[0]
    avg = round(statistics.mean(scores), 1) if scores else 0
    count = len(scores)
    return {"latest": latest, "avg": avg, "count": count}


def parse_db_datetime(value):
    if not value:
        return None
    text = str(value).strip().replace("T", " ")
    for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def score_style(score):
    if score >= 80:
        return "Excellent", "#15803d", "#dcfce7"
    if score >= 50:
        return "Moderate", "#b45309", "#fef3c7"
    return "Needs Attention", "#b91c1c", "#fee2e2"


def render_kpi_card(title, value, tone="neutral"):
    tone_map = {
        "neutral": "kpi-neutral",
        "good": "kpi-good",
        "warn": "kpi-warn",
        "bad": "kpi-bad",
    }
    klass = tone_map.get(tone, "kpi-neutral")
    st.markdown(
        f"""
        <div class="kpi-card {klass}">
            <div class="kpi-title">{title}</div>
            <div class="kpi-value">{value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_issue_list(issues):
    st.subheader("Posture Findings")
    if not issues:
        st.success("No significant posture issues detected.")
        return
    for issue in issues:
        st.markdown(f"<div class='issue-pill'>{issue}</div>", unsafe_allow_html=True)


def render_exercise_groups(exercises):
    if not exercises:
        return
    st.subheader("Recommended Exercises")
    for issue, exs in exercises.items():
        st.markdown(f"<div class='section-label'>{issue}</div>", unsafe_allow_html=True)
        for name, description, gif in exs:
            with st.container(border=True):
                st.markdown(f"**{name}**")
                st.write(description)
                media_path = f"gifs/{gif}"
                if name == "Chest Stretch":
                    media_path = "gifs/chest_stretch.mp4"

                render_media(media_path, width=320)


def render_media(media_path, width):
    if media_path.lower().endswith(".mp4"):
        try:
            st.video(media_path, format="video/mp4", width=width)
        except TypeError:
            # Fallback for Streamlit versions that don't support video width.
            col_media, _ = st.columns([width, max(1, 700 - width)])
            with col_media:
                st.video(media_path)
    elif media_path.lower().endswith(".gif"):
        with open(media_path, "rb") as gif_file:
            gif_b64 = base64.b64encode(gif_file.read()).decode("utf-8")
        st.markdown(
            f"<img src='data:image/gif;base64,{gif_b64}' width='{width}'>",
            unsafe_allow_html=True,
        )
    else:
        st.image(media_path, width=width)


def build_analysis_exercises(issues):
    analysis_exercises = {}
    shown_exercise_names = set()
    for issue in issues:
        exs = get_exercises(issue)
        if not exs:
            continue
        unique_exs = []
        for ex in exs:
            name = ex[0]
            if name in shown_exercise_names:
                continue
            shown_exercise_names.add(name)
            unique_exs.append(ex)
        if unique_exs:
            analysis_exercises[issue] = unique_exs
    return analysis_exercises


def render_saved_analysis(prev):
    image_rgb = prev["image"]
    score = prev["score"]
    issues = prev.get("issues", [])
    exercises = prev.get("exercises", {})

    label, fg, bg = score_style(score)

    col_a, col_b = st.columns([1, 2])
    with col_a:
        st.markdown(
            f"""
            <div class="result-card" style="background:{bg}; border-color:{fg};">
                <div class="result-title">Latest Posture Score</div>
                <div class="result-value" style="color:{fg};">{score} / 100</div>
                <div class="result-meta">{label}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.info("Showing your latest saved analysis.")
    with col_b:
        st.image(image_rgb, caption="Posture Detection Result", use_container_width=True)

    render_issue_list(issues)
    render_exercise_groups(exercises)
    st.caption("Upload a new image at any time to re-run analysis.")


def render_auth_page():
    st.markdown(
        """
        <style>
        .auth-stage {
          max-width: 1080px;
          margin: 4px auto 12px;
        }

        .auth-kicker {
          font-size: 0.73rem;
          font-weight: 800;
          letter-spacing: 0.16em;
          text-transform: uppercase;
          color: #0b4b7c;
          margin-bottom: 6px;
        }

        .auth-heading {
          font-size: clamp(1.6rem, 3.2vw, 2.35rem);
          font-weight: 800;
          line-height: 1.05;
          color: #0f172a;
          margin-bottom: 8px;
          letter-spacing: -0.02em;
        }

        .auth-lead {
          color: #334155;
          max-width: 720px;
          font-size: 0.98rem;
          line-height: 1.4;
          margin-bottom: 10px;
        }

        .auth-info-card {
          background: linear-gradient(150deg, #0f4c81 0%, #1f6fab 65%, #2b84c3 100%);
          border: 1px solid rgba(255, 255, 255, 0.25);
          border-radius: 18px;
          padding: 18px 18px 14px;
          color: #ffffff;
          box-shadow: 0 18px 35px rgba(15, 76, 129, 0.24);
          margin-top: 4px;
        }

        .auth-card-title {
          font-size: 1.05rem;
          font-weight: 800;
          margin-bottom: 10px;
        }

        .auth-point {
          background: rgba(255, 255, 255, 0.12);
          border: 1px solid rgba(255, 255, 255, 0.22);
          border-radius: 11px;
          padding: 9px 10px;
          margin-bottom: 8px;
        }

        .auth-point strong {
          display: block;
          font-size: 0.9rem;
          margin-bottom: 3px;
          letter-spacing: 0.01em;
        }

        .auth-point span {
          display: block;
          font-size: 0.84rem;
          opacity: 0.95;
          line-height: 1.35;
        }

        .auth-panel-head {
          margin-top: 2px;
          margin-bottom: 8px;
        }

        .auth-panel-title {
          font-size: 1.15rem;
          font-weight: 800;
          color: #0f172a;
          margin-bottom: 2px;
        }

        .auth-panel-sub {
          font-size: 0.9rem;
          color: #475569;
        }

        div[data-testid="stTabs"] {
          background: rgba(255, 255, 255, 0.72);
          border: 1px solid #d6e4f4;
          border-radius: 16px;
          padding: 8px 10px 4px;
          box-shadow: 0 14px 32px rgba(15, 23, 42, 0.08);
        }

        button[data-baseweb="tab"] {
          border-radius: 10px;
          font-weight: 700;
          letter-spacing: 0.01em;
        }

        div[data-testid="stForm"] {
          background: rgba(255, 255, 255, 0.92);
          border: 1px solid #e2e8f0;
          border-radius: 12px;
          padding: 6px 8px 4px;
          margin-top: 4px;
        }

        div[data-baseweb="input"] > div {
          border-radius: 10px;
          border: 1px solid #cbd5e1;
          background: #f8fafc;
        }

        div[data-baseweb="input"] > div:focus-within {
          border-color: #0f4c81;
          box-shadow: 0 0 0 1px #0f4c81;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="auth-stage">
          <div class="auth-kicker">Posture Performance Suite</div>
          <div class="auth-heading">Build Better Posture Habits</div>
          <div class="auth-lead">Sign in to access posture analysis, guided exercises, and progress trends in one focused workspace.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    info_col, auth_col = st.columns([1.05, 1], gap="large")
    with info_col:
        st.markdown(
            """
            <div class="auth-info-card">
              <div class="auth-card-title">What you get after login</div>
              <div class="auth-point">
                <strong>Image Analysis</strong>
                <span>Upload posture photos and get instant score + issue detection.</span>
              </div>
              <div class="auth-point">
                <strong>Progress Dashboard</strong>
                <span>Track your latest score, average, trend slope, and improvement over time.</span>
              </div>
              <div class="auth-point">
                <strong>Exercise Tracker</strong>
                <span>Log completions, maintain streaks, and stay consistent with priority routines.</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with auth_col:
        st.markdown(
            """
            <div class="auth-panel-head">
              <div class="auth-panel-title">Welcome back</div>
              <div class="auth-panel-sub">Use your existing account or create a new one.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        login_tab, signup_tab = st.tabs(["Login", "Create Account"])

        with login_tab:
            with st.form("login_form"):
                username = st.text_input("Username", key="login_username")
                password = st.text_input("Password", type="password", key="login_password")
                submitted = st.form_submit_button("Login", use_container_width=True, type="primary")
            if submitted:
                if not username or not password:
                    st.error("Enter both username and password.")
                else:
                    user = login(username, password)
                    if user:
                        st.session_state["user"] = username
                        remember_login(username)
                        st.success(f"Welcome, {username}")
                        st.rerun()
                    else:
                        st.error("Invalid credentials.")

        with signup_tab:
            with st.form("signup_form", clear_on_submit=True):
                username = st.text_input("Username", key="signup_username")
                password = st.text_input("Password", type="password", key="signup_password")
                submitted = st.form_submit_button("Create Account", use_container_width=True)
            if submitted:
                if not username or not password:
                    st.error("Enter both username and password.")
                else:
                    created = signup(username, password)
                    if created:
                        st.success("Account created. You can log in now.")
                    else:
                        st.error("Username already exists.")


def render_sidebar(user):
    safe_user = html.escape(str(user))
    stats = get_latest_stats(user)

    st.sidebar.markdown(
        f"""
        <div class="sidebar-brand-card">
          <div class="sidebar-brand-kicker">Posture Workspace</div>
          <div class="sidebar-brand-name">{safe_user}</div>
          <div class="sidebar-brand-meta">Track posture quality with daily consistency.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if stats:
        latest_label, _, _ = score_style(stats["latest"])
        st.sidebar.markdown(
            f"""
            <div class="sidebar-stats-card">
              <div class="sidebar-pill">{latest_label}</div>
              <div class="sidebar-stat-row"><span>Latest</span><strong>{stats['latest']}</strong></div>
              <div class="sidebar-stat-row"><span>Average</span><strong>{stats['avg']}</strong></div>
              <div class="sidebar-stat-row"><span>Sessions</span><strong>{stats['count']}</strong></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.sidebar.markdown(
            """
            <div class="sidebar-empty-card">
              Complete your first posture analysis to unlock summary stats.
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.sidebar.markdown('<div class="sidebar-nav-title">Navigation</div>', unsafe_allow_html=True)
    page = st.sidebar.radio(
        "Navigate",
        ["Analyze", "Dashboard", "Exercise Tracker"],
        label_visibility="collapsed",
    )

    st.sidebar.markdown('<div class="sidebar-actions-title">Account</div>', unsafe_allow_html=True)

    # Gemini API key input for AI-powered reports
    st.sidebar.markdown('<div class="sidebar-actions-title">AI Settings</div>', unsafe_allow_html=True)
    api_key = st.sidebar.text_input(
        "Gemini API Key",
        type="password",
        key="gemini_api_key",
        help="Enter your Google Gemini API key to enable AI-powered report generation.",
        placeholder="Paste your API key here",
    )

    if st.sidebar.button("Logout", use_container_width=True):
        logout()

    return page


st.set_page_config(page_title="Posture Detection", layout="wide", initial_sidebar_state="expanded")

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;700;800&display=swap');

    :root {
      --bg: #f2f5f9;
      --panel: #ffffff;
      --text: #0f172a;
      --muted: #475569;
      --line: #dbe3ef;
      --brand: #0f4c81;
      --brand-soft: #dcecff;
      --good: #15803d;
      --warn: #b45309;
      --bad: #b91c1c;
    }

    .stApp {
      background:
        radial-gradient(circle at 0% 0%, #e7f1ff 0%, transparent 40%),
        radial-gradient(circle at 100% 0%, #f3f7ff 0%, transparent 35%),
        var(--bg);
      color: var(--text);
      font-family: 'Manrope', sans-serif;
    }

    #MainMenu {
      display: none;
    }

    /* Keep sidebar restore/collapse controls visible so users can always reopen navigation. */
    [data-testid="stSidebarCollapsedControl"],
    button[data-testid="collapsedControl"] {
      display: flex !important;
      visibility: visible !important;
      opacity: 1 !important;
      pointer-events: auto !important;
      z-index: 1000 !important;
    }

    h1, h2, h3 {
      color: var(--text);
      letter-spacing: -0.02em;
    }

    div[data-testid="stTabs"] {
      background: rgba(255, 255, 255, 0.82);
      border: 1px solid #d6e4f4;
      border-radius: 14px;
      padding: 8px 10px 4px;
      box-shadow: 0 12px 24px rgba(15, 23, 42, 0.07);
    }

    div[data-testid="stTabs"] button[data-baseweb="tab"] {
      min-height: 2.55rem;
      border-radius: 10px;
      font-size: 0.97rem;
      font-weight: 800;
      letter-spacing: 0.01em;
      color: #334155;
      padding: 0 14px;
      transition: all 0.18s ease;
    }

    div[data-testid="stTabs"] button[data-baseweb="tab"]:hover {
      background: #eef5ff;
      color: #0f4c81;
    }

    div[data-testid="stTabs"] button[data-baseweb="tab"][aria-selected="true"] {
      background: linear-gradient(120deg, #0f4c81 0%, #2b84c3 100%);
      color: #ffffff;
      box-shadow: 0 8px 16px rgba(15, 76, 129, 0.25);
    }

    .page-hero {
      background: linear-gradient(110deg, #0f4c81 0%, #1d6aa8 60%, #2e87c7 100%);
      border: 1px solid #1b5f95;
      border-radius: 14px;
      padding: 18px 20px;
      color: #ffffff;
      margin-bottom: 14px;
      box-shadow: 0 8px 20px rgba(15, 76, 129, 0.15);
    }

    .hero-title {
      font-size: 1.2rem;
      font-weight: 800;
      margin-bottom: 4px;
    }

    .hero-sub {
      font-size: 0.95rem;
      opacity: 0.92;
    }

    .kpi-card {
      border-radius: 12px;
      border: 1px solid var(--line);
      padding: 12px 14px;
      background: var(--panel);
      margin-bottom: 8px;
    }

    .kpi-title {
      font-size: 0.82rem;
      color: var(--muted);
      margin-bottom: 4px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }

    .kpi-value {
      font-size: 1.35rem;
      font-weight: 800;
      line-height: 1.15;
    }

    .kpi-good { border-left: 5px solid var(--good); }
    .kpi-warn { border-left: 5px solid var(--warn); }
    .kpi-bad { border-left: 5px solid var(--bad); }
    .kpi-neutral { border-left: 5px solid var(--brand); }

    .result-card {
      border-radius: 12px;
      border: 1px solid;
      padding: 14px;
      margin-bottom: 8px;
    }

    .result-title {
      font-size: 0.85rem;
      color: #334155;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      font-weight: 700;
    }

    .result-value {
      font-size: 1.9rem;
      font-weight: 800;
      margin-top: 6px;
      line-height: 1;
    }

    .result-meta {
      margin-top: 6px;
      font-weight: 700;
      color: #334155;
    }

    .issue-pill {
      display: inline-block;
      background: #fee2e2;
      color: #7f1d1d;
      border: 1px solid #fecaca;
      border-radius: 999px;
      padding: 6px 12px;
      margin: 4px 8px 4px 0;
      font-weight: 700;
      font-size: 0.9rem;
    }

    .priority-callout {
      background: linear-gradient(130deg, #ecfdf3 0%, #f0fdf4 100%);
      border: 1px solid #86efac;
      border-radius: 12px;
      padding: 12px 14px;
      margin-bottom: 8px;
      box-shadow: 0 8px 18px rgba(21, 128, 61, 0.1);
    }

    .priority-callout-title {
      font-size: 0.96rem;
      font-weight: 800;
      letter-spacing: 0.01em;
      color: #166534;
      margin-bottom: 3px;
    }

    .priority-callout-text {
      font-size: 0.92rem;
      color: #14532d;
      line-height: 1.4;
    }

    .priority-chip-wrap {
      margin: 4px 0 12px;
    }

    .priority-chip {
      display: inline-block;
      background: #d9fbe8;
      color: #14532d;
      border: 1px solid #86efac;
      border-radius: 999px;
      padding: 5px 11px;
      margin: 0 8px 8px 0;
      font-size: 0.88rem;
      font-weight: 700;
      letter-spacing: 0.01em;
    }

    .priority-selected {
      display: inline-block;
      margin-top: 4px;
      border-radius: 8px;
      background: #ecfdf3;
      color: #166534;
      border: 1px solid #86efac;
      padding: 6px 10px;
      font-size: 0.87rem;
      font-weight: 700;
      letter-spacing: 0.01em;
    }

    .section-label {
      margin-top: 10px;
      margin-bottom: 8px;
      font-size: 0.88rem;
      font-weight: 800;
      color: #0f4c81;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    [data-testid="stSidebar"] {
      border-right: 1px solid #d3e1f0;
      background:
        radial-gradient(circle at 15% 0%, #e3f1ff 0%, transparent 35%),
        linear-gradient(180deg, #f7fbff 0%, #f1f7ff 100%);
    }

    [data-testid="stSidebar"] > div:first-child {
      padding-top: 0.85rem;
    }

    .sidebar-brand-card {
      border-radius: 16px;
      background: linear-gradient(145deg, #0f4c81 0%, #1f6faa 62%, #2d82bf 100%);
      border: 1px solid rgba(255, 255, 255, 0.3);
      padding: 14px 13px 13px;
      color: #ffffff;
      box-shadow: 0 12px 26px rgba(15, 76, 129, 0.24);
      margin-bottom: 10px;
    }

    .sidebar-brand-kicker {
      font-size: 0.68rem;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      font-weight: 800;
      opacity: 0.92;
      margin-bottom: 4px;
    }

    .sidebar-brand-name {
      font-size: 1.08rem;
      font-weight: 800;
      letter-spacing: -0.01em;
      margin-bottom: 4px;
    }

    .sidebar-brand-meta {
      font-size: 0.82rem;
      opacity: 0.94;
      line-height: 1.35;
    }

    .sidebar-stats-card {
      border-radius: 14px;
      border: 1px solid #d7e5f4;
      background: rgba(255, 255, 255, 0.92);
      padding: 10px 11px;
      margin-bottom: 10px;
    }

    .sidebar-empty-card {
      border-radius: 12px;
      border: 1px dashed #bfd2e7;
      background: rgba(255, 255, 255, 0.82);
      padding: 11px;
      font-size: 0.84rem;
      color: #3b4e68;
      margin-bottom: 10px;
      line-height: 1.35;
    }

    .sidebar-pill {
      display: inline-block;
      font-size: 0.72rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      font-weight: 800;
      background: #dbeafe;
      color: #1e3a8a;
      border: 1px solid #bfdbfe;
      border-radius: 999px;
      padding: 4px 9px;
      margin-bottom: 8px;
    }

    .sidebar-stat-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.86rem;
      color: #334155;
      padding: 3px 0;
    }

    .sidebar-stat-row strong {
      color: #0f172a;
      font-weight: 800;
      letter-spacing: 0.01em;
    }

    .sidebar-nav-title,
    .sidebar-actions-title {
      font-size: 0.7rem;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      font-weight: 800;
      color: #4f6785;
      margin-top: 8px;
      margin-bottom: 6px;
    }

    [data-testid="stSidebar"] div[role="radiogroup"] {
      gap: 8px;
    }

    [data-testid="stSidebar"] label[data-baseweb="radio"] {
      width: 100%;
      margin: 0 !important;
      padding: 8px 10px;
      border-radius: 12px;
      border: 1px solid #d0dfef;
      background: #ffffff;
      transition: all 0.18s ease;
      box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
    }

    [data-testid="stSidebar"] label[data-baseweb="radio"]:hover {
      border-color: #9fbbd8;
      background: #f3f8ff;
      transform: translateY(-1px);
    }

    [data-testid="stSidebar"] label[data-baseweb="radio"] > div:first-child {
      display: none;
    }

    [data-testid="stSidebar"] label[data-baseweb="radio"] p {
      font-size: 0.9rem;
      font-weight: 700;
      color: #1e293b;
      margin: 0;
    }

    [data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) {
      border-color: #1f6faa;
      background: linear-gradient(130deg, #1f6faa 0%, #2d82bf 100%);
      box-shadow: 0 8px 18px rgba(31, 111, 170, 0.3);
    }

    [data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) p {
      color: #ffffff;
    }

    [data-testid="stSidebar"] .stButton > button {
      border-radius: 12px;
      border: 1px solid #b4c9de;
      background: linear-gradient(180deg, #ffffff 0%, #eff6ff 100%);
      color: #0f172a;
      font-weight: 800;
      letter-spacing: 0.01em;
      height: 2.55rem;
    }

    [data-testid="stSidebar"] .stButton > button:hover {
      border-color: #7fa4c8;
      background: linear-gradient(180deg, #f9fcff 0%, #e7f1ff 100%);
      color: #0b4b7c;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# -------- AUTH FLOW --------
restore_auth_from_query()
if "user" not in st.session_state:
    # Dedicated login/signup page: hide sidebar until authentication succeeds.
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"],
        [data-testid="stSidebarCollapsedControl"],
        button[data-testid="collapsedControl"] {
          display: none !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    render_auth_page()
    st.stop()

st.markdown(
    """
    <div class="page-hero">
      <div class="hero-title">Posture Detection Platform</div>
      <div class="hero-sub">Image-based posture screening, exercise guidance, and progress tracking in one workspace.</div>
    </div>
    """,
    unsafe_allow_html=True,
)

if "analyze" not in st.session_state:
    st.session_state["analyze"] = {}

page = render_sidebar(st.session_state["user"])


if page == "Analyze":
    st.subheader("Analyze Posture")
    st.caption("Upload a full-body front or side image captured at eye level for best accuracy.")

    uploaded_file = st.file_uploader("Upload image", type=["jpg", "jpeg", "png"], key="upload1")

    prev = st.session_state.get("analyze", {})
    if uploaded_file is None and prev.get("score") is not None:
        render_saved_analysis(prev)

    if uploaded_file is not None:
        mp_pose = mp.solutions.pose
        pose = mp_pose.Pose()
        mp_drawing = mp.solutions.drawing_utils

        image = Image.open(uploaded_file).convert("RGB")
        image_np = np.array(image)
        image_bgr = cv2.cvtColor(image_np, cv2.COLOR_RGB2BGR)

        results = pose.process(image_np)

        if results.pose_landmarks:
            mp_drawing.draw_landmarks(image_bgr, results.pose_landmarks, mp_pose.POSE_CONNECTIONS)
            landmarks = results.pose_landmarks.landmark

            score, issues = calculate_score_and_issues(landmarks)
            status, fg, bg = score_style(score)

            save_score(st.session_state["user"], score)

            left, right = st.columns([1, 2])
            with left:
                st.markdown(
                    f"""
                    <div class="result-card" style="background:{bg}; border-color:{fg};">
                        <div class="result-title">Posture Score</div>
                        <div class="result-value" style="color:{fg};">{score} / 100</div>
                        <div class="result-meta">{status}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.progress(score / 100)
            with right:
                image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
                st.image(image_rgb, caption="Posture Detection Result", use_container_width=True)

            render_issue_list(issues)
            analysis_exercises = build_analysis_exercises(issues)
            render_exercise_groups(analysis_exercises)

            st.session_state["analyze"] = {
                "score": score,
                "image": cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB),
                "issues": issues,
                "exercises": analysis_exercises,
            }

            st.info("Use Dashboard for progress trends and Exercise Tracker for completion logging.")
        else:
            st.warning("No pose detected in this image. Try a clearer full-body photo.")

elif page == "Dashboard":
    st.subheader("Performance Dashboard")
    user = st.session_state.get("user")

    stats = get_latest_stats(user)
    history = get_history(user)

    if stats:
        c1, c2, c3 = st.columns(3)
        with c1:
            tone = "good" if stats["latest"] >= 80 else "warn" if stats["latest"] >= 50 else "bad"
            render_kpi_card("Latest Score", stats["latest"], tone=tone)
        with c2:
            render_kpi_card("Average Score", stats["avg"], tone="neutral")
        with c3:
            render_kpi_card("Total Sessions", stats["count"], tone="neutral")

    if history:
        scores = [row[0] for row in history]
        trend = compute_trend(list(reversed(scores)))
        improvement = 0
        if len(scores) > 1:
            improvement = round((scores[0] - scores[-1]) / scores[-1] * 100, 1) if scores[-1] != 0 else 0

        info_col1, info_col2, info_col3 = st.columns(3)
        with info_col1:
            st.markdown(f"**Latest Grade:** {grade_score(scores[0])}")
        with info_col2:
            st.markdown(f"**Improvement vs First Session:** {improvement}%")
        with info_col3:
            st.markdown(f"**Trend Slope:** {trend:.2f}")

        st.subheader("Score Trend")
        import plotly.graph_objects as go

        ordered_scores = list(reversed(scores))
        sessions = list(range(1, len(ordered_scores) + 1))

        fig = go.Figure()

        # Score zone bands: Needs Attention (0-50), Moderate (50-80), Excellent (80-100)
        fig.add_hrect(y0=0, y1=50, fillcolor="#fee2e2", opacity=0.18, line_width=0)
        fig.add_hrect(y0=50, y1=80, fillcolor="#fef3c7", opacity=0.18, line_width=0)
        fig.add_hrect(y0=80, y1=100, fillcolor="#dcfce7", opacity=0.18, line_width=0)

        # Zone threshold lines
        fig.add_hline(y=50, line_dash="dot", line_color="#b45309", line_width=1, opacity=0.5,
                      annotation_text="Moderate", annotation_position="top left",
                      annotation_font=dict(size=11, color="#b45309", family="Manrope"))
        fig.add_hline(y=80, line_dash="dot", line_color="#15803d", line_width=1, opacity=0.5,
                      annotation_text="Excellent", annotation_position="top left",
                      annotation_font=dict(size=11, color="#15803d", family="Manrope"))

        # Main trend line with gradient fill
        fig.add_trace(go.Scatter(
            x=sessions,
            y=ordered_scores,
            mode="lines+markers",
            line=dict(color="#0f4c81", width=3, shape="spline"),
            marker=dict(size=8, color="#0f4c81", line=dict(width=2, color="#ffffff")),
            fill="tozeroy",
            fillcolor="rgba(15, 76, 129, 0.10)",
            hovertemplate="<b>Session %{x}</b><br>Score: %{y}/100<extra></extra>",
            name="Score",
        ))

        fig.update_layout(
            yaxis=dict(
                range=[0, 105],
                fixedrange=False,
                dtick=10,
                title="Score",
                title_font=dict(size=13, color="#475569", family="Manrope"),
                tickfont=dict(size=12, color="#475569", family="Manrope"),
                gridcolor="rgba(219, 227, 239, 0.6)",
                zeroline=True, zerolinecolor="#dbe3ef", zerolinewidth=1,
                rangemode="nonnegative",
            ),
            xaxis=dict(
                range=[0.5, len(sessions) + 0.5],
                fixedrange=False,
                dtick=1,
                title="Session",
                title_font=dict(size=13, color="#475569", family="Manrope"),
                tickfont=dict(size=12, color="#475569", family="Manrope"),
                gridcolor="rgba(219, 227, 239, 0.4)",
                rangemode="nonnegative",
                tick0=1,
            ),
            plot_bgcolor="rgba(255,255,255,0.92)",
            paper_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Manrope, sans-serif", color="#0f172a"),
            margin=dict(l=50, r=20, t=30, b=50),
            height=400,
            showlegend=False,
            hovermode="x unified",
            dragmode="zoom",
        )

        # Clamp zoom ranges so users can't scroll into nonsensical territory
        fig.update_yaxes(minallowed=0, maxallowed=100)
        fig.update_xaxes(minallowed=1, maxallowed=len(sessions))

        st.plotly_chart(fig, use_container_width=True, config={
            "displayModeBar": True,
            "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
            "displaylogo": False,
            "scrollZoom": True,
        })

        st.subheader("Recent Sessions")
        rows = [{"date": (row[1] or "-"), "score": row[0]} for row in history[:10]]
        st.table(rows)

        try:
            import pandas as pd
            df = pd.DataFrame(rows)
            csv = df.to_csv(index=False).encode("utf-8")
            st.download_button("Download History CSV", csv, file_name="history.csv", mime="text/csv")
        except Exception:
            pass
    else:
        st.info("No history yet. Complete an analysis to start tracking progress.")

    # ── AI-Powered Report Generation ─────────────────────────────────
    st.markdown("---")
    st.subheader("📄 AI-Powered Posture Report")

    api_key = st.session_state.get("gemini_api_key", "")
    has_key = bool(api_key and api_key.strip())

    if not has_key:
        st.markdown(
            """
            <div style="background: linear-gradient(135deg, #fef3c7 0%, #fff7ed 100%);
                        border: 1px solid #fcd34d; border-radius: 12px;
                        padding: 14px 16px; margin-bottom: 12px;">
                <div style="font-weight: 800; color: #92400e; font-size: 0.95rem; margin-bottom: 4px;">
                    🔑 API Key Required
                </div>
                <div style="color: #78350f; font-size: 0.88rem; line-height: 1.4;">
                    Enter your Google Gemini API key in the sidebar under <strong>AI Settings</strong>
                    to generate an AI-powered posture health report with personalised insights.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <div style="background: linear-gradient(135deg, #dcfce7 0%, #f0fdf4 100%);
                        border: 1px solid #86efac; border-radius: 12px;
                        padding: 14px 16px; margin-bottom: 12px;">
                <div style="font-weight: 800; color: #166534; font-size: 0.95rem; margin-bottom: 4px;">
                    ✅ AI Ready
                </div>
                <div style="color: #14532d; font-size: 0.88rem; line-height: 1.4;">
                    Gemini API key detected. Click below to generate your personalised AI posture report.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    col_gen, col_basic = st.columns(2)

    with col_gen:
        gen_ai_report = st.button(
            "🤖 Generate AI Report" if has_key else "🤖 Generate AI Report (No Key)",
            use_container_width=True,
            type="primary",
            disabled=not has_key,
        )

    with col_basic:
        gen_basic_report = st.button(
            "📄 Generate Basic Report",
            use_container_width=True,
            help="Generate a PDF report without AI insights.",
        )

    # Gather all data for report
    def _collect_report_data():
        _user = st.session_state.get("user")
        _history = get_history(_user)
        _stats = get_latest_stats(_user)
        _scores = [row[0] for row in _history] if _history else []
        _latest = _stats["latest"] if _stats else None
        _avg = _stats["avg"] if _stats else None
        _count = _stats["count"] if _stats else 0
        _trend = compute_trend(list(reversed(_scores))) if len(_scores) >= 2 else None
        _improvement = None
        if len(_scores) > 1 and _scores[-1] != 0:
            _improvement = round((_scores[0] - _scores[-1]) / _scores[-1] * 100, 1)

        _latest_analysis = st.session_state.get("analyze", {})
        _issues = _latest_analysis.get("issues", [])
        _exercises = _latest_analysis.get("exercises", {})

        _completed = get_completed_exercises(_user)
        _completed_dates = [row[1] for row in _completed]
        _streak = calculate_streak(_completed_dates)
        _rate_7 = calculate_completion_rate(_completed, days=7)
        _rate_30 = calculate_completion_rate(_completed, days=30)
        _total_logs = len(_completed)

        return {
            "user": _user,
            "latest": _latest,
            "avg": _avg,
            "count": _count,
            "trend": _trend,
            "improvement": _improvement,
            "scores": _scores,
            "issues": _issues,
            "exercises": _exercises,
            "history": _history,
            "streak": _streak,
            "rate_7": _rate_7,
            "rate_30": _rate_30,
            "total_logs": _total_logs,
        }

    if gen_ai_report and has_key:
        data = _collect_report_data()
        with st.spinner("🧠 AI is analysing your posture data..."):
            ai_result = generate_posture_insights(
                api_key=api_key,
                username=data["user"],
                latest_score=data["latest"],
                avg_score=data["avg"],
                total_sessions=data["count"],
                trend_slope=data["trend"],
                improvement_pct=data["improvement"],
                scores=data["scores"],
                issues=data["issues"],
                exercises=data["exercises"],
                streak=data["streak"],
                completion_rate_7=data["rate_7"],
                completion_rate_30=data["rate_30"],
                total_exercise_logs=data["total_logs"],
            )

        if "error" in ai_result:
            st.error(ai_result["error"])
        else:
            st.success("AI analysis complete!")
            with st.expander("🔍 Preview AI Insights", expanded=True):
                for section_name, section_text in ai_result.items():
                    if section_text and section_text.strip():
                        st.markdown(f"**{section_name}**")
                        st.write(section_text)
                        st.markdown("---")

            with st.spinner("Generating PDF report..."):
                pdf_bytes = generate_report(
                    username=data["user"],
                    latest_score=data["latest"],
                    avg_score=data["avg"],
                    total_sessions=data["count"],
                    trend_slope=data["trend"],
                    improvement_pct=data["improvement"],
                    scores=data["scores"],
                    issues=data["issues"],
                    exercises=data["exercises"],
                    history_rows=data["history"],
                    ai_insights=ai_result,
                )

            st.download_button(
                label="⬇️ Download AI Report (PDF)",
                data=pdf_bytes,
                file_name=f"posture_ai_report_{data['user']}.pdf",
                mime="application/pdf",
                use_container_width=True,
                type="primary",
            )

    if gen_basic_report:
        data = _collect_report_data()
        with st.spinner("Generating PDF report..."):
            pdf_bytes = generate_report(
                username=data["user"],
                latest_score=data["latest"],
                avg_score=data["avg"],
                total_sessions=data["count"],
                trend_slope=data["trend"],
                improvement_pct=data["improvement"],
                scores=data["scores"],
                issues=data["issues"],
                exercises=data["exercises"],
                history_rows=data["history"],
            )

        st.download_button(
            label="⬇️ Download Basic Report (PDF)",
            data=pdf_bytes,
            file_name=f"posture_report_{data['user']}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

elif page == "Exercise Tracker":
    user = st.session_state.get("user")
    st.subheader("Exercise Tracker")

    completed = get_completed_exercises(user)
    completed_dates = [row[1] for row in completed]

    streak = calculate_streak(completed_dates)
    rate_7 = calculate_completion_rate(completed, days=7)
    rate_30 = calculate_completion_rate(completed, days=30)
    total_logs = len(completed)
    unique_done = len(set(row[0] for row in completed))
    last_completed = completed[0][1] if completed else "-"

    exercise_map = {}
    recommended_names = []
    latest_analysis = st.session_state.get("analyze", {})
    for issue, exs in latest_analysis.get("exercises", {}).items():
        for name, description, gif in exs:
            if name not in exercise_map:
                exercise_map[name] = {"issue": issue, "description": description, "gif": gif}
                recommended_names.append(name)

    for issue, name, description, gif in get_all_exercises():
        if name not in exercise_map:
            exercise_map[name] = {"issue": issue, "description": description, "gif": gif}

    # Keep only unique recommended names while preserving order.
    recommended_unique = list(dict.fromkeys(recommended_names))
    recommended_set = set(recommended_unique)

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card("Current Streak", f"{streak} days", tone="good" if streak > 0 else "neutral")
    with m2:
        render_kpi_card("Active Days (7d)", f"{rate_7}%", tone="neutral")
    with m3:
        render_kpi_card("Active Days (30d)", f"{rate_30}%", tone="neutral")
    with m4:
        render_kpi_card("Total Logs", total_logs, tone="neutral")

    st.caption(f"Unique exercises completed: {unique_done} | Last completion: {last_completed}")

    tab_overview, tab_log, tab_history = st.tabs(["Overview", "Log Completion", "History"])

    with tab_overview:
        if completed:
            today = datetime.now().date()
            day_labels = []
            day_counts = []
            for delta in range(13, -1, -1):
                day = today - timedelta(days=delta)
                count = 0
                for _, dt_text in completed:
                    dt = parse_db_datetime(dt_text)
                    if dt and dt.date() == day:
                        count += 1
                day_labels.append(day.strftime("%Y-%m-%d"))
                day_counts.append(count)

            try:
                import pandas as pd
                chart_df = pd.DataFrame({"Date": day_labels, "Completions": day_counts}).set_index("Date")
                st.bar_chart(chart_df)
            except Exception:
                st.line_chart(day_counts)

            top_rows = [
                {"Exercise": name, "Completions": count}
                for name, count in Counter(row[0] for row in completed).most_common(8)
            ]
            st.subheader("Top Exercises")
            st.table(top_rows)
        else:
            st.info("No completion records yet. Use Log Completion to start tracking.")

    with tab_log:
        if not exercise_map:
            st.info("No exercises available yet.")
        else:
            if recommended_unique:
                priority_chips = "".join(
                    f"<span class='priority-chip'>{html.escape(name)}</span>" for name in recommended_unique
                )
                st.markdown(
                    """
                    <div class="priority-callout">
                        <div class="priority-callout-title">Main Priority</div>
                        <div class="priority-callout-text">Complete these exercises first based on your latest posture analysis.</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.markdown(f"<div class='priority-chip-wrap'>{priority_chips}</div>", unsafe_allow_html=True)

            all_names = sorted(exercise_map.keys())
            names = recommended_unique + [name for name in all_names if name not in recommended_set]
            selected_exercise = st.selectbox(
                "Exercise",
                names,
                index=0,
                key="exercise_select",
                format_func=lambda name: f"[Priority] {name}" if name in recommended_set else name,
            )
            selected_date = st.date_input(
                "Completion date",
                value=datetime.now().date(),
                max_value=datetime.now().date(),
                key="exercise_date",
            )

            already_logged_selected_date = False
            for name, dt_text in completed:
                dt = parse_db_datetime(dt_text)
                if dt and name == selected_exercise and dt.date() == selected_date:
                    already_logged_selected_date = True
                    break

            info = exercise_map[selected_exercise]
            st.markdown(f"**Primary target issue:** {info['issue']}")
            st.write(info["description"])
            media_path = f"gifs/{info['gif']}"
            if selected_exercise == "Chest Stretch":
                media_path = "gifs/chest_stretch.mp4"

            render_media(media_path, width=220)

            if selected_exercise in recommended_set:
                st.markdown(
                    "<div class='priority-selected'>Priority exercise selected from your latest analysis.</div>",
                    unsafe_allow_html=True,
                )
            elif recommended_unique:
                st.caption("Tip: Start with the [Priority] exercises first.")

            if already_logged_selected_date:
                st.warning(f"{selected_exercise} is already logged for {selected_date}.")

            if st.button("Log Completion", type="primary", disabled=already_logged_selected_date):
                completed_at = datetime.combine(selected_date, datetime.now().time())
                created = log_exercise(user, selected_exercise, completed_at=completed_at)
                if created:
                    if hasattr(st, "toast"):
                        st.toast("Exercise completed")
                    st.success(f"Exercise completed: {selected_exercise} on {selected_date}")
                else:
                    if hasattr(st, "toast"):
                        st.toast(f"{selected_exercise} is already logged for {selected_date}.")
                    st.warning(f"{selected_exercise} is already logged for {selected_date}.")

    with tab_history:
        if completed:
            rows = []
            for name, dt_text in completed[:50]:
                dt = parse_db_datetime(dt_text)
                readable = dt.strftime("%Y-%m-%d %H:%M") if dt else str(dt_text)
                rows.append({"Exercise": name, "Completed At": readable})
            st.table(rows)
        else:
            st.info("No exercises logged yet.")
