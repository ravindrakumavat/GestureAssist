"""
Action handlers for Phase 1 Computer Control Mode:
- Virtual Mouse Movement with pinch freeze protection
- Debounced Left Click with frozen cursor
- Highly responsive proportional Two-Finger Scrolling
- Verified Thumbs-Up Screenshot with absolute path validation
- 1.5s Hold Open Palm Pause / Resume
- 1.0s Hold Fist Emergency Stop with 2.0s Hold Open Palm Recovery
"""
import os
import time
from datetime import datetime
import pyautogui

from core.gestures import INDEX_TIP, MIDDLE_TIP, THUMB_TIP, euclidean_distance
from core.state import Config

# Ensure PyAutoGUI settings are safe and responsive
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.001


def get_screenshots_directory():
    """
    Get the absolute path to the project's screenshots directory.
    """
    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    screenshots_dir = os.path.join(project_dir, "screenshots")
    os.makedirs(screenshots_dir, exist_ok=True)
    return screenshots_dir


def take_screenshot():
    """
    Capture a screenshot and save it to the dedicated screenshots directory
    with a timestamped filename. Verifies that the file was written and non-empty.

    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        screenshots_dir = get_screenshots_directory()
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        filename = f"screenshot_{timestamp}.png"
        filepath = os.path.join(screenshots_dir, filename)

        # Take screenshot and save
        screenshot = pyautogui.screenshot()
        screenshot.save(filepath)

        # Verify file existence and non-zero size
        if os.path.exists(filepath) and os.path.getsize(filepath) > 0:
            return True, f"screenshots/{filename}"
        else:
            return False, "Screenshot file is missing or empty"
    except Exception as e:
        return False, f"Screenshot error: {str(e)}"


def handle_computer_control(landmarks, gesture, state, screen_size, current_time=None):
    """
    Execute computer control actions based on classified gesture and current state.

    Args:
        landmarks: List of MediaPipe landmark objects (or None if no hand detected)
        gesture: Detected gesture name (str)
        state: SystemState instance
        screen_size: tuple (screen_width, screen_height)
        current_time: Optional float timestamp (default time.time())
    """
    if current_time is None:
        current_time = time.time()

    screen_w, screen_h = screen_size

    # -------------------------------------------------------------
    # 1. EMERGENCY STOP STATE & 2-SECOND OPEN PALM RECOVERY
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
            # Gesture was interrupted or dropped before 2.0s
            state.emergency_recovery_start_time = None
            state.emergency_recovery_progress = 0.0

        # While in Emergency Stop, all mouse and computer actions remain blocked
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

    # -------------------------------------------------------------
    # 3. PAUSE / RESUME TRIGGER (OPEN PALM HELD FOR 1.5 SECONDS)
    # -------------------------------------------------------------
    if gesture == "OPEN_PALM":
        state.reset_hold_timers(except_timer="open_palm")
        # A continuous hold may toggle pause/resume only once; release is required to re-arm.
        if not state.open_palm_pause_triggered:
            if state.open_palm_hold_start_time is None:
                state.open_palm_hold_start_time = current_time

            elapsed = current_time - state.open_palm_hold_start_time
            state.open_palm_hold_progress = min(1.0, elapsed / Config.OPEN_PALM_HOLD_TIME)

            if elapsed >= Config.OPEN_PALM_HOLD_TIME:
                state.gesture_control_enabled = not state.gesture_control_enabled
                state.open_palm_pause_triggered = True
                state.open_palm_hold_start_time = None
                state.open_palm_hold_progress = 1.0
                state.reset_mouse_tracking()
                state.previous_scroll_y = None
                status_text = "GESTURE CONTROL: ACTIVE" if state.gesture_control_enabled else "GESTURE CONTROL: PAUSED"
                state.set_status(status_text, 2.0)
        return
    else:
        state.open_palm_hold_start_time = None
        state.open_palm_hold_progress = 0.0
        state.open_palm_pause_triggered = False

    # If gesture control is paused, do not execute any computer actions
    if not state.gesture_control_enabled:
        state.reset_mouse_tracking()
        state.previous_scroll_y = None
        state.reset_hold_timers()
        return

    # If no hand landmarks are available, reset tracking and return
    if not landmarks or len(landmarks) < 21:
        state.reset_mouse_tracking()
        state.previous_scroll_y = None
        state.reset_hold_timers()
        return

    # -------------------------------------------------------------
    # 4. PINCH CLICK (FREEZE CURSOR & PREVENT MOUSE JUMP)
    # -------------------------------------------------------------
    pinch_dist = euclidean_distance(landmarks[THUMB_TIP], landmarks[INDEX_TIP])
    
    if pinch_dist < Config.PINCH_THRESHOLD:
        if not state.pinch_active:
            # Rising edge of pinch detected:
            # 1. Immediately freeze virtual mouse movement
            # 2. Check cooldown and execute click at current frozen cursor position
            if (current_time - state.last_click_time) > Config.CLICK_COOLDOWN:
                try:
                    pyautogui.click()
                    state.last_click_time = current_time
                    state.set_status("Left Click", 0.6)
                except pyautogui.FailSafeException:
                    state.trigger_emergency_stop()
                    state.set_status("FailSafe: Emergency Stop", 3.0)
                    return
                except Exception as e:
                    state.set_status(f"Click Error: {e}", 2.0)
            
            # Latch pinch active to prevent repeated clicks and freeze cursor
            state.pinch_active = True

        # While pinch is active, keep cursor completely frozen (do not move mouse)
        return
    else:
        # Pinch released: allow next pinch click and resume mouse movement
        state.pinch_active = False

    # -------------------------------------------------------------
    # 5. THUMBS-UP SCREENSHOT (WITH STABILITY HOLD & VERIFICATION)
    # -------------------------------------------------------------
    if gesture == "THUMBS_UP":
        state.reset_hold_timers(except_timer="screenshot")
        if not state.screenshot_taken_for_gesture and (current_time - state.last_screenshot_time > Config.SCREENSHOT_COOLDOWN):
            if state.screenshot_hold_start_time is None:
                state.screenshot_hold_start_time = current_time
            
            elapsed = current_time - state.screenshot_hold_start_time
            state.screenshot_hold_progress = min(1.0, elapsed / Config.SCREENSHOT_HOLD_TIME)
            
            if elapsed >= Config.SCREENSHOT_HOLD_TIME:
                try:
                    success, message = take_screenshot()
                    state.screenshot_taken_for_gesture = True
                    state.last_screenshot_time = current_time
                    state.screenshot_hold_start_time = None
                    state.screenshot_hold_progress = 0.0
                    
                    if success:
                        state.set_status(f"Screenshot Saved\n{message}", 3.0)
                    else:
                        state.set_status("Screenshot FAILED", 3.0)
                except pyautogui.FailSafeException:
                    state.trigger_emergency_stop()
                    return
                except Exception as e:
                    state.set_status("Screenshot FAILED", 3.0)
        return
    else:
        state.screenshot_taken_for_gesture = False
        state.screenshot_hold_start_time = None
        state.screenshot_hold_progress = 0.0

    # -------------------------------------------------------------
    # 6. TWO-FINGER RESPONSIVE SCROLL
    # -------------------------------------------------------------
    if gesture == "TWO_FINGER_SCROLL":
        # Midpoint between index (8) and middle (12) fingertips
        mid_y = (landmarks[INDEX_TIP].y + landmarks[MIDDLE_TIP].y) / 2.0

        if state.previous_scroll_y is not None:
            delta_y = mid_y - state.previous_scroll_y
            
            # In camera coordinates, moving up means delta_y < 0 -> scroll UP (+)
            # moving down means delta_y > 0 -> scroll DOWN (-)
            if abs(delta_y) >= Config.SCROLL_DEADZONE:
                raw_scroll = -delta_y * Config.SCROLL_SENSITIVITY
                # Clamp to avoid runaway scroll jumps
                clamped_scroll = int(max(-Config.SCROLL_MAX_STEP, min(Config.SCROLL_MAX_STEP, raw_scroll)))
                
                if clamped_scroll != 0:
                    try:
                        pyautogui.scroll(clamped_scroll)
                        state.previous_scroll_y = mid_y
                    except pyautogui.FailSafeException:
                        state.trigger_emergency_stop()
                        return
                    except Exception as e:
                        state.set_status(f"Scroll Error: {e}", 2.0)
        else:
            state.previous_scroll_y = mid_y
            
        # While scrolling, do not move mouse
        state.reset_mouse_tracking()
        return
    else:
        state.previous_scroll_y = None

    # -------------------------------------------------------------
    # 7. VIRTUAL MOUSE MOVEMENT (INDEX FINGER EXTENDED)
    # -------------------------------------------------------------
    if gesture == "MOUSE_MOVE":
        index_landmark = landmarks[INDEX_TIP]
        
        # Frame margin bounding box normalization
        norm_x = (index_landmark.x - Config.MARGIN_X) / (1.0 - 2.0 * Config.MARGIN_X)
        norm_y = (index_landmark.y - Config.MARGIN_Y) / (1.0 - 2.0 * Config.MARGIN_Y)
        
        # Clamp to [0.0, 1.0]
        norm_x = max(0.0, min(1.0, norm_x))
        norm_y = max(0.0, min(1.0, norm_y))
        
        target_x = norm_x * screen_w
        target_y = norm_y * screen_h

        # Exponential moving average smoothing
        if state.mouse_x is None or state.mouse_y is None:
            state.mouse_x = target_x
            state.mouse_y = target_y
        else:
            alpha = Config.SMOOTHING_FACTOR
            state.mouse_x = state.mouse_x + alpha * (target_x - state.mouse_x)
            state.mouse_y = state.mouse_y + alpha * (target_y - state.mouse_y)

        final_x = int(max(0, min(screen_w - 1, state.mouse_x)))
        final_y = int(max(0, min(screen_h - 1, state.mouse_y)))

        try:
            pyautogui.moveTo(final_x, final_y)
        except pyautogui.FailSafeException:
            state.trigger_emergency_stop()
            state.set_status("FailSafe: Emergency Stop", 3.0)
            return
        except Exception as e:
            state.set_status(f"Mouse Error: {e}", 2.0)
    else:
        state.reset_mouse_tracking()
