"""
GestureAssist - Gesture Interaction System
Phase 1: Computer Control Mode
Phase 2: Media Control Mode
Phase 3: Application & Window Control Mode (Gesture Session Architecture)
Preserved: Presentation Control Mode
"""
import os
import sys
import time
import cv2
import mediapipe as mp
from mediapipe.tasks.python import vision
import pyautogui

from core.gestures import classify_gesture
from core.state import SystemState, Config
from actions.computer_control import handle_computer_control
from actions.media_control import handle_media_control
from actions.application_control import handle_application_control
from actions.presentation_control import handle_presentation_control

# Ensure PyAutoGUI settings are safe and responsive
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.001

# Hand Landmark Skeleton Connections
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),            # Thumb
    (5, 6), (6, 7), (7, 8),                    # Index
    (9, 10), (10, 11), (11, 12),               # Middle
    (13, 14), (14, 15), (15, 16),              # Ring
    (17, 18), (18, 19), (19, 20),              # Pinky
    (0, 5), (5, 9), (9, 13), (13, 17), (0, 17) # Palm
]

GESTURE_DISPLAY_NAMES = {
    "MOUSE_MOVE": "Mouse Control",
    "PINCH": "Pinch (Click)",
    "TWO_FINGER_SCROLL": "2-Finger Scroll",
    "THUMBS_UP": "Thumbs Up",
    "THUMBS_DOWN": "Thumbs Down (Mute)",
    "THREE_FINGERS": "3 Fingers (Action)",
    "FOUR_FINGERS": "4 Fingers (App Switch)",
    "OPEN_PALM": "Open Palm",
    "FIST": "Fist (Stop)",
    "UNKNOWN": "Waiting...",
    "NONE": "No Hand Detected"
}

MODE_DISPLAY_NAMES = {
    "COMPUTER_CONTROL": "Computer Control Mode",
    "MEDIA_CONTROL": "Media Control Mode",
    "APPLICATION_CONTROL": "Application Control Mode",
    "PRESENTATION_CONTROL": "Presentation Mode"
}


def draw_hand_skeleton(frame, landmarks, w, h):
    """Draw hand landmark points and connections."""
    for start_idx, end_idx in HAND_CONNECTIONS:
        p1 = landmarks[start_idx]
        p2 = landmarks[end_idx]
        x1, y1 = int(p1.x * w), int(p1.y * h)
        x2, y2 = int(p2.x * w), int(p2.y * h)
        cv2.line(frame, (x1, y1), (x2, y2), (0, 255, 150), 2)

    for lm in landmarks:
        cx, cy = int(lm.x * w), int(lm.y * h)
        cv2.circle(frame, (cx, cy), 4, (0, 200, 255), -1)


