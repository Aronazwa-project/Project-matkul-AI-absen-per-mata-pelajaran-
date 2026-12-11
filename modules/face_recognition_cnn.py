
import os
import cv2
import numpy as np
import onnxruntime as ort


class FaceRecognitionCNN:

    def __init__(self, model_path=None):

        if model_path is None:
            base_dir = os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )

            model_path = os.path.join(
                base_dir,
                "models",
                "cnn500_absensi_smax.onnx"
            )

        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Model CNN500 tidak ditemukan: {model_path}"
            )

        self.session = ort.InferenceSession(
            model_path,
            providers=["CPUExecutionProvider"]
        )

        self.input_info = self.session.get_inputs()[0]
        self.output_info = self.session.get_outputs()[0]

        self.input_name = self.input_info.name
        self.output_name = self.output_info.name

        print("CNN500 BERHASIL DIMUAT")
        print("Model:", model_path)
        print("Input:", self.input_info.shape)
        print("Output:", self.output_info.shape)

    def preprocess(self, face_image, color_order="BGR"):

        if face_image is None or face_image.size == 0:
            raise ValueError("Potongan wajah kosong.")

        if color_order == "BGR":
            face = cv2.cvtColor(
                face_image,
                cv2.COLOR_BGR2RGB
            )

        elif color_order == "RGB":
            face = face_image.copy()

        else:
            raise ValueError(
                "color_order harus BGR atau RGB."
            )

        face = cv2.resize(face, (112, 112))

        face = face.astype(np.float32) / 255.0
        face = (face - 0.5) / 0.5

        face = np.transpose(face, (2, 0, 1))
        face = np.expand_dims(face, axis=0)

        return face.astype(np.float32)

    def get_embedding(self, face_image, color_order="BGR"):

        input_tensor = self.preprocess(
            face_image,
            color_order
        )

        output = self.session.run(
            [self.output_name],
            {
                self.input_name: input_tensor
            }
        )[0]

        embedding = np.asarray(
            output[0],
            dtype=np.float32
        )

        if embedding.ndim != 1:
            raise ValueError(
                f"Dimensi embedding tidak valid: {embedding.shape}"
            )

        if not np.all(np.isfinite(embedding)):
            raise ValueError(
                "Embedding mengandung nilai tidak valid."
            )

        return embedding
