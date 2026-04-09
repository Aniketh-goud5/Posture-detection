"""AI-powered posture insights using Google Gemini.

Sends the user's posture performance data to Google Gemini and returns
a structured, personalised analysis suitable for embedding in a PDF report.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple


def _build_prompt(
    username: str,
    latest_score: Optional[int],
    avg_score: Optional[float],
    total_sessions: int,
    trend_slope: Optional[float],
    improvement_pct: Optional[float],
    scores: List[int],
    issues: List[str],
    exercises: Dict[str, List[Tuple[str, str, str]]],
    streak: int,
    completion_rate_7: float,
    completion_rate_30: float,
    total_exercise_logs: int,
) -> str:
    """Construct a detailed prompt for Gemini from the user's data."""

    score_history = ", ".join(str(s) for s in scores[-20:]) if scores else "No data"
    issue_list = ", ".join(issues) if issues else "None detected"
    exercise_list = []
    for issue_name, exs in exercises.items():
        for name, _desc, _gif in exs:
            exercise_list.append(f"{name} (for {issue_name})")
    exercise_text = ", ".join(exercise_list) if exercise_list else "None assigned"

    trend_desc = "Not enough data"
    if trend_slope is not None:
        if trend_slope > 0.5:
            trend_desc = f"Improving ({trend_slope:+.2f} per session)"
        elif trend_slope < -0.5:
            trend_desc = f"Declining ({trend_slope:+.2f} per session)"
        else:
            trend_desc = f"Stable ({trend_slope:+.2f} per session)"

    prompt = f"""You are an expert posture health analyst and physiotherapy advisor.
Analyze the following posture performance data for user "{username}" and provide a
detailed, personalised health report.

=== POSTURE DATA ===
- Latest Score: {latest_score if latest_score is not None else 'N/A'} / 100
- Average Score: {avg_score if avg_score is not None else 'N/A'} / 100
- Total Analysis Sessions: {total_sessions}
- Score Trend: {trend_desc}
- Improvement vs First Session: {f'{improvement_pct:+.1f}%' if improvement_pct is not None else 'N/A'}
- Recent Scores (oldest → newest): {score_history}

=== DETECTED ISSUES ===
{issue_list}

=== RECOMMENDED EXERCISES ===
{exercise_text}

=== EXERCISE COMPLIANCE ===
- Current Streak: {streak} days
- Active Days (last 7 days): {completion_rate_7}%
- Active Days (last 30 days): {completion_rate_30}%
- Total Exercise Completions: {total_exercise_logs}

=== INSTRUCTIONS ===
Write a professional posture health analysis report with EXACTLY these 5 sections.
Use clear, empathetic language suitable for a general audience. Be specific — reference
the actual numbers and issues from the data above. Keep each section 2-4 sentences.

1. OVERALL ASSESSMENT
   A summary of the user's current posture health status.

2. PROGRESS ANALYSIS
   Interpretation of their score trend — are they improving, stable, or declining?
   Reference specific score changes.

3. KEY CONCERNS
   The most important posture issues to address, ranked by severity.
   Explain WHY each issue matters for long-term health.

4. PERSONALIZED RECOMMENDATIONS
   Specific, actionable advice based on their data. Reference the exercises
   recommended and their compliance rate.

5. MOTIVATION & OUTLOOK
   An encouraging, personalised note about their journey. Reference their streak
   or improvement if applicable.

Format your response EXACTLY like this (use these exact headers):
OVERALL ASSESSMENT:
[text]

PROGRESS ANALYSIS:
[text]

KEY CONCERNS:
[text]

PERSONALIZED RECOMMENDATIONS:
[text]

MOTIVATION & OUTLOOK:
[text]
"""
    return prompt


def _parse_response(text: str) -> Dict[str, str]:
    """Parse the structured AI response into sections."""
    sections = {
        "Overall Assessment": "",
        "Progress Analysis": "",
        "Key Concerns": "",
        "Personalized Recommendations": "",
        "Motivation & Outlook": "",
    }

    # Map header variations to our canonical keys
    header_map = {
        "OVERALL ASSESSMENT": "Overall Assessment",
        "PROGRESS ANALYSIS": "Progress Analysis",
        "KEY CONCERNS": "Key Concerns",
        "PERSONALIZED RECOMMENDATIONS": "Personalized Recommendations",
        "MOTIVATION & OUTLOOK": "Motivation & Outlook",
        "MOTIVATION AND OUTLOOK": "Motivation & Outlook",
    }

    current_key = None
    current_lines: list[str] = []

    for line in text.split("\n"):
        stripped = line.strip()
        # Check if this line is a section header
        upper = stripped.rstrip(":").strip().upper()
        if upper in header_map:
            # Save previous section
            if current_key:
                sections[current_key] = "\n".join(current_lines).strip()
            current_key = header_map[upper]
            current_lines = []
        elif current_key:
            current_lines.append(line)

    # Save last section
    if current_key:
        sections[current_key] = "\n".join(current_lines).strip()

    return sections


def generate_posture_insights(
    api_key: str,
    username: str,
    latest_score: Optional[int],
    avg_score: Optional[float],
    total_sessions: int,
    trend_slope: Optional[float],
    improvement_pct: Optional[float],
    scores: List[int],
    issues: List[str],
    exercises: Dict[str, List[Tuple[str, str, str]]],
    streak: int = 0,
    completion_rate_7: float = 0.0,
    completion_rate_30: float = 0.0,
    total_exercise_logs: int = 0,
) -> Dict[str, str]:
    """Generate AI-powered posture insights using Google Gemini.

    Returns a dict with keys:
        'Overall Assessment', 'Progress Analysis', 'Key Concerns',
        'Personalized Recommendations', 'Motivation & Outlook'

    If the API call fails, returns a dict with a single 'error' key.
    """
    try:
        import google.generativeai as genai
    except ImportError:
        return {"error": "google-generativeai package is not installed. Run: pip install google-generativeai"}

    if not api_key or not api_key.strip():
        return {"error": "No Gemini API key provided. Enter your API key in the sidebar to enable AI insights."}

    try:
        genai.configure(api_key=api_key.strip())
        model = genai.GenerativeModel("gemini-2.0-flash")

        prompt = _build_prompt(
            username=username,
            latest_score=latest_score,
            avg_score=avg_score,
            total_sessions=total_sessions,
            trend_slope=trend_slope,
            improvement_pct=improvement_pct,
            scores=scores,
            issues=issues,
            exercises=exercises,
            streak=streak,
            completion_rate_7=completion_rate_7,
            completion_rate_30=completion_rate_30,
            total_exercise_logs=total_exercise_logs,
        )

        response = model.generate_content(prompt)
        raw_text = response.text

        sections = _parse_response(raw_text)

        # Verify we got meaningful content in at least 3 sections
        filled = sum(1 for v in sections.values() if v.strip())
        if filled < 3:
            # Fallback: return the raw text as the assessment
            sections["Overall Assessment"] = raw_text.strip()

        return sections

    except Exception as e:
        return {"error": f"AI analysis failed: {str(e)}"}
