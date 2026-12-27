# GestureAssist - Computer Vision Gesture Control System 🎮🖐️

A general-purpose, real-time gesture-controlled computer interaction system powered by Computer Vision and AI. Use simple, natural hand gestures in front of your laptop webcam to control your operating system mouse, multimedia playback, volume, window management, application switching, and presentations hands-free.

This project is built using:
* **OpenCV**: Real-time webcam capture, frame mirroring, interactive UI HUD overlay with visual hold-progress bars, and live calibration debug telemetry
* **MediaPipe Tasks**: High-accuracy 21-point 3D hand landmark detection
* **PyAutoGUI**: Cross-platform mouse, media, window, and keyboard automation with built-in cursor freezing and safety handling

---

## 🚀 Operating Modes

Press **`M`** in the application window to cycle between active modes:
```text
Computer Control Mode ➔ Media Control Mode ➔ Application Control Mode ➔ Presentation Mode ➔ Computer Control Mode
```

---

### 💻 1. Computer Control Mode (Default)
Enables touchless computer interaction with jitter smoothing, margin bounding, cursor-freeze protection, and hold-to-activate stability:

* **🖱️ Virtual Mouse Movement**: Extend your index finger to steer the OS cursor across the screen. Exponential Moving Average (EMA) smoothing eliminates hand tremors.
* **👌 Pinch to Left Click (With Cursor Freeze)**: Bring your thumb tip and index fingertip together. The cursor instantly **freezes in place**, ensuring the click occurs exactly at the target without jittering or jumping away.
* **📜 High-Responsiveness Two-Finger Scroll**: Extend index and middle fingers and move vertically. Tuned with high scroll sensitivity (`SCROLL_SENSITIVITY = 1200.0`) and a tremor deadzone (`SCROLL_DEADZONE = 0.010`) to feel like natural touch scrolling.
* **📸 Verified Thumbs-Up Screenshot**: Hold a thumbs-up for 0.4s. Captures the screen, verifies file existence and non-zero size, and saves to the project's absolute `screenshots/` directory with a timestamped filename.
* **✋ Open Palm Pause / Resume (1.5s Hold)**: Hold an open palm continuously for 1.5 seconds to toggle gesture control between `ACTIVE` and `PAUSED` (with on-screen progress indicator to prevent accidental pauses).
* **✊ Fist Emergency Stop (1.0s Hold)**: Hold a fist for 1.0 second to trigger `EMERGENCY STOP`, halting all cursor movement and computer actions immediately.
  * **2.0s Hold Recovery**: To resume from an Emergency Stop, hold an **Open Palm steadily for 2.0 seconds** until the green recovery bar fills.

---

### 🎵 2. Media Control Mode (Phase 2)
Dedicated touchless multimedia controller for Spotify, YouTube, VLC, Netflix, Apple Music, and web players:

* **🔊 Volume Control (Accumulated Displacement)**: Hold a **Thumbs-Up** and move your hand vertically:
  * Uses floating-point displacement accumulation (`VOLUME_MOVEMENT_PER_STEP = 0.015`) with remainder preservation and deadzone.
  * Moving hand upward ~20–30% of camera height causes a significant, smooth volume increase (`15–30 levels`).
  * Moving hand downward decreases volume smoothly.
  * Stationary thumbs-up generates **zero** volume events. Clamped maximum steps per update (`VOLUME_MAX_STEPS_PER_UPDATE = 6`).
* **🔇 Mute / Unmute (Single Trigger)**: Show a **Thumbs-Down** gesture to toggle system audio mute/unmute.
* **⏯️ Play / Pause (0.7s Hold)**: Hold an **Open Palm** steadily for 0.7 seconds to toggle play/pause (with visual hold progress bar). Releasing the palm re-arms the trigger.
* **⏭️ Next / ⏮️ Previous Track (Fixed-Anchor Horizontal Swipe)**: Extend **Three Fingers** (Index, Middle, Ring):
  * The starting center point is anchored when the gesture begins.
  * Swipe **Right** (`ΔX ≥ +0.09`) ➔ `Next Track`.
  * Swipe **Left** (`ΔX ≤ -0.09`) ➔ `Previous Track`.
  * Triggers exactly once per swipe and re-arms when released.
* **✊ Fist Emergency Stop (1.0s Hold)**: Halts all media commands immediately; recovered via 2.0s Open Palm hold.

---

### 🪟 3. Application & Window Control Mode (Phase 3 - Gesture Session Architecture)
Assistive hands-free window management and application navigation powered by dedicated centroid tracking, temporal stabilization (~100ms), anchor locking, and dropout grace periods:

* **🔄 Application Switching (4-Finger Horizontal Swipe)**: Extend **Four Fingers** (Index, Middle, Ring, Pinky; Thumb folded):
  * Uses the 4-fingertip centroid $(X_8 + X_{12} + X_{16} + X_{20}) / 4$.
  * Swipe **Right** (`ΔX ≥ +0.060`) ➔ Switch to Next Application (`Alt + Tab`).
  * Swipe **Left** (`ΔX ≤ -0.060`) ➔ Switch to Previous Application (`Alt + Shift + Tab`).
  * Locked starting anchor; triggers once and re-arms upon release.