def draw_hud(frame, state, gesture, fps, w, h):
    """Render the clean, responsive OpenCV UI HUD with hold-progress bars and live debug info."""
    # 1. Top Title Banner
    mode_text = MODE_DISPLAY_NAMES.get(state.current_mode, state.current_mode)
    cv2.rectangle(frame, (0, 0), (w, 40), (20, 20, 20), -1)
    cv2.putText(
        frame,
        f"GestureAssist - {mode_text}",
        (15, 27),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 255),
        2,
        cv2.LINE_AA
    )
    cv2.putText(
        frame,
        f"FPS: {int(fps)}",
        (w - 110, 27),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (200, 200, 200),
        1,
        cv2.LINE_AA
    )

    # 2. Mouse Active Margin Box (Visual aid for Computer Control)
    if state.current_mode == "COMPUTER_CONTROL":
        x_min = int(Config.MARGIN_X * w)
        y_min = int(Config.MARGIN_Y * h)
        x_max = int((1.0 - Config.MARGIN_X) * w)
        y_max = int((1.0 - Config.MARGIN_Y) * h)
        cv2.rectangle(frame, (x_min, y_min), (x_max, y_max), (80, 80, 80), 1)

    # 3. Status Badge
    badge_y = 52
    if state.is_emergency_stopped:
        status_text = "EMERGENCY STOP - Hold Open Palm to Resume"
        badge_color = (0, 0, 210)  # Red
        text_color = (255, 255, 255)
    elif not state.gesture_control_enabled:
        status_text = "GESTURE CONTROL: PAUSED"
        badge_color = (0, 165, 255)  # Amber
        text_color = (20, 20, 20)
    else:
        status_text = "GESTURE CONTROL: ACTIVE"
        badge_color = (0, 180, 70)  # Green
        text_color = (255, 255, 255)

    (tw, th), _ = cv2.getTextSize(status_text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
    cv2.rectangle(frame, (12, badge_y), (24 + tw, badge_y + th + 14), badge_color, -1)
    cv2.putText(
        frame,
        status_text,
        (18, badge_y + th + 6),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        text_color,
        2,
        cv2.LINE_AA
    )

    # 4. Hold Progress Indicator (Recovery, Stop, Pause/Resume, Play/Pause, Screenshot)
    progress_info = None
    if state.is_emergency_stopped and state.emergency_recovery_progress > 0:
        progress_info = ("Resuming Active...", state.emergency_recovery_progress, (0, 220, 0))
    elif not state.is_emergency_stopped and state.fist_hold_progress > 0:
        progress_info = ("Hold Fist to Stop...", state.fist_hold_progress, (0, 0, 230))
    elif not state.is_emergency_stopped and state.open_palm_hold_progress > 0:
        action_desc = "Pause" if state.gesture_control_enabled else "Resume"
        progress_info = (f"Hold Open Palm to {action_desc}...", state.open_palm_hold_progress, (0, 200, 255))
    elif not state.is_emergency_stopped and state.media_play_pause_hold_progress > 0:
        progress_info = ("Hold for Play/Pause...", state.media_play_pause_hold_progress, (0, 220, 120))
    elif not state.is_emergency_stopped and state.screenshot_hold_progress > 0:
        progress_info = ("Capturing Screenshot...", state.screenshot_hold_progress, (255, 200, 0))

    extra_offset = 0
    if progress_info:
        label, prog_val, bar_col = progress_info
        bar_x = 12
        bar_y = badge_y + th + 20
        bar_w = 260
        bar_h = 14
        cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (40, 40, 40), -1)
        fill_w = int(bar_w * prog_val)
        cv2.rectangle(frame, (bar_x, bar_y), (bar_x + fill_w, bar_y + bar_h), bar_col, -1)
        cv2.putText(
            frame,
            f"{label} {int(prog_val * 100)}%",
            (bar_x + bar_w + 10, bar_y + 11),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (220, 220, 220),
            1,
            cv2.LINE_AA
        )
        extra_offset = 24

    # 5. Detected Gesture Badge
    gesture_name = GESTURE_DISPLAY_NAMES.get(gesture, gesture)
    cv2.putText(
        frame,
        f"Gesture: {gesture_name}",
        (18, 125 + extra_offset),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 0),
        2,
        cv2.LINE_AA
    )

    # 6. Real-time Debug HUD in Media / Application Modes or when 'D' is active
    if state.current_mode == "MEDIA_CONTROL":
        debug_lines = []
        if gesture == "THREE_FINGERS" or state.media_swipe_start_x is not None:
            debug_lines.append(f"Swipe dX: {state.media_swipe_current_dx:+.3f} (Thresh: {Config.MEDIA_SWIPE_THRESHOLD:.3f})")
            debug_lines.append(f"Swipe State: {state.media_swipe_state}")
        elif gesture == "THUMBS_UP":
            debug_lines.append(f"Volume dY: {state.volume_last_dy:+.3f} | Accum: {state.volume_accumulator:+.3f}")
            debug_lines.append(f"Volume Steps: {state.volume_last_steps:+d}")

        if debug_lines:
            dbg_y = 150 + extra_offset
            for j, dline in enumerate(debug_lines):
                cv2.putText(
                    frame,
                    dline,
                    (18, dbg_y + j * 20),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.50,
                    (0, 255, 180),
                    1,
                    cv2.LINE_AA
                )
    elif state.current_mode == "APPLICATION_CONTROL" or state.debug_mode_enabled:
        # Comprehensive calibration telemetry for Application Control Mode
        debug_lines = []
        
        # 1. Finger Extension States
        meta = state.finger_states_debug
        f_str = f"I:{meta.get('ext_index','-')} M:{meta.get('ext_middle','-')} R:{meta.get('ext_ring','-')} P:{meta.get('ext_pinky','-')} T:{meta.get('ext_thumb','-')}"
        debug_lines.append(f"Fingers: {f_str}")
        
        # 2. Session Info & Anchors
        sess_name = state.app_session_gesture or "NONE"
        debug_lines.append(f"Session: {sess_name} (Count: {state.app_candidate_count})")
        
        anchor_x_str = f"{state.app_session_anchor_x:.3f}" if state.app_session_anchor_x is not None else "---"
        anchor_y_str = f"{state.app_session_anchor_y:.3f}" if state.app_session_anchor_y is not None else "---"
        curr_x_str = f"{state.app_session_current_x:.3f}" if state.app_session_current_x is not None else "---"
        curr_y_str = f"{state.app_session_current_y:.3f}" if state.app_session_current_y is not None else "---"
        
        debug_lines.append(f"Anchor: ({anchor_x_str}, {anchor_y_str}) | Pos: ({curr_x_str}, {curr_y_str})")
        
        # 3. Displacements & Thresholds
        if sess_name == "FOUR_FINGERS":
            thresh_str = f"Thresh X: {Config.APP_SWITCH_SWIPE_THRESHOLD:.3f}"
        elif sess_name == "THREE_FINGERS":
            thresh_str = f"Thresh Y: {Config.APP_WINDOW_VERTICAL_THRESHOLD:.3f}"
        elif sess_name == "OPEN_PALM":
            thresh_str = f"Thresh Y:{Config.APP_SHOW_DESKTOP_THRESHOLD:.3f} X:{Config.APP_SWITCHER_SWIPE_THRESHOLD:.3f}"
        else:
            thresh_str = f"Thresh: {Config.APP_SWITCH_SWIPE_THRESHOLD:.3f}"
            
        debug_lines.append(f"dX: {state.app_session_dx:+.3f} | dY: {state.app_session_dy:+.3f} ({thresh_str})")
        
        # 4. State & Action
        time_since_last = time.time() - state.last_app_action_time
        cd_rem = max(0.0, Config.APP_ACTION_COOLDOWN - time_since_last)
        cd_str = f" | CD: {cd_rem:.1f}s" if cd_rem > 0 else ""
        
        debug_lines.append(f"Axis: {state.app_session_axis} | State: {state.app_session_state}{cd_str}")
        debug_lines.append(f"Action: {state.app_last_action_desc}")

        if debug_lines:
            dbg_y = 150 + extra_offset
            for j, dline in enumerate(debug_lines):
                cv2.putText(
                    frame,
                    dline,
                    (18, dbg_y + j * 19),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.48,
                    (0, 255, 180),
                    1,
                    cv2.LINE_AA
                )

    # 7. Toast / Temporary Status Notification (Handles multi-line messages)
    toast = state.get_status()
    if toast:
        lines = toast.strip().split("\n")
        line_height = 24
        toast_y = h - 25 - (len(lines) - 1) * line_height
        
        max_line_w = 0
        for line in lines:
            (lw, _), _ = cv2.getTextSize(line, cv2.FONT_HERSHEY_SIMPLEX, 0.60, 2)
            if lw > max_line_w:
                max_line_w = lw
                
        cv2.rectangle(
            frame,
            (15, toast_y - 20),
            (30 + max_line_w, h - 15),
            (30, 30, 30),
            -1
        )
        cv2.rectangle(
            frame,
            (15, toast_y - 20),
            (30 + max_line_w, h - 15),
            (0, 220, 255),
            1
        )
        for i, line in enumerate(lines):
            cv2.putText(
                frame,
                line,
                (20, toast_y + i * line_height),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.60,
                (0, 255, 255),
                2,
                cv2.LINE_AA
            )

    # 8. Instructions Overlay (Bottom right panel)
    if state.current_mode == "COMPUTER_CONTROL":
        instructions = [
            "Index = Move Mouse",
            "Pinch = Click (Freezes Cursor)",
            "2 Fingers = Scroll",
            "Thumbs Up = Screenshot",
            "Open Palm (Hold 1.5s) = Pause",
            "Fist (Hold 1.0s) = Stop",
            "D = Toggle Telemetry",
            "M = Switch Mode",
            "Q = Quit"
        ]
    elif state.current_mode == "MEDIA_CONTROL":
        instructions = [
            "Thumbs Up + Up/Down = Volume",
            "Thumbs Down = Mute / Unmute",
            "Open Palm (Hold 0.7s) = Play/Pause",
            "3 Fingers Swipe = Prev / Next",
            "Fist (Hold 1.0s) = Stop",
            "D = Toggle Telemetry",
            "M = Switch Mode",
            "Q = Quit"
        ]
    elif state.current_mode == "APPLICATION_CONTROL":
        instructions = [
            "4 Fingers L/R = Switch App",
            "3 Fingers Up = Maximize",
            "3 Fingers Down = Minimize",
            "Open Palm Down = Show Desktop",
            "Open Palm L/R = App Switcher",
            "Fist (Hold 1.0s) = Stop",
            "D = Toggle Telemetry",
            "M = Switch Mode",
            "Q = Quit"
        ]
    else:  # PRESENTATION_CONTROL
        instructions = [
            "Open Palm = Next Slide",
            "3 Fingers = Prev Slide",
            "2 Fingers = Start Show",
            "Fist = Exit Show",
            "D = Toggle Telemetry",
            "M = Switch Mode",
            "Q = Quit"
        ]

    panel_x = w - 280
    panel_y = h - (len(instructions) * 19 + 25)
    cv2.rectangle(frame, (panel_x - 10, panel_y - 10), (w - 10, h - 10), (20, 20, 20), -1)
    cv2.rectangle(frame, (panel_x - 10, panel_y - 10), (w - 10, h - 10), (80, 80, 80), 1)

    for i, inst in enumerate(instructions):
        cv2.putText(
            frame,
            inst,
            (panel_x, panel_y + 14 + i * 19),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.40,
            (220, 220, 220),
            1,
            cv2.LINE_AA
        )


