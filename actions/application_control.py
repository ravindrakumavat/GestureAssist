"""
Action handler for Phase 3: Application & Window Control Mode
Built with a robust Gesture Session Architecture:
- Separation of Gesture Recognition from Movement Tracking
- Temporal Gesture Stabilization (~100ms)
- Fixed Reference Anchor Locking (Centroid-based)
- Tracking Dropout Grace Window (250ms)
- Dominant Axis Disambiguation for Open Palm
- Single-Trigger Latching with Hysteresis & Release Re-Arming
- Action Confirmation Logging & Visual Feedback
"""
import sys
import time
from datetime import datetime
import pyautogui

from core.gestures import (
    get_four_finger_center,
    get_three_finger_center,
    get_palm_center
)
from core.state import Config


def _log_action(gesture, delta_str, action_name):
    """Log the requested action with a high-precision timestamp for debugging."""
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    print(f"[{ts}] GESTURE={gesture} {delta_str} ACTION={action_name}", flush=True)


def switch_next_application():
    """Switch to next application (Alt + Tab on Windows)."""
    try:
        if sys.platform == "darwin":
            pyautogui.hotkey("command", "tab")
        else:
            pyautogui.hotkey("alt", "tab")
        _log_action("FOUR_FINGERS", "DIR=RIGHT", "NEXT_APPLICATION")
        return True
    except pyautogui.FailSafeException:
        raise
    except Exception as e:
        print(f"Error in switch_next_application: {e}", flush=True)
        return False

def switch_previous_application():
    """Switch to previous application (Alt + Shift + Tab on Windows)."""
    try:
        if sys.platform == "darwin":
            pyautogui.hotkey("command", "shift", "tab")
        else:
            pyautogui.hotkey("alt", "shift", "tab")
        _log_action("FOUR_FINGERS", "DIR=LEFT", "PREVIOUS_APPLICATION")
        return True
    except pyautogui.FailSafeException:
        raise
    except Exception as e:
        print(f"Error in switch_previous_application: {e}", flush=True)
        return False

def minimize_window():
    """Minimize current active window (Win + Down on Windows)."""
    try:
        if sys.platform == "darwin":
            pyautogui.hotkey("command", "m")
        else:
            pyautogui.hotkey("win", "down")
        _log_action("THREE_FINGERS", "DIR=DOWN", "MINIMIZE_WINDOW")
        return True
    except pyautogui.FailSafeException:
        raise
    except Exception as e:
        print(f"Error in minimize_window: {e}", flush=True)
        return False

def maximize_restore_window():
    """Maximize or restore current active window (Win + Up on Windows)."""
    try:
        if sys.platform == "darwin":
            pyautogui.hotkey("ctrl", "command", "f")
        else:
            pyautogui.hotkey("win", "up")
        _log_action("THREE_FINGERS", "DIR=UP", "MAXIMIZE_WINDOW")
        return True
    except pyautogui.FailSafeException:
        raise
    except Exception as e:
        print(f"Error in maximize_restore_window: {e}", flush=True)
        return False

def show_desktop():
    """Show desktop / toggle desktop view (Win + D on Windows)."""
    try:
        if sys.platform == "darwin":
            pyautogui.hotkey("command", "f3")
        else:
            pyautogui.hotkey("win", "d")
        _log_action("OPEN_PALM", "DIR=DOWN", "SHOW_DESKTOP")
        return True
    except pyautogui.FailSafeException:
        raise
    except Exception as e:
        print(f"Error in show_desktop: {e}", flush=True)
        return False

def open_application_switcher():
    """Open application switcher overview (Alt + Tab on Windows)."""
    try:
        if sys.platform == "darwin":
            pyautogui.hotkey("command", "tab")
        else:
            pyautogui.hotkey("alt", "tab")
        _log_action("OPEN_PALM", "DIR=HORIZONTAL", "APPLICATION_SWITCHER")
        return True
    except pyautogui.FailSafeException:
        raise
    except Exception as e:
        print(f"Error in open_application_switcher: {e}", flush=True)
        return False

