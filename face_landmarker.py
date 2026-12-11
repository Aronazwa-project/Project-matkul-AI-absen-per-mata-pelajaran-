import os
import cv2
import numpy as np
import mediapipe as mp
import onnxruntime as ort

from mediapipe.tasks import python
from mediapipe.tasks.python import vision

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models")

FACE_MODEL = os.path.join(
    MODEL_DIR, "face_landmarker.task"
)

HAND_MODEL = os.path.join(
    MODEL_DIR, "hand_landmarker.task"
)

OCCLUSION_MODEL = os.path.join(
    MODEL_DIR, "face_occlusion.onnx"
)

if not os.path.exists(OCCLUSION_MODEL):
    raise FileNotFoundError(
        f"Model occlusion tidak ditemukan: {OCCLUSION_MODEL}"
    )
BLUE = (255, 191, 0)
CYAN = (255, 229, 0)
RED = (0, 0, 255)
WHITE = (255, 255, 255)

FACE_OVAL = [
    10, 338, 297, 332, 284, 251, 389, 356,
    454, 323, 361, 288, 397, 365, 379, 378,
    400, 377, 152, 148, 176, 149, 150, 136,
    172, 58, 132, 93, 234, 127, 162, 21,
    54, 103, 67, 109
]

LEFT_EYE = [
    33, 246, 161, 160, 159, 158, 157, 173,
    133, 155, 154, 153, 145, 144, 163, 7
]

RIGHT_EYE = [
    362, 398, 384, 385, 386, 387, 388, 466,
    263, 249, 390, 373, 374, 380, 381, 382
]

OUTER_LIPS = [
    61, 146, 91, 181, 84, 17, 314, 405,
    321, 375, 291, 308, 324, 318, 402, 317,
    14, 87, 178, 88, 95, 78
]

LEFT_EYEBROW = [
    70, 63, 105, 66, 107, 55, 65, 52,
    53, 46
]

RIGHT_EYEBROW = [
    336, 296, 334, 293, 300, 285, 295,
    282, 283, 276
]

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17)
]

def create_face_landmarker():

    if not os.path.exists(FACE_MODEL):
        raise FileNotFoundError(
            f"Model wajah tidak ditemukan: {FACE_MODEL}"
        )

    options = vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(
            model_asset_path=FACE_MODEL
        ),
        running_mode=vision.RunningMode.IMAGE,
        num_faces=2,
        min_face_detection_confidence=0.6,
        min_face_presence_confidence=0.6,
        output_face_blendshapes=False,
        output_facial_transformation_matrixes=False
    )

    return vision.FaceLandmarker.create_from_options(options)

def create_hand_landmarker():

    if not os.path.exists(HAND_MODEL):
        raise FileNotFoundError(
            f"Model tangan tidak ditemukan: {HAND_MODEL}"
        )

    options = vision.HandLandmarkerOptions(
        base_options=python.BaseOptions(
            model_asset_path=HAND_MODEL
        ),
        running_mode=vision.RunningMode.IMAGE,
        num_hands=2,
        min_hand_detection_confidence=0.5,
        min_hand_presence_confidence=0.5
    )

    return vision.HandLandmarker.create_from_options(options)

face_landmarker = create_face_landmarker()
hand_landmarker = create_hand_landmarker()

occlusion_session = ort.InferenceSession(
    OCCLUSION_MODEL,
    providers=["CPUExecutionProvider"]
)

occlusion_input_name = (
    occlusion_session.get_inputs()[0].name
)

occlusion_output_name = (
    occlusion_session.get_outputs()[0].name
)
OCCLUSION_MEAN = np.array(
    [0.485, 0.456, 0.406],
    dtype=np.float32
).reshape(1, 3, 1, 1)

OCCLUSION_STD = np.array(
    [0.229, 0.224, 0.225],
    dtype=np.float32
).reshape(1, 3, 1, 1)

OCCLUSION_THRESHOLD = 0.50

