
import cv2
import numpy as np
import face_landmarker as face_ai
from modules.face_recognition_cnn import FaceRecognitionCNN

print("MEMUAT CNN500...")
model = FaceRecognitionCNN()

cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("KAMERA GAGAL DIBUKA!")
    raise SystemExit

print("SCAN WAJAH AKTIF")
print("Arahkan wajah ke kamera.")
print("Tekan Q untuk keluar.")

while True:
    ret, frame = cap.read()

    if not ret:
        print("Gagal mengambil frame.")
        break

    hasil = face_ai.process_face(frame)

    if hasil.get("success") and hasil.get("face_crop") is not None:
        embedding = model.get_embedding(hasil["face_crop"])

        cv2.putText(
            frame,
            f"WAJAH TERDETEKSI | CNN500: {embedding.shape}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 255, 0),
            2
        )
    else:
        cv2.putText(
            frame,
            "MENUNGGU WAJAH / VALIDASI",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 0, 255),
            2
        )

    cv2.imshow("TEST SCAN WAJAH CNN500 - SMA X", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