* **🔽 Minimize Current Window (3-Finger Downward Motion)**: Extend **Three Fingers** (Index, Middle, Ring) and move downward (`ΔY ≥ +0.060`) ➔ `Win + Down`.
* **🔼 Maximize / Restore Current Window (3-Finger Upward Motion)**: Extend **Three Fingers** and move upward (`ΔY ≤ -0.060`) ➔ `Win + Up`.
* **🖥️ Show Desktop (Open Palm Downward Motion)**: Show an **Open Palm** and move downward (`ΔY ≥ +0.070`, dominant vertical axis) ➔ `Win + D`.
* **📑 Open Application Switcher (Open Palm Horizontal Swipe)**: Show an **Open Palm** and swipe horizontally (`|ΔX| ≥ 0.060`, dominant horizontal axis) ➔ `Alt + Tab`.
* **📊 Live Calibration Telemetry ('D' Key Toggle)**: Press **`D`** to toggle real-time diagnostic overlay (finger extension states, anchor coordinates, displacements, threshold distances, session states, and action confirmation logs).
* **✊ Fist Emergency Stop (1.0s Hold)**: Halts all window commands immediately; recovered via 2.0s Open Palm hold.

---

### 📊 4. Presentation Control Mode
Full backward-compatible presentation control mode for Google Slides, PowerPoint, and Keynote:

* **✋ Open Palm (4 fingers)**: Next Slide (`Right Arrow`)
* **🤟 Three Fingers**: Previous Slide (`Left Arrow`)
* **✌️ Two Fingers**: Start Slideshow (`F5` on Windows/Linux, `Command + Enter` on macOS)
* **✊ Fist (0 fingers)**: Sends `Esc` once to exit the slideshow. Holding the fist for 1.0 second also activates the system-wide emergency stop; recover by holding an open palm for 2.0 seconds.

---

## 🧠 Gesture Control Reference Table

| Mode | Gesture | Hand Action | Duration / Trigger | Action |
| :--- | :--- | :--- | :--- | :--- |
| **Computer** | ☝️ **Index Point** | Index finger pointing | Continuous | **Move Mouse Cursor** (Smoothed) |
| **Computer** | 👌 **Pinch** | Thumb & Index touch | On contact | **Freeze Cursor & Left Click** |
| **Computer** | ✌️ **Two Fingers** | Index + Middle extended | Vertical move | **Responsive Scroll** (Up / Down) |
| **Computer** | 👍 **Thumbs Up** | Thumb up, 4 fingers folded | Hold 0.4s | **Verified Screenshot** (`screenshots/`) |
| **Computer** | ✋ **Open Palm** | All 5 fingers extended | Hold 1.5s | **Pause / Resume Control** |
| **Media** | 👍 **Thumbs Up** | Thumb up + vertical move | Accumulated | **Volume Up / Down** |
| **Media** | 👎 **Thumbs Down** | Thumb pointing down | Single trigger | **Mute / Unmute** |
| **Media** | ✋ **Open Palm** | All 5 fingers extended | Hold 0.7s | **Play / Pause Media** |
| **Media** | 🤟 **Three Fingers** | Index + Middle + Ring | Swipe Left / Right | **Previous / Next Track** |
| **Application** | 🤞 **Four Fingers** | 4 fingers up, thumb folded | Swipe Right ($\Delta X \ge +0.060$) | **Next Application** (`Alt + Tab`) |
| **Application** | 🤞 **Four Fingers** | 4 fingers up, thumb folded | Swipe Left ($\Delta X \le -0.060$) | **Previous Application** (`Alt + Shift + Tab`) |
| **Application** | 🤟 **Three Fingers** | Index + Middle + Ring | Move Down ($\Delta Y \ge +0.060$) | **Minimize Window** (`Win + Down`) |
| **Application** | 🤟 **Three Fingers** | Index + Middle + Ring | Move Up ($\Delta Y \le -0.060$) | **Maximize / Restore Window** (`Win + Up`) |
| **Application** | ✋ **Open Palm** | All 5 fingers extended | Move Down ($\Delta Y \ge +0.070$) | **Show Desktop** (`Win + D`) |
| **Application** | ✋ **Open Palm** | All 5 fingers extended | Horizontal Swipe ($|\Delta X| \ge 0.060$) | **Application Switcher** (`Alt + Tab`) |
| **All Modes**| ✊ **Fist** | All fingers folded | Hold 1.0s | **Emergency Stop** (Halts actions) |
| **All Modes**| ✋ **Open Palm** | Open Palm during Stop | Hold 2.0s | **Emergency Stop Recovery** |

### Keyboard Shortcuts
* **`M`**: Cycle active mode (**Computer** ➔ **Media** ➔ **Application** ➔ **Presentation**)
* **`D`**: Toggle Detailed Calibration & Debug Telemetry overlay
* **`Spacebar`**: Manual Pause / Resume toggle
* **`Q`**: Exit and close application cleanly

---

## 📦 Installation & Setup

### 1. Install Dependencies
Ensure Python 3.9+ is installed, then install dependencies:

```bash
python -m pip install -r requirements.txt
```

### 2. Download Hand Landmarker Model
Run the setup script to download the official MediaPipe model:

```bash
python setup_models.py
```

### 3. Launch the Application
```bash
python main.py
```

---

## 🧪 Running Unit Tests

Run the automated test suite to verify all classifications, hold timings, cursor freezing, scroll sensitivity, screenshot verification, volume accumulation, application control, and emergency recovery:

```bash
python -m unittest test_gestures.py
```

---

## 🔮 Upcoming Phases

* **Phase 4**: Assistive Interaction & Custom Gesture Mapping (Custom sensitivity curves, personalized gesture profiles)