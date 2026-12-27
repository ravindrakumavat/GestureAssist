"""
Action handler for Phase 2: Media Control Mode
- Volume Up / Down (Accumulated Displacement with Deadzone & Clamping)
- Mute / Unmute (Thumbs Down)
- Play / Pause (Open Palm 0.7s Hold)
- Next / Previous Track (Three Fingers Fixed Reference Swipe State Machine)
- Emergency Stop (Fist 1.0s Hold) & Recovery (Open Palm 2.0s Hold)
"""
import time
import pyautogui

from core.gestures import INDEX_TIP, MIDDLE_TIP, RING_TIP, THUMB_TIP
from core.state import Config


def handle_media_control(landmarks, gesture, state, current_time=None):
    """
    Execute media control actions based on classified gesture and current state.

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

        # All media actions blocked during Emergency Stop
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

    # If gesture control is paused, do not execute any media actions
    if not state.gesture_control_enabled:
        state.reset_media_state()
        state.reset_hold_timers()
        return

    if not landmarks or len(landmarks) < 21:
        state.reset_media_state()
        state.reset_hold_timers()
        return

    # -------------------------------------------------------------
    # 3. PLAY / PAUSE (OPEN PALM HELD FOR 0.7 SECONDS)
    # -------------------------------------------------------------
    if gesture == "OPEN_PALM":
        state.reset_hold_timers(except_timer="media_play_pause")
        if not state.media_play_pause_triggered:
            if state.media_play_pause_hold_start_time is None:
                state.media_play_pause_hold_start_time = current_time
            
            elapsed = current_time - state.media_play_pause_hold_start_time
            state.media_play_pause_hold_progress = min(1.0, elapsed / Config.MEDIA_PLAY_PAUSE_HOLD_TIME)
            
            if elapsed >= Config.MEDIA_PLAY_PAUSE_HOLD_TIME:
                try:
                    pyautogui.press("playpause")
                    state.media_play_pause_triggered = True
                    state.set_status("Play / Pause", 1.5)
                except pyautogui.FailSafeException:
                    state.trigger_emergency_stop()
                    return
                except Exception as e:
                    state.set_status(f"Play/Pause Error: {e}", 2.0)
        return
    else:
        state.media_play_pause_hold_start_time = None
        state.media_play_pause_hold_progress = 0.0
        state.media_play_pause_triggered = False

    # -------------------------------------------------------------
    # 4. VOLUME CONTROL (ACCUMULATED VERTICAL DISPLACEMENT)
    # -------------------------------------------------------------
    if gesture == "THUMBS_UP":
        thumb_y = landmarks[THUMB_TIP].y

        if state.volume_prev_y is not None:
            frame_dy = thumb_y - state.volume_prev_y
            state.volume_last_dy = frame_dy
            state.volume_prev_y = thumb_y

            # Check if frame-to-frame movement exceeds small tremor deadzone
            if abs(frame_dy) >= Config.VOLUME_DEADZONE:
                # Direction reversal check: if accumulator is opposite to active movement, reset accumulator
                if (state.volume_accumulator < 0 and frame_dy > Config.VOLUME_DEADZONE) or \
                   (state.volume_accumulator > 0 and frame_dy < -Config.VOLUME_DEADZONE):
                    state.volume_accumulator = 0.0

                state.volume_accumulator += (frame_dy * Config.VOLUME_SENSITIVITY)
                step_dist = Config.VOLUME_MOVEMENT_PER_STEP

                # Hand moving UP (y decreases, accumulator < 0) -> Volume UP
                if state.volume_accumulator <= -step_dist:
                    num_steps = int(abs(state.volume_accumulator) / step_dist)
                    clamped_steps = min(Config.VOLUME_MAX_STEPS_PER_UPDATE, num_steps)
                    state.volume_last_steps = clamped_steps

                    try:
                        for _ in range(clamped_steps):
                            pyautogui.press("volumeup")
                        # Preserve remainder
                        state.volume_accumulator += (clamped_steps * step_dist)
                        state.set_status(f"Volume Up (+{clamped_steps})", 0.8)
                    except pyautogui.FailSafeException:
                        state.trigger_emergency_stop()
                        return
                    except Exception as e:
                        state.set_status(f"Volume Error: {e}", 2.0)

                # Hand moving DOWN (y increases, accumulator > 0) -> Volume DOWN
                elif state.volume_accumulator >= step_dist:
                    num_steps = int(state.volume_accumulator / step_dist)
                    clamped_steps = min(Config.VOLUME_MAX_STEPS_PER_UPDATE, num_steps)
                    state.volume_last_steps = -clamped_steps

                    try:
                        for _ in range(clamped_steps):
                            pyautogui.press("volumedown")
                        # Preserve remainder
                        state.volume_accumulator -= (clamped_steps * step_dist)
                        state.set_status(f"Volume Down (-{clamped_steps})", 0.8)
                    except pyautogui.FailSafeException:
                        state.trigger_emergency_stop()
                        return
                    except Exception as e:
                        state.set_status(f"Volume Error: {e}", 2.0)
                else:
                    state.volume_last_steps = 0
            else:
                # Stationary hand inside deadzone: do not accumulate or generate events
                state.volume_last_steps = 0
        else:
            # First frame of Thumbs Up: initialize reference anchor
            state.volume_prev_y = thumb_y
            state.volume_accumulator = 0.0
            state.volume_last_steps = 0
            state.volume_last_dy = 0.0
        return
    else:
        state.volume_prev_y = None
        state.volume_accumulator = 0.0
        state.volume_last_steps = 0
        state.volume_last_dy = 0.0

    # -------------------------------------------------------------
    # 5. MUTE / UNMUTE (THUMBS DOWN - SINGLE TRIGGER)
    # -------------------------------------------------------------
    if gesture == "THUMBS_DOWN":
        if not state.mute_active and (current_time - state.last_mute_time > Config.MUTE_COOLDOWN):
            try:
                pyautogui.press("volumemute")
                state.mute_active = True
                state.last_mute_time = current_time
                state.set_status("Mute / Unmute", 1.5)
            except pyautogui.FailSafeException:
                state.trigger_emergency_stop()
                return
            except Exception as e:
                state.set_status(f"Mute Error: {e}", 2.0)
        return
    else:
        state.mute_active = False

    # -------------------------------------------------------------
    # 6. NEXT / PREVIOUS MEDIA (THREE-FINGER FIXED START SWIPE)
    # -------------------------------------------------------------
    if gesture == "THREE_FINGERS":
        # Midpoint of 3 extended fingertips (Index 8, Middle 12, Ring 16)
        center_x = (
            landmarks[INDEX_TIP].x
            + landmarks[MIDDLE_TIP].x
            + landmarks[RING_TIP].x
        ) / 3.0

        # When gesture first begins, record fixed start position
        if state.media_swipe_start_x is None:
            state.media_swipe_start_x = center_x
            state.media_swipe_current_dx = 0.0
            state.media_swipe_triggered = False
            state.media_swipe_state = "ACTIVE"

        # Calculate horizontal displacement from the fixed starting anchor
        delta_x = center_x - state.media_swipe_start_x
        state.media_swipe_current_dx = delta_x

        if not state.media_swipe_triggered:
            state.media_swipe_state = "ACTIVE"
            try:
                # Enforce the configured cooldown between completed track-swipe actions.
                cooldown_ready = (current_time - state.last_media_swipe_time) >= Config.MEDIA_SWIPE_COOLDOWN
                # In mirrored frame: Moving hand RIGHT -> delta_x increases (+) -> Next Track
                if cooldown_ready and delta_x >= Config.MEDIA_SWIPE_THRESHOLD:
                    pyautogui.press("nexttrack")
                    state.media_swipe_triggered = True
                    state.media_swipe_state = "TRIGGERED"
                    state.last_media_swipe_time = current_time
                    state.set_status("Next Track", 1.5)

                # Moving hand LEFT -> delta_x decreases (-) -> Previous Track
                elif cooldown_ready and delta_x <= -Config.MEDIA_SWIPE_THRESHOLD:
                    pyautogui.press("prevtrack")
                    state.media_swipe_triggered = True
                    state.media_swipe_state = "TRIGGERED"
                    state.last_media_swipe_time = current_time
                    state.set_status("Previous Track", 1.5)
            except pyautogui.FailSafeException:
                state.trigger_emergency_stop()
                return
            except Exception as e:
                state.set_status(f"Track Error: {e}", 2.0)
        else:
            state.media_swipe_state = "TRIGGERED"
        return
    else:
        # Re-arm swipe when gesture is released
        state.media_swipe_start_x = None
        state.media_swipe_current_dx = 0.0
        state.media_swipe_triggered = False
        state.media_swipe_state = "WAITING"
