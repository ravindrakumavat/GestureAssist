"""
Gesture recognition and geometric analysis for hand landmarks.
"""
import math

# Landmark Indices Constants
WRIST = 0
THUMB_CMC = 1
THUMB_MCP = 2
THUMB_IP = 3
THUMB_TIP = 4

INDEX_MCP = 5
INDEX_PIP = 6
INDEX_DIP = 7
INDEX_TIP = 8

MIDDLE_MCP = 9
MIDDLE_PIP = 10
MIDDLE_DIP = 11
MIDDLE_TIP = 12

RING_MCP = 13
RING_PIP = 14
RING_DIP = 15
RING_TIP = 16

PINKY_MCP = 17
PINKY_PIP = 18
PINKY_DIP = 19
PINKY_TIP = 20

# Default thresholds
DEFAULT_PINCH_THRESHOLD = 0.065


def euclidean_distance(p1, p2):
    """
    Calculate Euclidean distance between two landmarks with x and y attributes.
    """
    return math.hypot(p1.x - p2.x, p1.y - p2.y)


def get_four_finger_center(landmarks):
    """
    Centroid of the four extended fingertips (Index, Middle, Ring, Pinky).
    Returns (x, y) tuple.
    """
    x = (landmarks[INDEX_TIP].x + landmarks[MIDDLE_TIP].x + landmarks[RING_TIP].x + landmarks[PINKY_TIP].x) / 4.0
    y = (landmarks[INDEX_TIP].y + landmarks[MIDDLE_TIP].y + landmarks[RING_TIP].y + landmarks[PINKY_TIP].y) / 4.0
    return x, y


def get_three_finger_center(landmarks):
    """
    Centroid of the three extended fingertips (Index, Middle, Ring).
    Returns (x, y) tuple.
    """
    x = (landmarks[INDEX_TIP].x + landmarks[MIDDLE_TIP].x + landmarks[RING_TIP].x) / 3.0
    y = (landmarks[INDEX_TIP].y + landmarks[MIDDLE_TIP].y + landmarks[RING_TIP].y) / 3.0
    return x, y


def get_palm_center(landmarks):
    """
    Stable palm centroid based on wrist and MCP knuckle landmarks:
    (Wrist 0, Index MCP 5, Middle MCP 9, Ring MCP 13, Pinky MCP 17).
    Returns (x, y) tuple.
    """
    x = (landmarks[WRIST].x + landmarks[INDEX_MCP].x + landmarks[MIDDLE_MCP].x + landmarks[RING_MCP].x + landmarks[PINKY_MCP].x) / 5.0
    y = (landmarks[WRIST].y + landmarks[INDEX_MCP].y + landmarks[MIDDLE_MCP].y + landmarks[RING_MCP].y + landmarks[PINKY_MCP].y) / 5.0
    return x, y


def get_finger_states(landmarks):
    """
    Determine whether each of the 4 main fingers (Index, Middle, Ring, Pinky)
    is extended (1) or folded (0).
    Returns list of 4 integers: [index, middle, ring, pinky].
    """
    tips = [INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP]
    pips = [INDEX_PIP, MIDDLE_PIP, RING_PIP, PINKY_PIP]

    fingers = []
    for tip, pip in zip(tips, pips):
        # In normalized screen coordinates, y=0 is top, y=1 is bottom.
        # Finger is extended if tip is higher (smaller y) than PIP joint with a small tolerance.
        if landmarks[tip].y < (landmarks[pip].y + 0.015):
            fingers.append(1)
        else:
            fingers.append(0)

    return fingers


def is_thumb_up(landmarks):
    """
    Check if the thumb is extended upwards and significantly above the palm.
    """
    thumb_pointing_up = (
        landmarks[THUMB_TIP].y < landmarks[THUMB_IP].y
        and landmarks[THUMB_IP].y < landmarks[THUMB_MCP].y
    )
    thumb_elevated = landmarks[THUMB_TIP].y < (landmarks[INDEX_MCP].y - 0.03)
    return thumb_pointing_up and thumb_elevated


def is_thumb_down(landmarks):
    """
    Check if the thumb is extended downwards and significantly below the palm.
    """
    thumb_pointing_down = (
        landmarks[THUMB_TIP].y > landmarks[THUMB_IP].y
        and landmarks[THUMB_IP].y > landmarks[THUMB_MCP].y
    )
    thumb_lowered = landmarks[THUMB_TIP].y > (landmarks[INDEX_MCP].y + 0.03)
    return thumb_pointing_down and thumb_lowered


