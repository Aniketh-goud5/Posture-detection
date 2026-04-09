import numpy as np
import mediapipe as mp

mp_pose = mp.solutions.pose


# posture grading helpers

def grade_score(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def compute_trend(scores):
    """Return slope of best-fit line for a list of scores (positive=improving)."""
    if len(scores) < 2:
        return 0
    x = np.arange(len(scores))
    m, _ = np.polyfit(x, scores, 1)
    return m


def calculate_score_and_issues(landmarks) -> (int, list):
    # landmarks assumed to be list-like of mp_pose.PoseLandmark
    left_shoulder = landmarks[mp_pose.PoseLandmark.LEFT_SHOULDER.value]
    right_shoulder = landmarks[mp_pose.PoseLandmark.RIGHT_SHOULDER.value]
    left_hip = landmarks[mp_pose.PoseLandmark.LEFT_HIP.value]
    right_hip = landmarks[mp_pose.PoseLandmark.RIGHT_HIP.value]
    nose = landmarks[mp_pose.PoseLandmark.NOSE.value]
    left_ear = landmarks[mp_pose.PoseLandmark.LEFT_EAR.value]
    right_ear = landmarks[mp_pose.PoseLandmark.RIGHT_EAR.value]

    shoulder_diff = abs(left_shoulder.y - right_shoulder.y)
    mid_shoulder_x = (left_shoulder.x + right_shoulder.x) / 2
    forward_head = abs(nose.x - mid_shoulder_x)

    mid_hip_x = (left_hip.x + right_hip.x) / 2
    mid_hip_y = (left_hip.y + right_hip.y) / 2
    dx = mid_shoulder_x - mid_hip_x
    mid_shoulder_y = (left_shoulder.y + right_shoulder.y) / 2
    dy = mid_hip_y - mid_shoulder_y
    torso_angle = abs(np.degrees(np.arctan2(dx, dy)))

    head_center_offset = abs(nose.x - mid_shoulder_x)
    dx_ear = right_ear.x - left_ear.x
    dy_ear = right_ear.y - left_ear.y
    ear_angle = np.degrees(np.arctan2(dy_ear, dx_ear))

    dx_sh = right_shoulder.x - left_shoulder.x
    dy_sh = right_shoulder.y - left_shoulder.y
    shoulder_angle = np.degrees(np.arctan2(dy_sh, dx_sh))

    neck_tilt_angle = abs(ear_angle - shoulder_angle)
    shoulder_forward = abs(left_shoulder.x - left_hip.x)

    score = 100
    if forward_head > 0.07:
        score -= 20
    elif forward_head > 0.03:
        score -= 10
    if torso_angle > 35:
        score -= 20
    elif torso_angle > 20:
        score -= 10
    if shoulder_diff > 0.05:
        score -= 10
    if shoulder_forward > 0.07:
        score -= 10
    if head_center_offset > 0.05:
        score -= 10
    if neck_tilt_angle > 12:
        score -= 10

    issues = []
    if forward_head > 0.05:
        issues.append("Forward Head Posture")
    if torso_angle > 20:
        issues.append("Slouching")
    if shoulder_forward > 0.05:
        issues.append("Rounded Shoulders")
    if shoulder_diff > 0.05:
        issues.append("Leaning Posture")
    if neck_tilt_angle > 10:
        issues.append("Neck Tilt")

    return score, issues


# exercise tracking analytics

def _parse_db_datetime(date_str):
    if not date_str:
        return None
    text = str(date_str).strip().replace("T", " ")
    patterns = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f")
    for pattern in patterns:
        try:
            from datetime import datetime
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    try:
        from datetime import datetime
        return datetime.fromisoformat(text)
    except ValueError:
        return None

def calculate_streak(completed_dates):
    """Calculate current streak in days; requires at least one completion today."""
    if not completed_dates:
        return 0
    from datetime import datetime, timedelta
    today = datetime.now().date()

    # Parse dates and get unique days
    dates_set = set()
    for date_str in completed_dates:
        dt = _parse_db_datetime(date_str)
        if dt:
            d = dt.date()
            dates_set.add(d)
    if not dates_set:
        return 0

    if today not in dates_set:
        return 0

    streak = 0
    cursor_day = today
    while cursor_day in dates_set:
        streak += 1
        cursor_day = cursor_day - timedelta(days=1)
    return streak


def calculate_completion_rate(completed_exercises, days=30):
    """Calculate completion rate as active-days percentage in last N days."""
    from datetime import datetime, timedelta
    if not completed_exercises or days <= 0:
        return 0.0

    cutoff = datetime.now() - timedelta(days=days)
    active_days = set()
    for _, date_str in completed_exercises:
        d = _parse_db_datetime(date_str)
        if d and d >= cutoff:
            active_days.add(d.date())

    rate = (len(active_days) / days) * 100
    return round(rate, 1)