def predict_face_occlusion(face_image):

    if face_image is None or face_image.size == 0:
        return {
            "success": False,
            "normal_probability": 0.0,
            "occluded_probability": 1.0,
            "occluded": True,
            "message": "Gambar wajah tidak valid."
        }

    try:
        rgb = cv2.cvtColor(
            face_image,
            cv2.COLOR_BGR2RGB
        )
        resized = cv2.resize(
            rgb,
            (224, 224)
        )
        image = resized.astype(
            np.float32
        ) / 255.0
        image = np.transpose(
            image,
            (2, 0, 1)
        )

        image = np.expand_dims(
            image,
            axis=0
        )
        image = (
            image - OCCLUSION_MEAN
        ) / OCCLUSION_STD
        logits = occlusion_session.run(
            [occlusion_output_name],
            {
                occlusion_input_name: image
            }
        )[0][0]
        probabilities = np.exp(
            logits - np.max(logits)
        )

        probabilities = (
            probabilities / np.sum(probabilities)
        )
        normal_probability = float(
            probabilities[0]
        )

        occluded_probability = float(
            probabilities[1]
        )

        occluded = (
            occluded_probability
            >= OCCLUSION_THRESHOLD
        )

        return {
            "success": True,
            "normal_probability": normal_probability,
            "occluded_probability": occluded_probability,
            "occluded": occluded,
            "message": (
                "Wajah terindikasi tertutup."
                if occluded
                else "Wajah terindikasi normal."
            )
        }

    except Exception as error:

        print(
            "ERROR OCCLUSION AI:",
            error
        )
        return {
            "success": False,
            "normal_probability": 0.0,
            "occluded_probability": 1.0,
            "occluded": True,
            "message": "Validasi wajah gagal."
        }


print("FACE LANDMARKER SIAP!")
print("HAND LANDMARKER SIAP!")
print("OCCLUSION AI SIAP!")

def draw_connections(frame, landmarks, indexes, closed=True):

    height, width = frame.shape[:2]

    points = []

    for index in indexes:
        point = landmarks[index]

        points.append([
            int(point.x * width),
            int(point.y * height)
        ])

    points = np.array(points, dtype=np.int32)

    if len(points) >= 2:
        cv2.polylines(
            frame,
            [points],
            closed,
            BLUE,
            1,
            cv2.LINE_AA
        )

def check_hand_occlusion(
    face_landmarks,
    hand_landmarks,
    width,
    height
):

    face_x = [
        int(point.x * width)
        for point in face_landmarks
    ]

    face_y = [
        int(point.y * height)
        for point in face_landmarks
    ]

    x_min = min(face_x)
    x_max = max(face_x)
    y_min = min(face_y)
    y_max = max(face_y)

    face_width = max(1, x_max - x_min)
    face_height = max(1, y_max - y_min)
    important_zones = [
        (
            x_min + face_width * 0.15,
            y_min + face_height * 0.18,
            x_min + face_width * 0.85,
            y_min + face_height * 0.45
        ),
        (
            x_min + face_width * 0.30,
            y_min + face_height * 0.35,
            x_min + face_width * 0.70,
            y_min + face_height * 0.72
        ),
        (
            x_min + face_width * 0.20,
            y_min + face_height * 0.58,
            x_min + face_width * 0.80,
            y_min + face_height * 0.88
        )
    ]

    for hand in hand_landmarks:

        points_in_zone = [0, 0, 0]

        for point in hand:

            x = point.x * width
            y = point.y * height

            for index, zone in enumerate(important_zones):

                zx1, zy1, zx2, zy2 = zone

                if zx1 <= x <= zx2 and zy1 <= y <= zy2:
                    points_in_zone[index] += 1
        if max(points_in_zone) >= 3:
            return True

    return False

def draw_hands(frame, hands):

    height, width = frame.shape[:2]

    for hand in hands:
        for start, end in HAND_CONNECTIONS:

            p1 = hand[start]
            p2 = hand[end]

            x1 = int(p1.x * width)
            y1 = int(p1.y * height)

            x2 = int(p2.x * width)
            y2 = int(p2.y * height)

            cv2.line(
                frame,
                (x1, y1),
                (x2, y2),
                CYAN,
                2,
                cv2.LINE_AA
            )
        for point in hand:

            x = int(point.x * width)
            y = int(point.y * height)

            cv2.circle(
                frame,
                (x, y),
                3,
                BLUE,
                -1,
                cv2.LINE_AA
            )

MIN_BLUR_SCORE = 45.0

MIN_BRIGHTNESS = 55.0
MAX_BRIGHTNESS = 210.0

MIN_FACE_WIDTH_RATIO = 0.18

MAX_HEAD_ROLL_DEGREES = 25.0

