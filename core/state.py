"""
State management and system configuration for the gesture control system.
"""
import time


class Config:
    """Configurable system parameters and thresholds."""
    # Virtual Mouse (Phase 1)
    SMOOTHING_FACTOR = 0.30       # Weight for EMA smoothing (0.1 = smooth/slow, 0.6 = snappy)
    MARGIN_X = 0.15               # Normalized horizontal margin on camera frame
    MARGIN_Y = 0.18               # Normalized vertical margin on camera frame
    
    # Pinch Click (Phase 1)
    PINCH_THRESHOLD = 0.065       # Normalized distance between thumb and index tip
    CLICK_COOLDOWN = 0.35         # Minimum seconds between click triggers
    
    # Two-finger Scrolling (Phase 1)
    SCROLL_DEADZONE = 0.010       # Minimum vertical delta before scroll registers
    SCROLL_SENSITIVITY = 1200.0   # Responsive multiplier for scroll delta
    SCROLL_MAX_STEP = 80          # Maximum scroll ticks per frame
    
    # Timed Hold Durations (Stability & Intentionality)
    OPEN_PALM_HOLD_TIME = 1.5     # Continuous hold duration required to toggle Pause/Resume in Computer Mode
    FIST_HOLD_TIME = 1.0          # Continuous hold duration required to trigger Emergency Stop
    EMERGENCY_RECOVERY_HOLD_TIME = 2.0  # Continuous hold duration to recover from Emergency Stop
    SCREENSHOT_HOLD_TIME = 0.4    # Short stability hold before capturing screenshot
    SCREENSHOT_COOLDOWN = 2.0     # Minimum time between screenshots
    
    # Media Control Mode (Phase 2 - Volume Control)
    VOLUME_MOVEMENT_PER_STEP = 0.015   # Normalized vertical distance per volume step (~15-20 steps per 25% height)
    VOLUME_MAX_STEPS_PER_UPDATE = 6    # Maximum volume steps sent in a single frame update
    VOLUME_DEADZONE = 0.008            # Minimum frame-to-frame displacement to register intentional movement
    VOLUME_SENSITIVITY = 1.0           # Overall volume scaling multiplier
    
    # Media Control Mode (Phase 2 - Swipe & Play/Pause/Mute)
    MEDIA_SWIPE_THRESHOLD = 0.09       # Normalized horizontal displacement from fixed start position
    MEDIA_SWIPE_COOLDOWN = 0.8         # Minimum seconds between media swipe activations
    MEDIA_PLAY_PAUSE_HOLD_TIME = 0.7   # Continuous hold duration required for Play/Pause in Media Mode
    MUTE_COOLDOWN = 1.0                # Minimum seconds between mute toggle activations
    
    # Application & Window Control Mode (Phase 3 - Gesture Session Architecture)
    APP_SWITCH_SWIPE_THRESHOLD = 0.060     # 4-Finger horizontal displacement for App Switching (~6% width)
    APP_WINDOW_VERTICAL_THRESHOLD = 0.060  # 3-Finger vertical displacement for Minimize/Maximize (~6% height)
    APP_SHOW_DESKTOP_THRESHOLD = 0.070     # Open Palm downward displacement for Show Desktop (~7% height)
    APP_SWITCHER_SWIPE_THRESHOLD = 0.060   # Open Palm horizontal displacement for App Switcher (~6% width)
    APP_ACTION_COOLDOWN = 0.6              # Minimum cooldown between application actions
    APP_GESTURE_STABILITY_FRAMES = 3       # Consecutive frames required to start an active gesture session (~100ms)
    APP_GESTURE_GRACE_TIME = 0.25          # Grace period to survive 1-3 frame MediaPipe tracking dropouts
    APP_HYSTERESIS_RESET_THRESHOLD = 0.025 # Displacement reset threshold for hysteresis
    
    # Presentation Mode
    PRESENTATION_COOLDOWN = 1.5   # Cooldown for slide transitions


