"""
Comprehensive unit tests for gesture classification, state management, hold timings,
mouse freezing during pinch, scroll sensitivity, screenshot validation,
emergency recovery, Phase 2 Media Control, and Phase 3 Application Control (Gesture Session Architecture).
"""
import unittest
from unittest.mock import patch, MagicMock
import os
import time
from collections import namedtuple

from core.gestures import (
    classify_gesture,
    euclidean_distance,
    get_finger_states,
    get_four_finger_center,
    get_three_finger_center,
    get_palm_center,
    INDEX_TIP, INDEX_PIP, MIDDLE_TIP, MIDDLE_PIP,
    RING_TIP, RING_PIP, PINKY_TIP, PINKY_PIP,
    THUMB_TIP, THUMB_IP, THUMB_MCP, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP, WRIST
)
from core.state import SystemState, Config
from actions.computer_control import handle_computer_control, take_screenshot
from actions.media_control import handle_media_control
from actions.application_control import handle_application_control

Point = namedtuple("Point", ["x", "y", "z"])


def create_mock_landmarks(fingers_up=(0, 0, 0, 0), thumb_up=False, thumb_down=False, pinch=False):
    """
    Generate synthetic landmarks for 21 points:
    fingers_up: tuple of 4 bools for (Index, Middle, Ring, Pinky)
    """
    lms = [Point(0.5, 0.7, 0.0) for _ in range(21)]
    lms[0] = Point(0.5, 0.9, 0.0)  # Wrist

    # Base MCPs and joints
    lms[INDEX_MCP] = Point(0.45, 0.6, 0.0)
    lms[INDEX_PIP] = Point(0.45, 0.5, 0.0)
    lms[INDEX_TIP] = Point(0.45, 0.3 if fingers_up[0] else 0.55, 0.0)

    lms[MIDDLE_PIP] = Point(0.50, 0.5, 0.0)
    lms[MIDDLE_TIP] = Point(0.50, 0.3 if fingers_up[1] else 0.55, 0.0)

    lms[RING_PIP] = Point(0.55, 0.5, 0.0)
    lms[RING_TIP] = Point(0.55, 0.3 if fingers_up[2] else 0.55, 0.0)

    lms[PINKY_PIP] = Point(0.60, 0.5, 0.0)
    lms[PINKY_TIP] = Point(0.60, 0.3 if fingers_up[3] else 0.55, 0.0)

    # Thumb setup
    lms[THUMB_MCP] = Point(0.35, 0.7, 0.0)
    lms[THUMB_IP] = Point(0.35, 0.6, 0.0)
    if thumb_up:
        lms[THUMB_TIP] = Point(0.35, 0.3, 0.0)  # Pointing straight up
    elif thumb_down:
        lms[THUMB_IP] = Point(0.35, 0.75, 0.0)
        lms[THUMB_TIP] = Point(0.35, 0.85, 0.0)  # Pointing straight down below palm
    elif pinch:
        # Near index tip
        lms[THUMB_TIP] = Point(0.45, lms[INDEX_TIP].y + 0.02, 0.0)
    else:
        # Folded / tucked thumb across palm
        lms[THUMB_TIP] = Point(0.44, 0.63, 0.0)

    return lms