def handle_application_control(landmarks, gesture, state, current_time=None):
    """
    Execute application and window control actions based on a robust gesture session model.

    Args:
        landmarks: List of MediaPipe landmark objects (or None if no hand detected)
        gesture: Detected gesture name (str)
        state: SystemState instance
        current_time: Optional float timestamp (default time.time())
    """
    if current_time is None:
        current_time = time.time()

    # -------------------------------------------------------------
    # 1. EMERGENCY STOP STATE & RECOVERY HANDLING
    # -------------------------------------------------------------
    if state.is_emergency_stopped:
        if gesture == "OPEN_PALM":
            state.reset_hold_timers(except_timer="emergency_recovery")
            if state.emergency_recovery_start_time is None:
                state.emergency_recovery_start_time = current_time
            
            elapsed = current_time - state.emergency_recovery_start_time
            state.emergency_recovery_progress = min(1.0, elapsed / Config.EMERGENCY_RECOVERY_HOLD_TIME)
            
            if elapsed >= Config.EMERGENCY_RECOVERY_HOLD_TIME:
                state.recover_from_emergency_stop()
        else:
            state.emergency_recovery_start_time = None
            state.emergency_recovery_progress = 0.0

        # All actions blocked during Emergency Stop
        return

    # -------------------------------------------------------------
    # 2. EMERGENCY STOP TRIGGER (FIST HELD FOR 1.0 SECOND)
    # -------------------------------------------------------------
    if gesture == "FIST":
        state.reset_hold_timers(except_timer="fist")
        if state.fist_hold_start_time is None:
            state.fist_hold_start_time = current_time
        
        elapsed = current_time - state.fist_hold_start_time
        state.fist_hold_progress = min(1.0, elapsed / Config.FIST_HOLD_TIME)
        
        if elapsed >= Config.FIST_HOLD_TIME:
            state.trigger_emergency_stop()
        return
    else:
        state.fist_hold_start_time = None
        state.fist_hold_progress = 0.0

    # If gesture control is paused, do not execute any application actions
    if not state.gesture_control_enabled:
        state.reset_app_state()
        state.reset_hold_timers()
        return

    # -------------------------------------------------------------
    # 3. TRACKING DROPOUT GRACE HANDLING (NO LANDMARKS)
    # -------------------------------------------------------------
    if not landmarks or len(landmarks) < 21:
        # Check grace window before wiping active session
        if state.app_session_gesture is not None:
            if current_time - state.app_last_seen_time > Config.APP_GESTURE_GRACE_TIME:
                state.reset_app_state()
        else:
            state.reset_app_state()
        state.reset_hold_timers()
        return

    # -------------------------------------------------------------
    # 4. REFERENCE POINT EXTRACTION
    # -------------------------------------------------------------
    # Determine the target gesture context
    active_gesture_type = state.app_session_gesture if state.app_session_gesture is not None else gesture

    if active_gesture_type == "FOUR_FINGERS":
        ref_x, ref_y = get_four_finger_center(landmarks)
    elif active_gesture_type == "THREE_FINGERS":
        ref_x, ref_y = get_three_finger_center(landmarks)
    elif active_gesture_type == "OPEN_PALM":
        ref_x, ref_y = get_palm_center(landmarks)
    else:
        ref_x, ref_y = landmarks[0].x, landmarks[0].y

    state.app_session_current_x = ref_x
    state.app_session_current_y = ref_y

    # -------------------------------------------------------------
    # 5. GESTURE SESSION STATE MACHINE
    # -------------------------------------------------------------
    phase3_gestures = ["FOUR_FINGERS", "THREE_FINGERS", "OPEN_PALM"]

    # STEP A: If no active session, perform temporal stabilization
    if state.app_session_gesture is None:
        if gesture in phase3_gestures:
            if gesture == state.app_candidate_gesture:
                state.app_candidate_count += 1
            else:
                state.app_candidate_gesture = gesture
                state.app_candidate_count = 1

            if state.app_candidate_count >= Config.APP_GESTURE_STABILITY_FRAMES:
                # Lock gesture session and establish permanent reference anchor
                state.app_session_gesture = gesture
                state.app_session_anchor_x = ref_x
                state.app_session_anchor_y = ref_y
                state.app_session_dx = 0.0
                state.app_session_dy = 0.0
                state.app_session_state = "ACTIVE"
                state.app_session_axis = "NONE"
                state.app_last_seen_time = current_time
            else:
                state.app_session_state = "STABILIZING"
        else:
            state.app_candidate_gesture = None
            state.app_candidate_count = 0
            state.app_session_state = "IDLE"
        return

    # STEP B: Active session running - track cumulative movement from locked anchor
    if state.app_session_gesture is not None:
        if gesture == state.app_session_gesture:
            state.app_last_seen_time = current_time
        elif current_time - state.app_last_seen_time > Config.APP_GESTURE_GRACE_TIME:
            # Gesture was genuinely changed or released beyond the grace period -> Reset session
            state.reset_app_state()
            return

        # Calculate cumulative displacement from the fixed anchor
        delta_x = ref_x - state.app_session_anchor_x
        delta_y = ref_y - state.app_session_anchor_y
        state.app_session_dx = delta_x
        state.app_session_dy = delta_y

        # Only evaluate triggers if the session is ACTIVE and cooldown has elapsed
        if state.app_session_state == "ACTIVE" and (current_time - state.last_app_action_time > Config.APP_ACTION_COOLDOWN):
            try:
                # --- 1. FOUR FINGERS: Application Switching ---
                if state.app_session_gesture == "FOUR_FINGERS":
                    if delta_x >= Config.APP_SWITCH_SWIPE_THRESHOLD:
                        if switch_next_application():
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Next Application"
                            state.set_status("Next Application", 1.5)
                        else:
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Failed: Next Application"
                            state.set_status("Action failed: Next Application", 2.0)
                    elif delta_x <= -Config.APP_SWITCH_SWIPE_THRESHOLD:
                        if switch_previous_application():
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Previous Application"
                            state.set_status("Previous Application", 1.5)
                        else:
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Failed: Previous Application"
                            state.set_status("Action failed: Previous Application", 2.0)

                # --- 2. THREE FINGERS: Window Minimize / Maximize ---
                elif state.app_session_gesture == "THREE_FINGERS":
                    # Hand moves DOWN (delta_y > 0) -> Minimize
                    if delta_y >= Config.APP_WINDOW_VERTICAL_THRESHOLD:
                        if minimize_window():
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Window Minimized"
                            state.set_status("Window Minimized", 1.5)
                        else:
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Failed: Window Minimized"
                            state.set_status("Action failed: Window Minimized", 2.0)
                    # Hand moves UP (delta_y < 0) -> Maximize
                    elif delta_y <= -Config.APP_WINDOW_VERTICAL_THRESHOLD:
                        if maximize_restore_window():
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Window Maximized"
                            state.set_status("Window Maximized", 1.5)
                        else:
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Failed: Window Maximized"
                            state.set_status("Action failed: Window Maximized", 2.0)

                # --- 3. OPEN PALM: Show Desktop (Down) vs App Switcher (Horizontal) ---
                elif state.app_session_gesture == "OPEN_PALM":
                    # Disambiguate dominant motion axis once movement starts
                    if state.app_session_axis == "NONE":
                        if abs(delta_y) >= abs(delta_x) and abs(delta_y) >= 0.025:
                            state.app_session_axis = "VERTICAL"
                        elif abs(delta_x) > abs(delta_y) and abs(delta_x) >= 0.025:
                            state.app_session_axis = "HORIZONTAL"

                    if state.app_session_axis == "VERTICAL":
                        if delta_y >= Config.APP_SHOW_DESKTOP_THRESHOLD:
                            if show_desktop():
                                state.app_session_state = "TRIGGERED"
                                state.last_app_action_time = current_time
                                state.app_last_action_desc = "Desktop Shown"
                                state.set_status("Desktop Shown", 1.5)
                        else:
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Failed: Desktop Shown"
                            state.set_status("Action failed: Desktop Shown", 2.0)
                    elif state.app_session_axis == "HORIZONTAL":
                        if abs(delta_x) >= Config.APP_SWITCHER_SWIPE_THRESHOLD:
                            if open_application_switcher():
                                state.app_session_state = "TRIGGERED"
                                state.last_app_action_time = current_time
                                state.app_last_action_desc = "Application Switcher"
                                state.set_status("Application Switcher", 1.5)
                        else:
                            state.app_session_state = "TRIGGERED"
                            state.last_app_action_time = current_time
                            state.app_last_action_desc = "Failed: Application Switcher"
                            state.set_status("Action failed: Application Switcher", 2.0)

            except pyautogui.FailSafeException:
                state.trigger_emergency_stop()
                return
            except Exception as e:
                state.set_status(f"App Action Error: {e}", 2.0)