class SystemState:
    """Tracks dynamic state, hold progress timers, action flags, and UI toasts."""
    
    MODES = ["COMPUTER_CONTROL", "MEDIA_CONTROL", "APPLICATION_CONTROL", "PRESENTATION_CONTROL"]

    def __init__(self, mode="COMPUTER_CONTROL"):
        self.current_mode = mode                # "COMPUTER_CONTROL", "MEDIA_CONTROL", "APPLICATION_CONTROL", "PRESENTATION_CONTROL"
        self.gesture_control_enabled = True     # True = ACTIVE, False = PAUSED
        self.is_emergency_stopped = False       # True = Emergency Stop latch
        self.debug_mode_enabled = False         # Toggle with 'D' key for detailed telemetry
        
        # Hold timers and progress (0.0 to 1.0)
        self.open_palm_hold_start_time = None
        self.open_palm_hold_progress = 0.0
        # Latch pause/resume so one continuous open-palm hold toggles only once.
        self.open_palm_pause_triggered = False
        
        self.fist_hold_start_time = None
        self.fist_hold_progress = 0.0
        
        self.emergency_recovery_start_time = None
        self.emergency_recovery_progress = 0.0
        
        self.screenshot_hold_start_time = None
        self.screenshot_hold_progress = 0.0
        
        # Media Mode State (Phase 2)
        self.media_play_pause_hold_start_time = None
        self.media_play_pause_hold_progress = 0.0
        self.media_play_pause_triggered = False
        
        self.volume_prev_y = None
        self.volume_accumulator = 0.0
        self.volume_last_steps = 0
        self.volume_last_dy = 0.0
        
        self.mute_active = False
        self.last_mute_time = 0.0
        
        self.media_swipe_start_x = None
        self.media_swipe_current_dx = 0.0
        self.media_swipe_triggered = False
        self.media_swipe_state = "WAITING"   # "WAITING", "ACTIVE", "TRIGGERED"
        self.last_media_swipe_time = 0.0
        
        # Application Mode State (Phase 3 - Gesture Session Architecture)
        self.app_candidate_gesture = None
        self.app_candidate_count = 0
        
        self.app_session_gesture = None       # Gesture that locked the active session ("FOUR_FINGERS", "THREE_FINGERS", "OPEN_PALM")
        self.app_session_anchor_x = None      # Fixed starting anchor X
        self.app_session_anchor_y = None      # Fixed starting anchor Y
        self.app_session_current_x = None     # Current reference X
        self.app_session_current_y = None     # Current reference Y
        self.app_session_dx = 0.0             # Cumulative horizontal displacement
        self.app_session_dy = 0.0             # Cumulative vertical displacement
        self.app_session_state = "IDLE"       # "IDLE", "STABILIZING", "ACTIVE", "TRIGGERED"
        self.app_session_axis = "NONE"        # "NONE", "HORIZONTAL", "VERTICAL"
        self.app_last_seen_time = 0.0         # Timestamp of last valid detection for grace window
        self.app_last_action_desc = "None"
        
        self.last_app_action_time = 0.0
        self.finger_states_debug = {}
        
        # Mouse smoothing state
        self.mouse_x = None
        self.mouse_y = None
        
        # Gesture tracking & latches
        self.previous_gesture = "NONE"
        self.pinch_active = False
        self.last_click_time = 0.0
        
        # Scroll tracking
        self.previous_scroll_y = None
        
        # Screenshot tracking
        self.screenshot_taken_for_gesture = False
        self.last_screenshot_time = 0.0
        
        # Presentation tracking
        self.last_presentation_action_time = 0.0
        self.presentation_latched_gesture = None
        
        # Temporary status message (toast)
        self.status_message = ""
        self.status_message_expiry = 0.0

    def cycle_mode(self):
        """Cycle sequentially to the next mode."""
        curr_idx = self.MODES.index(self.current_mode) if self.current_mode in self.MODES else 0
        next_idx = (curr_idx + 1) % len(self.MODES)
        self.current_mode = self.MODES[next_idx]
        self.reset_mouse_tracking()
        self.reset_hold_timers()
        self.reset_media_state()
        self.reset_app_state()
        self.presentation_latched_gesture = None
        return self.current_mode

    def set_status(self, message, duration=2.5):
        """Set a temporary status banner message."""
        self.status_message = message
        self.status_message_expiry = time.time() + duration

    def get_status(self):
        """Return the current active status message or empty string if expired."""
        if time.time() < self.status_message_expiry:
            return self.status_message
        return ""

    def reset_mouse_tracking(self):
        """Reset mouse position history when hand is lifted or gesture changes."""
        self.mouse_x = None
        self.mouse_y = None

    def reset_media_state(self):
        """Reset media mode dynamic tracking variables."""
        self.media_play_pause_hold_start_time = None
        self.media_play_pause_hold_progress = 0.0
        self.media_play_pause_triggered = False
        
        self.volume_prev_y = None
        self.volume_accumulator = 0.0
        self.volume_last_steps = 0
        self.volume_last_dy = 0.0
        
        self.mute_active = False
        
        self.media_swipe_start_x = None
        self.media_swipe_current_dx = 0.0
        self.media_swipe_triggered = False
        self.media_swipe_state = "WAITING"

    def reset_app_state(self):
        """Reset application mode gesture session variables."""
        self.app_candidate_gesture = None
        self.app_candidate_count = 0
        
        self.app_session_gesture = None
        self.app_session_anchor_x = None
        self.app_session_anchor_y = None
        self.app_session_current_x = None
        self.app_session_current_y = None
        self.app_session_dx = 0.0
        self.app_session_dy = 0.0
        self.app_session_state = "IDLE"
        self.app_session_axis = "NONE"
        self.app_last_seen_time = 0.0

    def reset_hold_timers(self, except_timer=None):
        """Reset hold timers that are not currently active."""
        if except_timer != "open_palm":
            self.open_palm_hold_start_time = None
            self.open_palm_hold_progress = 0.0
        if except_timer != "fist":
            self.fist_hold_start_time = None
            self.fist_hold_progress = 0.0
        if except_timer != "emergency_recovery":
            self.emergency_recovery_start_time = None
            self.emergency_recovery_progress = 0.0
        if except_timer != "screenshot":
            self.screenshot_hold_start_time = None
            self.screenshot_hold_progress = 0.0
        if except_timer != "media_play_pause":
            self.media_play_pause_hold_start_time = None
            self.media_play_pause_hold_progress = 0.0

    def trigger_emergency_stop(self):
        """Immediately trigger emergency stop and disable gesture controls."""
        self.is_emergency_stopped = True
        self.gesture_control_enabled = False
        self.pinch_active = False
        self.previous_scroll_y = None
        self.reset_hold_timers()
        self.reset_mouse_tracking()
        self.reset_media_state()
        self.reset_app_state()
        self.presentation_latched_gesture = None
        self.open_palm_pause_triggered = False
        self.set_status("EMERGENCY STOP TRIGGERED", 3.0)

    def recover_from_emergency_stop(self):
        """Recover from emergency stop back to active gesture control."""
        self.is_emergency_stopped = False
        self.gesture_control_enabled = True
        self.reset_hold_timers()
        self.reset_mouse_tracking()
        self.reset_media_state()
        self.reset_app_state()
        self.presentation_latched_gesture = None
        self.open_palm_pause_triggered = False
        self.set_status("GESTURE CONTROL: ACTIVE", 2.5)