def check_face_quality(
    frame,
    landmarks,
    x_min,
    y_min,
    x_max,
    y_max
):

    height, width = frame.shape[:2]
    x1 = max(0, min(width - 1, x_min))
    x2 = max(x1 + 1, min(width, x_max))

    y1 = max(0, min(height - 1, y_min))
    y2 = max(y1 + 1, min(height, y_max))

    face_roi = frame[y1:y2, x1:x2]

    gray_roi = cv2.cvtColor(
        face_roi,
        cv2.COLOR_BGR2GRAY
    )

    blur_score = float(
        cv2.Laplacian(
            gray_roi,
            cv2.CV_64F
        ).var()
    )

    sharp_enough = blur_score >= MIN_BLUR_SCORE

    brightness = float(
        np.mean(gray_roi)
    )

    lighting_ok = (
        MIN_BRIGHTNESS
        <= brightness
        <= MAX_BRIGHTNESS
    )

    face_width_ratio = float(
        (x2 - x1) / max(1, width)
    )

    face_large_enough = (
        face_width_ratio >= MIN_FACE_WIDTH_RATIO
    )
    left_eye = landmarks[33]
    right_eye = landmarks[263]

    left_x = left_eye.x * width
    left_y = left_eye.y * height

    right_x = right_eye.x * width
    right_y = right_eye.y * height

    roll_degrees = abs(
        float(
            np.degrees(
                np.arctan2(
                    right_y - left_y,
                    right_x - left_x
                )
            )
        )
    )

    head_tilt_ok = (
        roll_degrees <= MAX_HEAD_ROLL_DEGREES
    )

    checks = {
        "blur_ok": sharp_enough,
        "blur_score": round(blur_score, 2),

        "lighting_ok": lighting_ok,
        "brightness": round(brightness, 2),

        "face_size_ok": face_large_enough,
        "face_width_ratio": round(
            face_width_ratio, 3
        ),

        "head_tilt_ok": head_tilt_ok,
        "head_roll_degrees": round(
            roll_degrees, 2
        )
    }

    reasons = []

    if not sharp_enough:
        reasons.append(
            "GAMBAR TERLALU BURAM"
        )

    if not lighting_ok:
        reasons.append(
            "PENCAHAYAAN TIDAK SESUAI"
        )

    if not face_large_enough:
        reasons.append(
            "WAJAH TERLALU JAUH"
        )

    if not head_tilt_ok:
        reasons.append(
            "KEPALA TERLALU MIRING"
        )

    quality_ok = len(reasons) == 0

    return quality_ok, reasons, checks

