"""
Presentation control with shared pause/emergency-stop safeguards.

Gestures:
- Four extended fingers / open palm -> Next slide
- Three extended fingers -> Previous slide
- Two extended fingers -> Start slideshow
- Fist -> Exit slideshow on entry; holding for the configured duration triggers
  the system-wide emergency stop.
"""
import sys
import time
import pyautogui

from core.gestures import get_finger_states
from core.state import Config


def handle_presentation_control(landmarks, gesture, state, current_time=None):
    """Handle presentation gestures while respecting pause and emergency-stop state."""
    if current_time is None:
        current_time = time.time()

    # Emergency stop has priority in every mode. Recovery requires a continuous
    # open-palm hold and no presentation action is sent while stopped.
    if state.is_emergency_stopped:
        if gesture == "OPEN_PALM" and landmarks and len(landmarks) >= 21:
            state.reset_hold_timers(except_timer="emergency_recovery")
            if state.emergency_recovery_start_time is None:
                state.emergency_recovery_start_time = current_time
            elapsed = current_time - state.emergency_recovery_start_time
            state.emergency_recovery_progress = min(
                1.0, elapsed / Config.EMERGENCY_RECOVERY_HOLD_TIME
            )
            if elapsed >= Config.EMERGENCY_RECOVERY_HOLD_TIME:
                state.recover_from_emergency_stop()
        else:
            state.emergency_recovery_start_time = None
            state.emergency_recovery_progress = 0.0
        return

    # Fist hold triggers the same emergency stop used by other modes.
    if gesture == "FIST":
        state.reset_hold_timers(except_timer="fist")
        if state.fist_hold_start_time is None:
            state.fist_hold_start_time = current_time
        elapsed = current_time - state.fist_hold_start_time
        state.fist_hold_progress = min(1.0, elapsed / Config.FIST_HOLD_TIME)

        # Preserve the legacy "fist exits slideshow" behavior once on entry.
        if state.presentation_latched_gesture != "FIST":
            try:
                pyautogui.press("esc")
                state.last_presentation_action_time = current_time
                state.presentation_latched_gesture = "FIST"
                state.set_status("Exit Slideshow", 1.5)
            except pyautogui.FailSafeException:
                state.trigger_emergency_stop()
                return
            except Exception as exc:
                state.set_status(f"Presentation Error: {exc}", 2.0)

        if elapsed >= Config.FIST_HOLD_TIME:
            state.trigger_emergency_stop()
        return
    else:
        state.fist_hold_start_time = None
        state.fist_hold_progress = 0.0

    # A paused system must not send presentation keys.
    if not state.gesture_control_enabled:
        state.presentation_latched_gesture = None
        return

    if not landmarks or len(landmarks) < 21 or gesture in ("NONE", "UNKNOWN"):
        state.presentation_latched_gesture = None
        return

    # Trigger once per continuous gesture; release or a different gesture re-arms it.
    fingers = get_finger_states(landmarks)
    total = sum(fingers)
    if total == 4:
        action_key, action_name = "FOUR_FINGERS", "Next Slide"
    elif total == 3:
        action_key, action_name = "THREE_FINGERS", "Previous Slide"
    elif total == 2:
        action_key, action_name = "TWO_FINGERS", "Start Slideshow"
    else:
        state.presentation_latched_gesture = None
        return

    if state.presentation_latched_gesture == action_key:
        return
    if (current_time - state.last_presentation_action_time) < Config.PRESENTATION_COOLDOWN:
        return

    try:
        if action_key == "FOUR_FINGERS":
            pyautogui.press("right")
        elif action_key == "THREE_FINGERS":
            pyautogui.press("left")
        elif action_key == "TWO_FINGERS":
            if sys.platform == "darwin":
                pyautogui.hotkey("command", "enter")
            else:
                # On this laptop, F5 starts the PowerPoint slideshow from the beginning.
                pyautogui.press("f5")

        state.last_presentation_action_time = current_time
        state.presentation_latched_gesture = action_key
        state.set_status(action_name, 1.5)
    except pyautogui.FailSafeException:
        state.trigger_emergency_stop()
    except Exception as exc:
        state.set_status(f"Presentation Error: {exc}", 2.0)