class TestGestureControl(unittest.TestCase):

    # =============================================================
    # GESTURE CLASSIFICATION TESTS
    # =============================================================

    def test_fist_gesture(self):
        lms = create_mock_landmarks(fingers_up=(0, 0, 0, 0), thumb_up=False)
        gesture, _ = classify_gesture(lms)
        self.assertEqual(gesture, "FIST")

    def test_open_palm_gesture(self):
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=True)
        gesture, _ = classify_gesture(lms)
        self.assertEqual(gesture, "OPEN_PALM")

    def test_four_fingers_gesture(self):
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=False)
        gesture, _ = classify_gesture(lms)
        self.assertEqual(gesture, "FOUR_FINGERS")

    def test_mouse_move_gesture(self):
        lms = create_mock_landmarks(fingers_up=(1, 0, 0, 0), thumb_up=False)
        gesture, _ = classify_gesture(lms)
        self.assertEqual(gesture, "MOUSE_MOVE")

    def test_two_finger_scroll_gesture(self):
        lms = create_mock_landmarks(fingers_up=(1, 1, 0, 0), thumb_up=False)
        gesture, _ = classify_gesture(lms)
        self.assertEqual(gesture, "TWO_FINGER_SCROLL")

    def test_thumbs_up_gesture(self):
        lms = create_mock_landmarks(fingers_up=(0, 0, 0, 0), thumb_up=True)
        gesture, _ = classify_gesture(lms)
        self.assertEqual(gesture, "THUMBS_UP")

    def test_thumbs_down_gesture(self):
        lms = create_mock_landmarks(fingers_up=(0, 0, 0, 0), thumb_down=True)
        gesture, _ = classify_gesture(lms)
        self.assertEqual(gesture, "THUMBS_DOWN")

    def test_three_fingers_gesture(self):
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 0), thumb_up=False)
        gesture, _ = classify_gesture(lms)
        self.assertEqual(gesture, "THREE_FINGERS")

    def test_pinch_gesture(self):
        lms = create_mock_landmarks(fingers_up=(1, 0, 0, 0), pinch=True)
        gesture, meta = classify_gesture(lms)
        self.assertEqual(gesture, "PINCH")
        self.assertLess(meta["pinch_distance"], Config.PINCH_THRESHOLD)

    # =============================================================
    # PHASE 1 COMPUTER CONTROL TESTS
    # =============================================================

    def test_fist_hold_timing_and_emergency_stop(self):
        state = SystemState()
        self.assertTrue(state.gesture_control_enabled)
        self.assertFalse(state.is_emergency_stopped)

        t0 = 100.0
        handle_computer_control(None, "FIST", state, (1920, 1080), current_time=t0)
        self.assertFalse(state.is_emergency_stopped)
        self.assertEqual(state.fist_hold_progress, 0.0)

        handle_computer_control(None, "FIST", state, (1920, 1080), current_time=t0 + 0.5)
        self.assertFalse(state.is_emergency_stopped)
        self.assertAlmostEqual(state.fist_hold_progress, 0.5, places=2)

        handle_computer_control(None, "UNKNOWN", state, (1920, 1080), current_time=t0 + 0.6)
        self.assertEqual(state.fist_hold_progress, 0.0)
        self.assertFalse(state.is_emergency_stopped)

        handle_computer_control(None, "FIST", state, (1920, 1080), current_time=t0 + 1.0)
        handle_computer_control(None, "FIST", state, (1920, 1080), current_time=t0 + 2.05)
        self.assertTrue(state.is_emergency_stopped)
        self.assertFalse(state.gesture_control_enabled)

    def test_emergency_recovery_hold_timing(self):
        state = SystemState()
        state.is_emergency_stopped = True
        state.gesture_control_enabled = False

        t0 = 200.0
        handle_computer_control(None, "OPEN_PALM", state, (1920, 1080), current_time=t0)
        self.assertTrue(state.is_emergency_stopped)

        handle_computer_control(None, "OPEN_PALM", state, (1920, 1080), current_time=t0 + 1.0)
        self.assertTrue(state.is_emergency_stopped)
        self.assertAlmostEqual(state.emergency_recovery_progress, 0.5, places=2)

        handle_computer_control(None, "MOUSE_MOVE", state, (1920, 1080), current_time=t0 + 1.2)
        self.assertEqual(state.emergency_recovery_progress, 0.0)
        self.assertTrue(state.is_emergency_stopped)

        handle_computer_control(None, "OPEN_PALM", state, (1920, 1080), current_time=t0 + 2.0)
        handle_computer_control(None, "OPEN_PALM", state, (1920, 1080), current_time=t0 + 4.05)
        self.assertFalse(state.is_emergency_stopped)
        self.assertTrue(state.gesture_control_enabled)

    def test_open_palm_pause_hold_timing(self):
        state = SystemState()
        self.assertTrue(state.gesture_control_enabled)

        t0 = 300.0
        handle_computer_control(None, "OPEN_PALM", state, (1920, 1080), current_time=t0)
        self.assertTrue(state.gesture_control_enabled)

        handle_computer_control(None, "OPEN_PALM", state, (1920, 1080), current_time=t0 + 0.75)
        self.assertTrue(state.gesture_control_enabled)
        self.assertAlmostEqual(state.open_palm_hold_progress, 0.5, places=2)

        handle_computer_control(None, "UNKNOWN", state, (1920, 1080), current_time=t0 + 0.8)
        self.assertEqual(state.open_palm_hold_progress, 0.0)
        self.assertTrue(state.gesture_control_enabled)

        handle_computer_control(None, "OPEN_PALM", state, (1920, 1080), current_time=t0 + 1.0)
        handle_computer_control(None, "OPEN_PALM", state, (1920, 1080), current_time=t0 + 2.55)
        self.assertFalse(state.gesture_control_enabled)

    @patch("actions.computer_control.pyautogui.moveTo")
    @patch("actions.computer_control.pyautogui.click")
    def test_pinch_mouse_freeze_behavior(self, mock_click, mock_move_to):
        state = SystemState()
        lms_move = create_mock_landmarks(fingers_up=(1, 0, 0, 0))
        
        handle_computer_control(lms_move, "MOUSE_MOVE", state, (1920, 1080), current_time=400.0)
        mock_move_to.assert_called()
        prev_move_calls = mock_move_to.call_count
        
        lms_pinch = create_mock_landmarks(fingers_up=(1, 0, 0, 0), pinch=True)
        lms_pinch[INDEX_TIP] = Point(0.6, 0.3, 0.0)
        lms_pinch[THUMB_TIP] = Point(0.6, 0.32, 0.0)
        
        handle_computer_control(lms_pinch, "PINCH", state, (1920, 1080), current_time=400.1)
        mock_click.assert_called_once()
        self.assertTrue(state.pinch_active)
        self.assertEqual(mock_move_to.call_count, prev_move_calls)

        handle_computer_control(lms_pinch, "PINCH", state, (1920, 1080), current_time=400.2)
        self.assertEqual(mock_click.call_count, 1)
        self.assertEqual(mock_move_to.call_count, prev_move_calls)

        handle_computer_control(lms_move, "MOUSE_MOVE", state, (1920, 1080), current_time=400.5)
        self.assertFalse(state.pinch_active)
        self.assertGreater(mock_move_to.call_count, prev_move_calls)

    @patch("actions.computer_control.pyautogui.scroll")
    def test_two_finger_scroll_sensitivity_and_deadzone(self, mock_scroll):
        state = SystemState()
        lms = create_mock_landmarks(fingers_up=(1, 1, 0, 0))
        
        handle_computer_control(lms, "TWO_FINGER_SCROLL", state, (1920, 1080), current_time=500.0)
        self.assertIsNotNone(state.previous_scroll_y)
        mock_scroll.assert_not_called()

        lms[INDEX_TIP] = Point(0.45, 0.295, 0.0)
        lms[MIDDLE_TIP] = Point(0.50, 0.295, 0.0)
        handle_computer_control(lms, "TWO_FINGER_SCROLL", state, (1920, 1080), current_time=500.05)
        mock_scroll.assert_not_called()

        lms[INDEX_TIP] = Point(0.45, 0.25, 0.0)
        lms[MIDDLE_TIP] = Point(0.50, 0.25, 0.0)
        handle_computer_control(lms, "TWO_FINGER_SCROLL", state, (1920, 1080), current_time=500.10)
        mock_scroll.assert_called()
        scroll_val = mock_scroll.call_args[0][0]
        self.assertGreater(scroll_val, 20)
        self.assertLessEqual(scroll_val, Config.SCROLL_MAX_STEP)

    @patch("actions.computer_control.take_screenshot")
    def test_screenshot_verification_success_and_failure(self, mock_take_screenshot):
        state = SystemState()
        lms = create_mock_landmarks(fingers_up=(0, 0, 0, 0), thumb_up=True)

        t0 = 600.0
        handle_computer_control(lms, "THUMBS_UP", state, (1920, 1080), current_time=t0)
        mock_take_screenshot.assert_not_called()

        mock_take_screenshot.return_value = (True, "screenshots/screenshot_test.png")
        handle_computer_control(lms, "THUMBS_UP", state, (1920, 1080), current_time=t0 + 0.45)
        mock_take_screenshot.assert_called_once()
        self.assertIn("Screenshot Saved", state.get_status())

        state2 = SystemState()
        mock_take_screenshot.reset_mock()
        mock_take_screenshot.return_value = (False, "Screenshot file is missing or empty")
        handle_computer_control(lms, "THUMBS_UP", state2, (1920, 1080), current_time=t0)
        handle_computer_control(lms, "THUMBS_UP", state2, (1920, 1080), current_time=t0 + 0.45)
        self.assertIn("Screenshot FAILED", state2.get_status())

    # =============================================================
    # 4-WAY MODE CYCLING TEST
    # =============================================================

    def test_4way_mode_cycling(self):
        state = SystemState(mode="COMPUTER_CONTROL")
        self.assertEqual(state.current_mode, "COMPUTER_CONTROL")
        
        state.cycle_mode()
        self.assertEqual(state.current_mode, "MEDIA_CONTROL")
        
        state.cycle_mode()
        self.assertEqual(state.current_mode, "APPLICATION_CONTROL")
        
        state.cycle_mode()
        self.assertEqual(state.current_mode, "PRESENTATION_CONTROL")
        
        state.cycle_mode()
        self.assertEqual(state.current_mode, "COMPUTER_CONTROL")

    # =============================================================
    # PHASE 2 MEDIA CONTROL TESTS
    # =============================================================

    @patch("actions.media_control.pyautogui.press")
    def test_media_volume_accumulation_and_remainder(self, mock_press):
        state = SystemState(mode="MEDIA_CONTROL")
        lms = create_mock_landmarks(fingers_up=(0, 0, 0, 0), thumb_up=True)
        lms[THUMB_TIP] = Point(0.35, 0.50, 0.0)

        handle_media_control(lms, "THUMBS_UP", state, current_time=800.0)
        self.assertIsNotNone(state.volume_prev_y)
        mock_press.assert_not_called()

        lms[THUMB_TIP] = Point(0.35, 0.462, 0.0)
        handle_media_control(lms, "THUMBS_UP", state, current_time=800.05)
        self.assertEqual(mock_press.call_count, 2)
        mock_press.assert_called_with("volumeup")
        self.assertAlmostEqual(state.volume_accumulator, -0.008, places=3)

    @patch("actions.media_control.pyautogui.press")
    def test_media_volume_deadzone_and_stationary(self, mock_press):
        state = SystemState(mode="MEDIA_CONTROL")
        lms = create_mock_landmarks(fingers_up=(0, 0, 0, 0), thumb_up=True)
        lms[THUMB_TIP] = Point(0.35, 0.50, 0.0)

        handle_media_control(lms, "THUMBS_UP", state, current_time=810.0)
        
        lms[THUMB_TIP] = Point(0.35, 0.496, 0.0)
        handle_media_control(lms, "THUMBS_UP", state, current_time=810.05)
        mock_press.assert_not_called()
        self.assertEqual(state.volume_last_steps, 0)

    @patch("actions.media_control.pyautogui.press")
    def test_media_mute_control(self, mock_press):
        state = SystemState(mode="MEDIA_CONTROL")
        lms = create_mock_landmarks(fingers_up=(0, 0, 0, 0), thumb_down=True)

        handle_media_control(lms, "THUMBS_DOWN", state, current_time=900.0)
        mock_press.assert_called_once_with("volumemute")
        self.assertTrue(state.mute_active)

        mock_press.reset_mock()
        handle_media_control(lms, "THUMBS_DOWN", state, current_time=900.1)
        mock_press.assert_not_called()

        handle_media_control(None, "NONE", state, current_time=900.5)
        self.assertFalse(state.mute_active)

    @patch("actions.media_control.pyautogui.press")
    def test_media_play_pause_hold(self, mock_press):
        state = SystemState(mode="MEDIA_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=True)

        t0 = 1000.0
        handle_media_control(lms, "OPEN_PALM", state, current_time=t0)
        mock_press.assert_not_called()

        handle_media_control(lms, "OPEN_PALM", state, current_time=t0 + 0.35)
        mock_press.assert_not_called()
        self.assertAlmostEqual(state.media_play_pause_hold_progress, 0.5, places=2)

        handle_media_control(lms, "OPEN_PALM", state, current_time=t0 + 1.0)
        handle_media_control(lms, "OPEN_PALM", state, current_time=t0 + 1.75)
        mock_press.assert_called_once_with("playpause")
        self.assertTrue(state.media_play_pause_triggered)

    @patch("actions.media_control.pyautogui.press")
    def test_media_three_finger_swipe(self, mock_press):
        state = SystemState(mode="MEDIA_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 0))
        lms[INDEX_TIP] = Point(0.50, 0.3, 0.0)
        lms[MIDDLE_TIP] = Point(0.50, 0.3, 0.0)
        lms[RING_TIP] = Point(0.50, 0.3, 0.0)

        handle_media_control(lms, "THREE_FINGERS", state, current_time=1100.0)
        self.assertAlmostEqual(state.media_swipe_start_x, 0.50, places=3)
        mock_press.assert_not_called()

        # Swipe Right -> nexttrack
        lms[INDEX_TIP] = Point(0.60, 0.3, 0.0)
        lms[MIDDLE_TIP] = Point(0.60, 0.3, 0.0)
        lms[RING_TIP] = Point(0.60, 0.3, 0.0)
        handle_media_control(lms, "THREE_FINGERS", state, current_time=1100.10)
        mock_press.assert_called_once_with("nexttrack")

    # =============================================================
    # PHASE 3 APPLICATION & WINDOW CONTROL TESTS (GESTURE SESSION)
    # =============================================================

    @patch("actions.application_control.pyautogui.hotkey")
    def test_four_finger_temporal_stabilization_and_swipe_right(self, mock_hotkey):
        """Require 3 stable frames to initiate session, then lock anchor and trigger Alt+Tab on swipe right."""
        state = SystemState(mode="APPLICATION_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=False) # FOUR_FINGERS
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]:
            lms[idx] = Point(0.40, 0.3, 0.0)

        # Frame 1: count = 1 -> STABILIZING
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1200.00)
        self.assertEqual(state.app_session_state, "STABILIZING")
        self.assertIsNone(state.app_session_anchor_x)

        # Frame 2: count = 2 -> STABILIZING
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1200.03)
        self.assertEqual(state.app_session_state, "STABILIZING")

        # Frame 3: count = 3 -> ACTIVE, Anchor locked to 0.40
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1200.06)
        self.assertEqual(state.app_session_state, "ACTIVE")
        self.assertAlmostEqual(state.app_session_anchor_x, 0.40, places=3)
        mock_hotkey.assert_not_called()

        # Frame 4: Movement to x = 0.43 (delta = +0.03 < 0.060 threshold)
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]:
            lms[idx] = Point(0.43, 0.3, 0.0)
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1200.09)
        self.assertAlmostEqual(state.app_session_anchor_x, 0.40, places=3)
        self.assertEqual(state.app_session_state, "ACTIVE")
        mock_hotkey.assert_not_called()

        # Frame 5: Movement to x = 0.47 (delta = +0.07 >= 0.060 threshold) -> Trigger Alt+Tab!
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]:
            lms[idx] = Point(0.47, 0.3, 0.0)
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1200.12)
        mock_hotkey.assert_called_once_with("alt", "tab")
        self.assertEqual(state.app_session_state, "TRIGGERED")

        # Frame 6: Further movement does NOT duplicate trigger
        mock_hotkey.reset_mock()
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]:
            lms[idx] = Point(0.52, 0.3, 0.0)
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1200.15)
        mock_hotkey.assert_not_called()

    @patch("actions.application_control.pyautogui.hotkey")
    def test_four_finger_swipe_left(self, mock_hotkey):
        """Four fingers swiping left triggers Alt+Shift+Tab."""
        state = SystemState(mode="APPLICATION_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=False)
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]:
            lms[idx] = Point(0.50, 0.3, 0.0)

        # 3 frames to activate session
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1210.00)
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1210.03)
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1210.06)
        self.assertEqual(state.app_session_state, "ACTIVE")

        # Move left to 0.43 (delta = -0.07 <= -0.060 threshold) -> Alt+Shift+Tab
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]:
            lms[idx] = Point(0.43, 0.3, 0.0)
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1210.09)
        mock_hotkey.assert_called_once_with("alt", "shift", "tab")
        self.assertEqual(state.app_session_state, "TRIGGERED")

    @patch("actions.application_control.pyautogui.hotkey")
    def test_three_finger_window_control(self, mock_hotkey):
        """Three fingers move down -> Win+Down (minimize); move up -> Win+Up (maximize)."""
        state = SystemState(mode="APPLICATION_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 0))
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP]:
            lms[idx] = Point(0.50, 0.40, 0.0)

        # 3 frames to activate session at anchor y = 0.40
        handle_application_control(lms, "THREE_FINGERS", state, current_time=1300.00)
        handle_application_control(lms, "THREE_FINGERS", state, current_time=1300.03)
        handle_application_control(lms, "THREE_FINGERS", state, current_time=1300.06)
        self.assertEqual(state.app_session_state, "ACTIVE")
        self.assertAlmostEqual(state.app_session_anchor_y, 0.40, places=3)

        # Hand moves DOWN to y = 0.47 (delta_y = +0.07 >= 0.060 threshold) -> Win+Down
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP]:
            lms[idx] = Point(0.50, 0.47, 0.0)
        handle_application_control(lms, "THREE_FINGERS", state, current_time=1300.09)
        mock_hotkey.assert_called_once_with("win", "down")
        self.assertEqual(state.app_session_state, "TRIGGERED")

        # Release past grace period (0.3s) -> Re-arm session
        handle_application_control(None, "NONE", state, current_time=1300.40)
        self.assertEqual(state.app_session_state, "IDLE")
        self.assertIsNone(state.app_session_gesture)

        # Upward motion: 3 frames at anchor y = 0.50
        mock_hotkey.reset_mock()
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP]:
            lms[idx] = Point(0.50, 0.50, 0.0)
        handle_application_control(lms, "THREE_FINGERS", state, current_time=1301.00)
        handle_application_control(lms, "THREE_FINGERS", state, current_time=1301.03)
        handle_application_control(lms, "THREE_FINGERS", state, current_time=1301.06)
        self.assertEqual(state.app_session_state, "ACTIVE")

        # Hand moves UP to y = 0.43 (delta_y = -0.07 <= -0.060 threshold) -> Win+Up
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP]:
            lms[idx] = Point(0.50, 0.43, 0.0)
        handle_application_control(lms, "THREE_FINGERS", state, current_time=1301.09)
        mock_hotkey.assert_called_once_with("win", "up")
        self.assertEqual(state.app_session_state, "TRIGGERED")

    @patch("actions.application_control.pyautogui.hotkey")
    def test_open_palm_dominant_axis_desktop_and_switcher(self, mock_hotkey):
        """Open palm disambiguates dominant axis (Vertical -> Desktop, Horizontal -> App Switcher)."""
        state = SystemState(mode="APPLICATION_CONTROL")
        
        # 1. Vertical motion: Anchor at (0.50, 0.40)
        lms_p = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=True)
        for idx in [WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP]:
            lms_p[idx] = Point(0.50, 0.40, 0.0)

        handle_application_control(lms_p, "OPEN_PALM", state, current_time=1400.00)
        handle_application_control(lms_p, "OPEN_PALM", state, current_time=1400.03)
        handle_application_control(lms_p, "OPEN_PALM", state, current_time=1400.06)
        self.assertEqual(state.app_session_state, "ACTIVE")

        # Move downward: (0.51, 0.48) -> |dy|=0.08 > |dx|=0.01 -> Axis locked to VERTICAL -> Win+D
        for idx in [WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP]:
            lms_p[idx] = Point(0.51, 0.48, 0.0)
        handle_application_control(lms_p, "OPEN_PALM", state, current_time=1400.09)
        self.assertEqual(state.app_session_axis, "VERTICAL")
        mock_hotkey.assert_called_once_with("win", "d")
        self.assertEqual(state.app_session_state, "TRIGGERED")

        # Release past grace period
        handle_application_control(None, "NONE", state, current_time=1400.40)

        # 2. Horizontal motion: Anchor at (0.40, 0.50)
        mock_hotkey.reset_mock()
        for idx in [WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP]:
            lms_p[idx] = Point(0.40, 0.50, 0.0)
        handle_application_control(lms_p, "OPEN_PALM", state, current_time=1401.00)
        handle_application_control(lms_p, "OPEN_PALM", state, current_time=1401.03)
        handle_application_control(lms_p, "OPEN_PALM", state, current_time=1401.06)

        # Move sideways: (0.48, 0.51) -> |dx|=0.08 > |dy|=0.01 -> Axis locked to HORIZONTAL -> Alt+Tab
        for idx in [WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP]:
            lms_p[idx] = Point(0.48, 0.51, 0.0)
        handle_application_control(lms_p, "OPEN_PALM", state, current_time=1401.09)
        self.assertEqual(state.app_session_axis, "HORIZONTAL")
        mock_hotkey.assert_called_once_with("alt", "tab")
        self.assertEqual(state.app_session_state, "TRIGGERED")

    @patch("actions.application_control.pyautogui.hotkey")
    def test_dropout_grace_period_protects_active_session(self, mock_hotkey):
        """A 2-frame tracking drop within 250ms does NOT reset the anchor or destroy the active session."""
        state = SystemState(mode="APPLICATION_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=False)
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]:
            lms[idx] = Point(0.40, 0.3, 0.0)

        # 3 frames to activate session at anchor = 0.40
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1500.00)
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1500.03)
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1500.06)
        self.assertEqual(state.app_session_state, "ACTIVE")
        self.assertAlmostEqual(state.app_session_anchor_x, 0.40, places=3)

        # 2 frames of dropped detection (NONE / UNKNOWN) at t = 1500.09, 1500.12 (within 250ms grace)
        handle_application_control(None, "UNKNOWN", state, current_time=1500.09)
        handle_application_control(None, "NONE", state, current_time=1500.12)
        # Anchor and session remain intact!
        self.assertEqual(state.app_session_gesture, "FOUR_FINGERS")
        self.assertAlmostEqual(state.app_session_anchor_x, 0.40, places=3)

        # Hand re-appears at x = 0.48 at t = 1500.15 -> delta_x = +0.08 -> triggers Alt+Tab!
        for idx in [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]:
            lms[idx] = Point(0.48, 0.3, 0.0)
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1500.15)
        mock_hotkey.assert_called_once_with("alt", "tab")
        self.assertEqual(state.app_session_state, "TRIGGERED")

    @patch("actions.application_control.pyautogui.hotkey")
    def test_emergency_stop_and_pause_in_app_mode(self, mock_hotkey):
        """Emergency Stop and Paused state must block all application actions."""
        state = SystemState(mode="APPLICATION_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=False)

        # 1. Trigger Emergency Stop via 1.0s Fist hold
        handle_application_control(None, "FIST", state, current_time=1600.0)
        handle_application_control(None, "FIST", state, current_time=1601.1)
        self.assertTrue(state.is_emergency_stopped)

        # 2. While stopped, application actions are blocked
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1601.5)
        mock_hotkey.assert_not_called()

        # 3. Recover via 2.0s Open Palm hold
        handle_application_control(None, "OPEN_PALM", state, current_time=1602.0)
        handle_application_control(None, "OPEN_PALM", state, current_time=1604.1)
        self.assertFalse(state.is_emergency_stopped)
        self.assertTrue(state.gesture_control_enabled)

        # 4. Set state to Paused -> application actions are blocked
        state.gesture_control_enabled = False
        handle_application_control(lms, "FOUR_FINGERS", state, current_time=1605.0)
        mock_hotkey.assert_not_called()

    # =============================================================
    # PRESERVED PRESENTATION CONTROL TESTS
    # =============================================================

    @patch("actions.presentation_control.pyautogui.press")
    def test_presentation_control_preserved(self, mock_press):
        from actions.presentation_control import handle_presentation_control
        state = SystemState(mode="PRESENTATION_CONTROL")
        
        # 4 fingers -> Next Slide
        lms_4 = create_mock_landmarks(fingers_up=(1, 1, 1, 1))
        handle_presentation_control(lms_4, "OPEN_PALM", state, current_time=1700.0)
        mock_press.assert_called_with("right")

        # 0 fingers (Fist) -> Exit Slideshow (esc) after cooldown
        lms_0 = create_mock_landmarks(fingers_up=(0, 0, 0, 0))
        handle_presentation_control(lms_0, "FIST", state, current_time=1702.0)
        mock_press.assert_called_with("esc")


    @patch("actions.computer_control.pyautogui.moveTo")
    def test_open_palm_pause_toggles_only_once_per_hold(self, mock_move):
        state = SystemState(mode="COMPUTER_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=True)

        handle_computer_control(lms, "OPEN_PALM", state, (1920, 1080), current_time=1800.0)
        handle_computer_control(lms, "OPEN_PALM", state, (1920, 1080), current_time=1801.6)
        self.assertFalse(state.gesture_control_enabled)
        handle_computer_control(lms, "OPEN_PALM", state, (1920, 1080), current_time=1803.5)
        self.assertFalse(state.gesture_control_enabled)

        handle_computer_control(None, "NONE", state, (1920, 1080), current_time=1803.6)
        handle_computer_control(lms, "OPEN_PALM", state, (1920, 1080), current_time=1804.0)
        handle_computer_control(lms, "OPEN_PALM", state, (1920, 1080), current_time=1805.6)
        self.assertTrue(state.gesture_control_enabled)

    @patch("actions.presentation_control.pyautogui.press")
    def test_presentation_actions_respect_pause_and_emergency_stop(self, mock_press):
        from actions.presentation_control import handle_presentation_control
        state = SystemState(mode="PRESENTATION_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=True)

        state.gesture_control_enabled = False
        handle_presentation_control(lms, "OPEN_PALM", state, current_time=1900.0)
        mock_press.assert_not_called()

        state.gesture_control_enabled = True
        state.trigger_emergency_stop()
        handle_presentation_control(lms, "OPEN_PALM", state, current_time=1901.0)
        mock_press.assert_not_called()
        self.assertTrue(state.is_emergency_stopped)

    @patch("actions.presentation_control.pyautogui.press")
    def test_presentation_gesture_triggers_once_until_release(self, mock_press):
        from actions.presentation_control import handle_presentation_control
        state = SystemState(mode="PRESENTATION_CONTROL")
        lms = create_mock_landmarks(fingers_up=(1, 1, 1, 1), thumb_up=True)

        handle_presentation_control(lms, "OPEN_PALM", state, current_time=2000.0)
        handle_presentation_control(lms, "OPEN_PALM", state, current_time=2002.0)
        self.assertEqual(mock_press.call_count, 1)

        handle_presentation_control(None, "NONE", state, current_time=2002.1)
        handle_presentation_control(lms, "OPEN_PALM", state, current_time=2004.0)
        self.assertEqual(mock_press.call_count, 2)


if __name__ == "__main__":
    unittest.main()
