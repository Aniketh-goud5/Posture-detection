import numpy as np
import mediapipe as mp
from analysis import calculate_score_and_issues


def make_dummy_landmarks():
    # create synthetic landmarks with neutral positions to get perfect score
    class L:
        def __init__(self, x, y):
            self.x = x
            self.y = y
    # Minimal set required by calculate_score_and_issues
    landmarks = [L(0, 0) for _ in range(33)]
    # set shoulders and hips symmetrical
    landmarks[mp_pose.PoseLandmark.LEFT_SHOULDER.value].x = 0.4
    landmarks[mp_pose.PoseLandmark.LEFT_SHOULDER.value].y = 0.5
    landmarks[mp_pose.PoseLandmark.RIGHT_SHOULDER.value].x = 0.6
    landmarks[mp_pose.PoseLandmark.RIGHT_SHOULDER.value].y = 0.5
    landmarks[mp_pose.PoseLandmark.LEFT_HIP.value].x = 0.45
    landmarks[mp_pose.PoseLandmark.LEFT_HIP.value].y = 0.7
    landmarks[mp_pose.PoseLandmark.RIGHT_HIP.value].x = 0.55
    landmarks[mp_pose.PoseLandmark.RIGHT_HIP.value].y = 0.7
    landmarks[mp_pose.PoseLandmark.NOSE.value].x = 0.5
    landmarks[mp_pose.PoseLandmark.NOSE.value].y = 0.4
    landmarks[mp_pose.PoseLandmark.LEFT_EAR.value].x = 0.45
    landmarks[mp_pose.PoseLandmark.LEFT_EAR.value].y = 0.4
    landmarks[mp_pose.PoseLandmark.RIGHT_EAR.value].x = 0.55
    landmarks[mp_pose.PoseLandmark.RIGHT_EAR.value].y = 0.4
    return landmarks


def test_perfect_score():
    landmarks = make_dummy_landmarks()
    score, issues = calculate_score_and_issues(landmarks)
    assert score == 100
    assert issues == []