def main():
    # Model path resolution
    model_path = os.path.join(os.path.dirname(__file__), "models/hand_landmarker.task")
    if not os.path.exists(model_path):
        print(f"Error: Model file not found at {model_path}")
        print("Please run: python setup_models.py")
        sys.exit(1)

    # Ensure screenshots folder exists
    os.makedirs("screenshots", exist_ok=True)

    # MediaPipe HandLandmarker Setup
    base_options = mp.tasks.BaseOptions(model_asset_path=model_path)
    options = vision.HandLandmarkerOptions(
        base_options=base_options,
        num_hands=1,
        min_hand_detection_confidence=0.7,
        min_hand_presence_confidence=0.7,
        min_tracking_confidence=0.7
    )
    hand_landmarker = vision.HandLandmarker.create_from_options(options)

    # Screen dimensions for coordinate mapping
    screen_size = pyautogui.size()

    # Camera Capture
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("Error: Could not access the webcam (index 0).")
        hand_landmarker.close()
        cap.release()
        sys.exit(1)

    state = SystemState(mode="COMPUTER_CONTROL")
    prev_time = time.time()
    fps = 0.0

    print("==================================================")
    print(" GestureAssist - Gesture-Controlled Interaction")
    print(" Mode: Computer Control (Default)")
    print(" Press 'q' in camera window to quit")
    print(" Press 'm' to cycle modes (Computer -> Media -> Application -> Presentation)")
    print(" Press 'd' to toggle detailed debug telemetry")
    print("==================================================")

    try:
        while True:
            success, frame = cap.read()
            if not success:
                print("Failed to read frame from webcam.")
                break

            # FPS calculation
            current_time = time.time()
            dt = current_time - prev_time
            prev_time = current_time
            if dt > 0:
                fps = 0.9 * fps + 0.1 * (1.0 / dt)

            # Mirror frame horizontally so hand movements match user perspective
            frame = cv2.flip(frame, 1)
            h, w, _ = frame.shape

            # MediaPipe RGB image conversion
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

            # Run Hand Landmark Detection
            detection_result = hand_landmarker.detect(mp_image)

            detected_gesture = "NONE"
            active_landmarks = None

            if detection_result.hand_landmarks:
                active_landmarks = detection_result.hand_landmarks[0]
                draw_hand_skeleton(frame, active_landmarks, w, h)
                detected_gesture, metadata = classify_gesture(active_landmarks, Config.PINCH_THRESHOLD)
                state.finger_states_debug = metadata
            else:
                state.finger_states_debug = {}

            # Dispatch actions based on current mode
            if state.current_mode == "COMPUTER_CONTROL":
                handle_computer_control(
                    landmarks=active_landmarks,
                    gesture=detected_gesture,
                    state=state,
                    screen_size=screen_size,
                    current_time=current_time
                )
            elif state.current_mode == "MEDIA_CONTROL":
                handle_media_control(
                    landmarks=active_landmarks,
                    gesture=detected_gesture,
                    state=state,
                    current_time=current_time
                )
            elif state.current_mode == "APPLICATION_CONTROL":
                handle_application_control(
                    landmarks=active_landmarks,
                    gesture=detected_gesture,
                    state=state,
                    current_time=current_time
                )
            elif state.current_mode == "PRESENTATION_CONTROL":
                handle_presentation_control(
                    landmarks=active_landmarks,
                    gesture=detected_gesture,
                    state=state,
                    current_time=current_time
                )

            state.previous_gesture = detected_gesture

            # Render User Interface HUD
            draw_hud(frame, state, detected_gesture, fps, w, h)

            cv2.imshow("GestureAssist - Gesture Interaction System", frame)

            # Non-blocking key handling
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                print("Exiting application...")
                break
            elif key == ord("m"):
                # Cycle modes: Computer -> Media -> Application -> Presentation -> Computer
                new_mode = state.cycle_mode()
                mode_label = MODE_DISPLAY_NAMES.get(new_mode, new_mode)
                state.set_status(f"Switched to {mode_label}", 2.0)
            elif key == ord("d") or key == ord("D"):
                state.debug_mode_enabled = not state.debug_mode_enabled
                status_text = "Detailed Debug Telemetry: " + ("ENABLED" if state.debug_mode_enabled else "DISABLED")
                state.set_status(status_text, 1.5)
            elif key == 32:  # Spacebar manual pause/resume
                if not state.is_emergency_stopped:
                    state.gesture_control_enabled = not state.gesture_control_enabled
                    state.open_palm_pause_triggered = False
                    status_text = "GESTURE CONTROL: ACTIVE" if state.gesture_control_enabled else "GESTURE CONTROL: PAUSED"
                    state.set_status(status_text, 2.0)
                else:
                    state.set_status("Emergency stop active: hold open palm to recover", 2.0)

    finally:
        try:
            cap.release()
        finally:
            try:
                hand_landmarker.close()
            finally:
                cv2.destroyAllWindows()


if __name__ == "__main__":
    main()