def process_face(frame):

    if frame is None:
        return {
            "success": False,
            "message": "Gambar kamera kosong.",
            "face_count": 0,
            "hand_detected": False,
            "occluded": True,
            "quality_checks": {},
            "frame": frame
        }

    output = frame.copy()
    height, width = frame.shape[:2]

    rgb_frame = cv2.cvtColor(
        frame,
        cv2.COLOR_BGR2RGB
    )

    mp_image = mp.Image(
        image_format=mp.ImageFormat.SRGB,
        data=rgb_frame
    )

    face_result = face_landmarker.detect(mp_image)
    hand_result = hand_landmarker.detect(mp_image)

    faces = face_result.face_landmarks
    hands = hand_result.hand_landmarks

    hand_detected = len(hands) > 0

    draw_hands(output, hands)

    if len(faces) == 0:

        cv2.putText(
            output,
            "WAJAH TIDAK TERDETEKSI",
            (15, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            RED,
            2,
            cv2.LINE_AA
        )

        return {
            "success": False,
            "message": "Wajah tidak terdeteksi.",
            "face_count": 0,
            "hand_detected": hand_detected,
            "occluded": False,
            "quality_checks": {},
            "frame": output
        }

    if len(faces) > 1:

        cv2.putText(
            output,
            "ONLY ONE FACE ALLOWED",
            (15, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            RED,
            2,
            cv2.LINE_AA
        )

        return {
            "success": False,
            "message": "Terdeteksi lebih dari satu wajah.",
            "face_count": len(faces),
            "hand_detected": hand_detected,
            "occluded": False,
            "quality_checks": {},
            "frame": output
        }

    landmarks = faces[0]

    x_points = [
        int(point.x * width)
        for point in landmarks
    ]

    y_points = [
        int(point.y * height)
        for point in landmarks
    ]

    x_min = max(0, min(x_points))
    x_max = min(width - 1, max(x_points))

    y_min = max(0, min(y_points))
    y_max = min(height - 1, max(y_points))

    face_width = x_max - x_min
    face_height = y_max - y_min

    pad_x = int(face_width * 0.15)
    pad_y = int(face_height * 0.15)

    crop_x1 = max(0, x_min - pad_x)
    crop_x2 = min(width, x_max + pad_x)

    crop_y1 = max(0, y_min - pad_y)
    crop_y2 = min(height, y_max + pad_y)

    face_crop = frame[
        crop_y1:crop_y2,
        crop_x1:crop_x2
    ]

    hand_occluded = check_hand_occlusion(
        landmarks,
        hands,
        width,
        height
    )

    occlusion_result = predict_face_occlusion(
        face_crop
    )

    onnx_occluded = (
        not occlusion_result["success"]
        or occlusion_result["occluded"]
    )
    occluded = (
        hand_occluded
        or onnx_occluded
    )

    quality_ok, quality_reasons, quality_checks = (
        check_face_quality(
            frame,
            landmarks,
            x_min,
            y_min,
            x_max,
            y_max
        )
    )

    validation_ok = (
        not occluded
        and quality_ok
    )

    rejection_reasons = []

    if hand_occluded:
        rejection_reasons.append(
            "TANGAN MENUTUPI WAJAH"
        )

    if onnx_occluded:
        rejection_reasons.append(
            "WAJAH TERINDIKASI TERTUTUP"
        )

    rejection_reasons.extend(
        quality_reasons
    )

    box_color = (
        BLUE if validation_ok else RED
    )

    cv2.rectangle(
        output,
        (x_min, y_min),
        (x_max, y_max),
        box_color,
        2
    )

    draw_connections(
        output, landmarks, FACE_OVAL
    )

    draw_connections(
        output, landmarks, LEFT_EYE
    )

    draw_connections(
        output, landmarks, RIGHT_EYE
    )

    draw_connections(
        output, landmarks, OUTER_LIPS
    )

    draw_connections(
        output, landmarks, LEFT_EYEBROW
    )

    draw_connections(
        output, landmarks, RIGHT_EYEBROW
    )

    for point in landmarks:

        x = int(point.x * width)
        y = int(point.y * height)

        if 0 <= x < width and 0 <= y < height:

            cv2.circle(
                output,
                (x, y),
                1,
                CYAN,
                -1,
                cv2.LINE_AA
            )

    if validation_ok:

        message = "WAJAH LAYAK DIPINDAI"
        status_color = BLUE

    else:

        message = rejection_reasons[0]
        status_color = RED

    cv2.putText(
        output,
        message,
        (max(10, x_min), max(25, y_min - 12)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.58,
        status_color,
        2,
        cv2.LINE_AA
    )

    normal_score = (
        occlusion_result["normal_probability"] * 100
    )

    occluded_score = (
        occlusion_result["occluded_probability"] * 100
    )

    detail_lines = [
        f"Normal: {normal_score:.1f}%",
        f"Occluded: {occluded_score:.1f}%",
        f"Blur: {quality_checks['blur_score']:.1f}",
        f"Light: {quality_checks['brightness']:.1f}"
    ]

    for index, line in enumerate(detail_lines):

        cv2.putText(
            output,
            line,
            (15, 28 + (index + 1) * 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            WHITE,
            1,
            cv2.LINE_AA
        )

    return {
        "success": validation_ok,
        "message": (
            "Wajah layak dipindai."
            if validation_ok
            else "; ".join(rejection_reasons)
        ),

        "face_count": 1,
        "hand_detected": hand_detected,

        "hand_occluded": hand_occluded,
        "onnx_occluded": onnx_occluded,
        "occluded": occluded,

        "normal_probability": normal_score,
        "occluded_probability": occluded_score,

        "quality_ok": quality_ok,
        "quality_reasons": quality_reasons,
        "quality_checks": quality_checks,

        "landmark_count": len(landmarks),
        "face_crop": face_crop,
        "frame": output
    }

def close_face_landmarker():

    global face_landmarker
    global hand_landmarker

    if face_landmarker is not None:
        face_landmarker.close()
        face_landmarker = None

    if hand_landmarker is not None:
        hand_landmarker.close()
        hand_landmarker = None

def close_face_landmarker():

    global face_landmarker
    global hand_landmarker
    global occlusion_session

    if face_landmarker is not None:
        face_landmarker.close()
        face_landmarker = None

    if hand_landmarker is not None:
        hand_landmarker.close()
        hand_landmarker = None

    if occlusion_session is not None:
        del occlusion_session
        occlusion_session = None