def is_thumb_extended_open(landmarks):
    """
    Check if the thumb is clearly extended outward / open for an open palm gesture.
    """
    if is_thumb_up(landmarks):
        return True

    dist_thumb_index_mcp = euclidean_distance(landmarks[THUMB_TIP], landmarks[INDEX_MCP])
    dist_thumb_pinky = euclidean_distance(landmarks[THUMB_TIP], landmarks[PINKY_MCP])
    
    # Thumb must be clearly separated laterally from both index MCP and pinky MCP
    return dist_thumb_index_mcp > 0.13 and dist_thumb_pinky > 0.18


def classify_gesture(landmarks, pinch_threshold=DEFAULT_PINCH_THRESHOLD):
    """
    Classify the hand landmarks into a specific gesture using strict priority rules.

    Priority:
    1. FIST (Emergency Stop)
    2. OPEN_PALM (All 5 extended: Pause/Resume, Recovery, Play/Pause, Desktop/App Switcher)
    3. FOUR_FINGERS (4 fingers extended, thumb folded: App Switching)
    4. PINCH (Left Click)
    5. THUMBS_UP (Screenshot in Computer Mode / Volume in Media Mode)
    6. THUMBS_DOWN (Mute in Media Mode)
    7. THREE_FINGERS (Window Min/Max in App Mode / Track Skip in Media / Prev Slide in Presentation)
    8. TWO_FINGER_SCROLL (Scrolling in Computer Mode / Start Show in Presentation)
    9. MOUSE_MOVE (Virtual Mouse in Computer Mode)
    10. UNKNOWN / NONE

    Returns:
        tuple: (gesture_name: str, metadata: dict)
    """
    if not landmarks or len(landmarks) < 21:
        return "NONE", {}

    fingers = get_finger_states(landmarks)
    num_fingers_up = sum(fingers)
    thumb_up = is_thumb_up(landmarks)
    thumb_down = is_thumb_down(landmarks)
    thumb_open = is_thumb_extended_open(landmarks)

    pinch_dist = euclidean_distance(landmarks[THUMB_TIP], landmarks[INDEX_TIP])
    metadata = {
        "fingers": fingers,
        "num_fingers_up": num_fingers_up,
        "pinch_distance": pinch_dist,
        "thumb_up": thumb_up,
        "thumb_down": thumb_down,
        "thumb_open": thumb_open,
        "ext_index": "EXT" if fingers[0] else "FOLD",
        "ext_middle": "EXT" if fingers[1] else "FOLD",
        "ext_ring": "EXT" if fingers[2] else "FOLD",
        "ext_pinky": "EXT" if fingers[3] else "FOLD",
        "ext_thumb": "EXT" if (thumb_open or thumb_up) else "FOLD",
    }

    # 1. FIST (All 4 fingers folded, thumb not extended)
    if num_fingers_up == 0 and not thumb_up and not thumb_down:
        return "FIST", metadata

    # 2. OPEN PALM vs FOUR FINGERS
    if num_fingers_up == 4:
        if thumb_open or thumb_up:
            return "OPEN_PALM", metadata
        else:
            return "FOUR_FINGERS", metadata

    # 3. PINCH (Thumb tip and Index tip touching/close)
    if pinch_dist < pinch_threshold and (fingers[1] == 0 and fingers[2] == 0 and fingers[3] == 0):
        return "PINCH", metadata

    # 4. THUMBS UP (Thumb extended upwards, other 4 fingers folded)
    if thumb_up and num_fingers_up == 0:
        return "THUMBS_UP", metadata

    # 5. THUMBS DOWN (Thumb extended downwards, other 4 fingers folded)
    if thumb_down and num_fingers_up == 0:
        return "THUMBS_DOWN", metadata

    # 6. THREE FINGERS (Index, Middle, Ring extended; Pinky folded)
    if fingers[0] == 1 and fingers[1] == 1 and fingers[2] == 1 and fingers[3] == 0:
        return "THREE_FINGERS", metadata

    # 7. TWO-FINGER SCROLL (Index & Middle extended, Ring & Pinky folded)
    if fingers[0] == 1 and fingers[1] == 1 and fingers[2] == 0 and fingers[3] == 0:
        return "TWO_FINGER_SCROLL", metadata

    # 8. MOUSE MOVE (Index extended, Middle, Ring, Pinky folded)
    if fingers[0] == 1 and fingers[1] == 0 and fingers[2] == 0 and fingers[3] == 0:
        return "MOUSE_MOVE", metadata

    return "UNKNOWN", metadata
