import cv2
import numpy as np
import pyautogui
import time
import sys




'''
#YOU ALWAYS FORGET 
python3 -m venv venv
source venv/bin/activate  
'''

# --- Setup ---
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

# HSV range for dark blue sticker
lower_blue = np.array([100, 50, 50])
upper_blue = np.array([130, 255, 255])

# Smoothing
smooth_cx, smooth_cy = None, None
alpha = 0.3

# Dwell click
dwell_start = None
dwell_time = 4.0   # ⏱️ dwell click anywhere = 4s
circle_radius = 35
dwell_enabled = True

# Calibration
calib_points = []
calib_labels = ["Top-Left", "Top-Right", "Bottom-Right", "Bottom-Left"]
calibrated = False
calib_index = 0
corner_dwell_start = None
corner_dwell_time = 4.0  # ⏱️ calibration dwell = 4s

# UI buttons
buttons = {
    "dwell": {"pos": (20, 60), "size": (140, 50)},
    "exit": {"pos": (180, 60), "size": (120, 50)}
}
button_hover = None
button_start = None
button_time = 4.0  # ⏱️ button dwell = 4s

# UI auto-hide
ui_last_active = time.time()
ui_timeout = 5

print("👀 Sticker control active.")
print("Calibration required: Dwell in each corner for 4s.")
print("ESC key is emergency exit.")

# --- Homography (4-point transform) ---
def compute_homography(corners, screen_w, screen_h):
    src = np.array(corners, dtype=np.float32)
    dst = np.array([
        [0, 0],
        [screen_w, 0],
        [screen_w, screen_h],
        [0, screen_h]
    ], dtype=np.float32)
    return cv2.getPerspectiveTransform(src, dst)

H = None

while True:
    ret, frame = cap.read()
    if not ret:
        break
    frame = cv2.flip(frame, 1)

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, lower_blue, upper_blue)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    found_sticker = False
    if contours:
        c = max(contours, key=cv2.contourArea)
        if cv2.contourArea(c) > 200:
            found_sticker = True
            M = cv2.moments(c)
            if M["m00"] != 0:
                cx = int(M["m10"] / M["m00"])
                cy = int(M["m01"] / M["m00"])
                if smooth_cx is None:
                    smooth_cx, smooth_cy = cx, cy
                else:
                    smooth_cx = int(alpha * cx + (1 - alpha) * smooth_cx)
                    smooth_cy = int(alpha * cy + (1 - alpha) * smooth_cy)

                # --- Calibration Phase ---
                if not calibrated:
                    label = calib_labels[calib_index]
                    cv2.putText(frame, f"Calibration: {label} ({calib_index+1}/4)",
                                (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

                    if corner_dwell_start is None:
                        corner_dwell_start = time.time()
                    else:
                        elapsed = time.time() - corner_dwell_start
                        remaining = max(int(circle_radius * (1 - elapsed / corner_dwell_time)), 1)
                        # countdown ring on sticker
                        cv2.circle(frame, (smooth_cx, smooth_cy), remaining, (255, 255, 0), 2)

                        if elapsed >= corner_dwell_time:
                            calib_points.append((smooth_cx, smooth_cy))
                            print(f"📍 {label} calibrated: {(smooth_cx, smooth_cy)}")
                            calib_index += 1
                            corner_dwell_start = None
                            if calib_index == 4:
                                screen_w, screen_h = pyautogui.size()
                                H = compute_homography(calib_points, screen_w, screen_h)
                                calibrated = True
                                print("✅ Calibration complete! Full screen control active.")
                else:
                    # --- Map point using homography ---
                    src_pt = np.array([[[smooth_cx, smooth_cy]]], dtype=np.float32)
                    dst_pt = cv2.perspectiveTransform(src_pt, H)[0][0]
                    mouse_x, mouse_y = int(dst_pt[0]), int(dst_pt[1])
                    pyautogui.moveTo(mouse_x, mouse_y, duration=0)

                    # Map back to camera space (for UI alignment)
                    frame_h, frame_w, _ = frame.shape
                    screen_w, screen_h = pyautogui.size()
                    cursor_x, cursor_y = pyautogui.position()
                    cursor_cx = int(cursor_x / screen_w * frame_w)
                    cursor_cy = int(cursor_y / screen_h * frame_h)

                    # --- UI ---
                    show_ui = (time.time() - ui_last_active < ui_timeout) or \
                              (cursor_cx < 320 and cursor_cy < 200)

                    if show_ui:
                        for name, info in buttons.items():
                            x, y = info["pos"]
                            w, h = info["size"]
                            if name == "dwell":
                                color = (0, 200, 0) if dwell_enabled else (0, 0, 200)
                                label = f"Dwell: {'ON' if dwell_enabled else 'OFF'}"
                            else:
                                color = (0, 0, 200)
                                label = "Exit"
                            cv2.rectangle(frame, (x, y), (x + w, y + h), color, -1)
                            cv2.putText(frame, label, (x + 10, y + 30),
                                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

                            if x <= cursor_cx <= x + w and y <= cursor_cy <= y + h:
                                if button_hover != name:
                                    button_hover = name
                                    button_start = time.time()
                                else:
                                    elapsed = time.time() - button_start
                                    remaining = max(int(circle_radius * (1 - elapsed / button_time)), 1)
                                    cv2.circle(frame, (cursor_cx, cursor_cy), remaining, (255, 255, 255), 2)
                                    if elapsed >= button_time:
                                        if name == "dwell":
                                            dwell_enabled = not dwell_enabled
                                            print(f"🔄 Dwell click mode: {'ON' if dwell_enabled else 'OFF'}")
                                        elif name == "exit":
                                            print("👋 Exiting program (Exit button pressed)")
                                            cap.release()
                                            cv2.destroyAllWindows()
                                            sys.exit()
                                        button_hover, button_start = None, None
                                        ui_last_active = time.time()
                                break
                        else:
                            button_hover, button_start = None, None
                    else:
                        cv2.putText(frame, "👆 Move cursor here for menu",
                                    (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)

                    # --- Dwell click anywhere ---
                    if dwell_enabled:
                        if dwell_start is None:
                            dwell_start = time.time()
                            dwell_pos = (cursor_x, cursor_y)
                        if abs(cursor_x - dwell_pos[0]) < 5 and abs(cursor_y - dwell_pos[1]) < 5:
                            elapsed = time.time() - dwell_start
                            remaining = max(int(circle_radius * (1 - elapsed / dwell_time)), 1)
                            cv2.circle(frame, (cursor_cx, cursor_cy), remaining, (0, 255, 0), 2)
                            if elapsed >= dwell_time:
                                pyautogui.click()
                                print("🖱️ Left click (normal dwell)")
                                dwell_start = None
                        else:
                            dwell_start = None

                # Feedback: red dot
                cv2.circle(frame, (smooth_cx, smooth_cy), 6, (0, 0, 255), -1)

    if not found_sticker:
        smooth_cx, smooth_cy = None, None
        dwell_start = None
        button_hover, button_start = None, None
        corner_dwell_start = None

    cv2.imshow("Mask (Blue Detection)", mask)
    cv2.imshow("Tracking", frame)

    if cv2.waitKey(1) & 0xFF == 27:  # ESC fallback
        break

cap.release()
cv2.destroyAllWindows()
