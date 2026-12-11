
from werkzeug.security import generate_password_hash
import base64
import json

import calendar as calendar_module
import cv2
import numpy as np
from flask import jsonify
from modules.face_recognition_cnn import FaceRecognitionCNN
import face_landmarker as face_ai
from modules.face_recognition_cnn import FaceRecognitionCNN
from flask import request, redirect, url_for, flash, render_template
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, login_required, current_user
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from config import Config
from extensions import db
from modules.models import (
    User,
    Siswa,
    Kelas,
    Absensi,
    Jadwal,
    SesiPelajaran
)
from modules.auth import auth


app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)

face_cnn = FaceRecognitionCNN()


ZONA_WAKTU = ZoneInfo("Asia/Jakarta")
BATAS_AWAL_MENIT = 5
BATAS_AKHIR_MENIT = 15


def waktu_lokal_sekarang():
    """Mengambil waktu WIB tanpa timezone agar kompatibel dengan database lama."""
    return datetime.now(ZONA_WAKTU).replace(tzinfo=None)


def tanggal_lokal_hari_ini():
    return waktu_lokal_sekarang().date()


def hari_lokal_hari_ini():
    nama_hari = [
        "Senin", "Selasa", "Rabu",
        "Kamis", "Jumat", "Sabtu", "Minggu"
    ]
    return nama_hari[tanggal_lokal_hari_ini().weekday()]


def ubah_jam_ke_time(nilai_jam):
    if isinstance(nilai_jam, time):
        return nilai_jam.replace(second=0, microsecond=0)

    try:
        return datetime.strptime(
            str(nilai_jam or "").strip()[:5],
            "%H:%M"
        ).time()
    except (ValueError, TypeError):
        return None



def validasi_jendela_absensi(
    jadwal,
    aksi,
    waktu_sekarang=None,
    jam_mulai=None,
    jam_selesai=None
):
    """
    Check-in:
    5 menit sebelum jam mulai sampai 15 menit sesudah jam mulai.

    Check-out:
    5 menit sebelum jam selesai sampai 15 menit sesudah jam selesai.

    Bisa menggunakan snapshot sesi agar perubahan jadwal
    tidak mengubah sesi absensi yang sudah dimulai.
    """

    sekarang = waktu_sekarang or waktu_lokal_sekarang()

    jam_mulai = jam_mulai or jadwal.jam_mulai
    jam_selesai = jam_selesai or jadwal.jam_selesai

    jam_mulai = ubah_jam_ke_time(jam_mulai)
    jam_selesai = ubah_jam_ke_time(jam_selesai)

    if jam_mulai is None or jam_selesai is None:
        return False, "Format jam jadwal tidak valid."

    waktu_mulai = datetime.combine(
        sekarang.date(),
        jam_mulai
    )

    waktu_selesai = datetime.combine(
        sekarang.date(),
        jam_selesai
    )

    if aksi == "masuk":

        batas_awal = waktu_mulai - timedelta(
            minutes=BATAS_AWAL_MENIT
        )

        batas_akhir = waktu_mulai + timedelta(
            minutes=BATAS_AKHIR_MENIT
        )

        if sekarang < batas_awal:
            return False, (
                "Absensi masuk belum dibuka. "
                "Absensi dibuka 5 menit sebelum pelajaran dimulai."
            )

        if sekarang > batas_akhir:
            return False, (
                "Batas waktu absensi masuk sudah berakhir. "
                "Silakan hubungi guru."
            )

        return True, "Waktu absensi masuk tersedia."

    elif aksi == "keluar":

        batas_awal = waktu_selesai - timedelta(
            minutes=BATAS_AWAL_MENIT
        )

        batas_akhir = waktu_selesai + timedelta(
            minutes=BATAS_AKHIR_MENIT
        )

        if sekarang < batas_awal:
            return False, (
                "Absensi keluar belum dibuka. "
                "Absensi keluar dibuka 5 menit sebelum pelajaran selesai."
            )

        if sekarang > batas_akhir:
            return False, (
                "Batas waktu absensi keluar sudah berakhir. "
                "Silakan hubungi guru."
            )

        return True, "Waktu absensi keluar tersedia."

    return False, "Jenis absensi tidak valid."

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "auth.proses_login"

app.register_blueprint(auth)


@login_manager.user_loader
def load_user(user_id):
    user = db.session.get(User, int(user_id))

    if user is None or not user.aktif:
        return None

    return user

@app.route("/")
def index():

    if current_user.is_authenticated:

        if current_user.role == "admin":
            return redirect(url_for("admin_dashboard"))

        elif current_user.role == "guru":
            return redirect(url_for("guru_dashboard"))

    return redirect(url_for("auth.proses_login"))

@app.route("/admin/dashboard")
@login_required
def admin_dashboard():

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    jumlah_siswa = Siswa.query.count()

    jumlah_guru = User.query.filter_by(
        role="guru",
        aktif=True
    ).count()

    jumlah_kelas = Kelas.query.count()

    jumlah_jadwal = Jadwal.query.filter_by(
        aktif=True
    ).count()

    jumlah_absensi = Absensi.query.count()

    return render_template(
        "admin/dashboard.html",
        jumlah_siswa=jumlah_siswa,
        jumlah_guru=jumlah_guru,
        jumlah_kelas=jumlah_kelas,
        jumlah_jadwal=jumlah_jadwal,
        jumlah_absensi=jumlah_absensi
    )


@app.route("/guru/dashboard")
@login_required
def guru_dashboard():

    if current_user.role != "guru":
        return "Akses ditolak!", 403
    hari_ini = hari_lokal_hari_ini()
    semua_jadwal = Jadwal.query.filter_by(
        guru_id=current_user.id,
        aktif=True
    ).order_by(
        Jadwal.jam_mulai
    ).all()
    jadwal_hari_ini = [
        jadwal for jadwal in semua_jadwal
        if (jadwal.hari or "").strip().casefold()
        == hari_ini.strip().casefold()
    ]
    total_jadwal = len(jadwal_hari_ini)
    total_kelas = len({
        jadwal.kelas_id
        for jadwal in jadwal_hari_ini
    })
    kelas_by_id = {
        kelas.id: kelas.nama_kelas
        for kelas in Kelas.query.all()
    }

    return render_template(
        "teacher/dashboard.html",
        hari_ini=hari_ini,
        jadwal_hari_ini=jadwal_hari_ini,
        total_jadwal=total_jadwal,
        total_kelas=total_kelas,
        kelas_by_id=kelas_by_id,
        daftar_jadwal=jadwal_hari_ini,
        jumlah_jadwal=total_jadwal
    )


@app.route("/admin/siswa", methods=["GET", "POST"])
@login_required
def admin_siswa():

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    daftar_kelas = Kelas.query.order_by(
        Kelas.nama_kelas
    ).all()

    if request.method == "POST":

        try:
            nama = request.form.get("nama", "").strip()
            nis = request.form.get("nis", "").strip()
            kelas_id = request.form.get("kelas_id", "").strip()
            files = request.files.getlist("images")
            if not nama or not nis or not kelas_id:
                return jsonify({
                    "success": False,
                    "message": "Semua data siswa wajib diisi."
                }), 400

            if Siswa.query.filter_by(nis=nis).first():
                return jsonify({
                    "success": False,
                    "message": "NIS sudah terdaftar."
                }), 400

            kelas = db.session.get(Kelas, int(kelas_id))

            if kelas is None:
                return jsonify({
                    "success": False,
                    "message": "Kelas tidak ditemukan."
                }), 400
            if len(files) != 3:
                return jsonify({
                    "success": False,
                    "message": "Wajib mengambil 3 foto wajah."
                }), 400

            daftar_encoding = []

            for nomor, file in enumerate(files, start=1):

                image_bytes = file.read()

                if not image_bytes:
                    return jsonify({
                        "success": False,
                        "message": f"Foto ke-{nomor} kosong. Silakan ulangi."
                    }), 400

                image_array = np.frombuffer(
                    image_bytes, np.uint8
                )

                frame = cv2.imdecode(
                    image_array, cv2.IMREAD_COLOR
                )

                if frame is None:
                    return jsonify({
                        "success": False,
                        "message": f"Foto ke-{nomor} tidak dapat dibaca."
                    }), 400

                tinggi, lebar = frame.shape[:2]

                if lebar < 200 or tinggi < 200:
                    return jsonify({
                        "success": False,
                        "message": f"Foto ke-{nomor} terlalu kecil. Dekatkan wajah ke kamera."
                    }), 400
                abu = cv2.cvtColor(
                    frame, cv2.COLOR_BGR2GRAY
                )

                rata_cahaya = float(np.mean(abu))

                if rata_cahaya < 45:
                    return jsonify({
                        "success": False,
                        "message": f"Foto ke-{nomor} terlalu gelap. Cari tempat lebih terang."
                    }), 400

                if rata_cahaya > 225:
                    return jsonify({
                        "success": False,
                        "message": f"Foto ke-{nomor} terlalu terang. Atur pencahayaan."
                    }), 400
                hasil_ai = face_ai.process_face(frame)

                if not hasil_ai.get("success", False):
                    return jsonify({
                        "success": False,
                        "message": (
                            f"Wajah pada foto ke-{nomor} "
                            "tidak lolos validasi. "
                            "Pastikan hanya satu wajah terlihat, "
                            "tidak tertutup, dan gambar tidak buram."
                        )
                    }), 400
                potongan_wajah = hasil_ai.get("face_crop")

                if potongan_wajah is None or potongan_wajah.size == 0:
                    return jsonify({
                        "success": False,
                        "message": f"Potongan wajah foto ke-{nomor} kosong."
                    }), 400
                embedding = face_cnn.get_embedding(
                    potongan_wajah,
                    color_order="BGR"
                )

                if embedding.shape != (128,):
                    return jsonify({
                        "success": False,
                        "message": "Dimensi embedding CNN500 tidak sesuai."
                    }), 400

                daftar_encoding.append(embedding)
            encoding_rata_rata = np.mean(
                daftar_encoding, axis=0
            )
            norma = np.linalg.norm(encoding_rata_rata)

            if norma <= 1e-12:
                return jsonify({
                    "success": False,
                    "message": "Embedding wajah tidak valid."
                }), 400

            encoding_rata_rata = (
                encoding_rata_rata / norma
            )
            siswa = Siswa(
                nama=nama,
                nis=nis,
                kelas_id=kelas.id,
                face_encoding=json.dumps(
                    encoding_rata_rata.tolist()
                )
            )

            db.session.add(siswa)
            db.session.commit()

            return jsonify({
                "success": True,
                "message": f"Siswa {nama} berhasil didaftarkan dengan 3 sampel wajah."
            })

        except ValueError:
            db.session.rollback()

            return jsonify({
                "success": False,
                "message": "Pilihan kelas tidak valid."
            }), 400

        except Exception as error:
            db.session.rollback()

            print("ERROR TAMBAH SISWA:", error)

            return jsonify({
                "success": False,
                "message": "Terjadi kesalahan saat menyimpan data siswa."
            }), 500

    daftar_siswa = Siswa.query.order_by(
        Siswa.nama
    ).all()

    kelas_by_id = {
        kelas.id: kelas.nama_kelas
        for kelas in daftar_kelas
    }

    return render_template(
        "admin/siswa.html",
        daftar_siswa=daftar_siswa,
        daftar_kelas=daftar_kelas,
        kelas_by_id=kelas_by_id
    )

@app.route("/admin/siswa/edit/<int:siswa_id>", methods=["GET", "POST"])
@login_required
def edit_siswa(siswa_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    siswa = db.get_or_404(Siswa, siswa_id)

    daftar_kelas = Kelas.query.order_by(
        Kelas.nama_kelas
    ).all()

    if request.method == "POST":

        nama = request.form.get("nama", "").strip()
        nis = request.form.get("nis", "").strip()
        kelas_id = request.form.get("kelas_id", "").strip()

        if not nama or not nis or not kelas_id:
            flash("Semua data wajib diisi!", "error")

        else:
            nis_terpakai = Siswa.query.filter(
                Siswa.nis == nis,
                Siswa.id != siswa.id
            ).first()

            if nis_terpakai:
                flash("NIS sudah digunakan siswa lain!", "error")

            else:
                try:
                    kelas = db.session.get(Kelas, int(kelas_id))

                    if kelas is None:
                        flash("Kelas tidak ditemukan!", "error")

                    else:
                        siswa.nama = nama
                        siswa.nis = nis
                        siswa.kelas_id = kelas.id

                        db.session.commit()

                        flash("Data siswa berhasil diperbarui!", "success")
                        return redirect(url_for("admin_siswa"))

                except ValueError:
                    flash("Kelas tidak valid!", "error")

                except Exception as error:
                    db.session.rollback()
                    print("ERROR EDIT SISWA:", error)
                    flash("Gagal memperbarui data siswa!", "error")

    return render_template(
        "admin/edit_siswa.html",
        siswa=siswa,
        daftar_kelas=daftar_kelas
    )

@app.route("/admin/siswa/hapus/<int:siswa_id>", methods=["POST"])
@login_required
def hapus_siswa(siswa_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    siswa = db.get_or_404(Siswa, siswa_id)

    try:
        db.session.delete(siswa)
        db.session.commit()

        flash("Data siswa berhasil dihapus!", "success")

    except Exception as error:
        db.session.rollback()
        print("ERROR HAPUS SISWA:", error)
        flash("Gagal menghapus data siswa!", "error")

    return redirect(url_for("admin_siswa"))

@app.route("/admin/kelas", methods=["GET", "POST"])
@login_required
def admin_kelas():

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    if request.method == "POST":

        nama_kelas = request.form.get(
            "nama_kelas", ""
        ).strip()

        if not nama_kelas:
            flash("Nama kelas wajib diisi!", "error")

        elif Kelas.query.filter_by(
            nama_kelas=nama_kelas
        ).first():
            flash("Nama kelas sudah tersedia!", "error")

        else:
            kelas = Kelas(
                nama_kelas=nama_kelas
            )

            db.session.add(kelas)
            db.session.commit()

            flash("Kelas berhasil ditambahkan!", "success")

        return redirect(url_for("admin_kelas"))

    daftar_kelas = Kelas.query.order_by(
        Kelas.nama_kelas
    ).all()

    return render_template(
        "admin/kelas.html",
        daftar_kelas=daftar_kelas
    )

@app.route("/admin/kelas/edit/<int:kelas_id>", methods=["GET", "POST"])
@login_required
def edit_kelas(kelas_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    kelas = db.get_or_404(Kelas, kelas_id)

    if request.method == "POST":

        nama_kelas = request.form.get(
            "nama_kelas", ""
        ).strip()

        if not nama_kelas:
            flash("Nama kelas wajib diisi!", "error")

        else:
            kelas_lain = Kelas.query.filter(
                Kelas.nama_kelas == nama_kelas,
                Kelas.id != kelas.id
            ).first()

            if kelas_lain:
                flash("Nama kelas sudah digunakan!", "error")

            else:
                kelas.nama_kelas = nama_kelas
                db.session.commit()

                flash("Nama kelas berhasil diperbarui!", "success")
                return redirect(url_for("admin_kelas"))

    return render_template(
        "admin/edit_kelas.html",
        kelas=kelas
    )

@app.route("/admin/kelas/hapus/<int:kelas_id>", methods=["POST"])
@login_required
def hapus_kelas(kelas_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    kelas = db.get_or_404(Kelas, kelas_id)

    try:
        db.session.delete(kelas)
        db.session.commit()

        flash("Kelas berhasil dihapus!", "success")

    except Exception as error:
        db.session.rollback()
        print("ERROR HAPUS KELAS:", error)
        flash(
            "Kelas tidak dapat dihapus karena masih digunakan!",
            "error"
        )

    return redirect(url_for("admin_kelas"))

@app.route("/admin/siswa/daftar-wajah/<int:siswa_id>")
@login_required
def halaman_daftar_wajah(siswa_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    siswa = db.session.get(Siswa, siswa_id)

    if siswa is None:
        return "Data siswa tidak ditemukan!", 404

    return render_template(
        "admin/daftar_wajah.html",
        siswa=siswa
    )

@app.route("/api/daftar-wajah/<int:siswa_id>", methods=["POST"])
@login_required
def daftar_wajah(siswa_id):

    if current_user.role != "admin":
        return jsonify({
            "success": False,
            "message": "Akses ditolak."
        }), 403

    try:

        siswa = db.session.get(Siswa, siswa_id)

        if siswa is None:
            return jsonify({
                "success": False,
                "message": "Data siswa tidak ditemukan."
            }), 404

        if "images" not in request.files:
            return jsonify({
                "success": False,
                "message": "Gambar wajah tidak ditemukan."
            }), 400

        files = request.files.getlist("images")

        if len(files) < 1:
            return jsonify({
                "success": False,
                "message": "Minimal satu gambar wajah diperlukan."
            }), 400

        daftar_encoding = []

        for file in files:

            image_bytes = file.read()

            if not image_bytes:
                continue

            image_array = np.frombuffer(
                image_bytes,
                np.uint8
            )

            frame = cv2.imdecode(
                image_array,
                cv2.IMREAD_COLOR
            )

            if frame is None:
                continue
            hasil_ai = face_ai.process_face(frame)

            if not hasil_ai.get("success", False):
                continue
            potongan_wajah = hasil_ai.get("face_crop")

            if potongan_wajah is None or potongan_wajah.size == 0:
                continue
            embedding = face_cnn.get_embedding(
                potongan_wajah,
                color_order="BGR"
            )

            if embedding.shape != (128,):
                continue

            daftar_encoding.append(embedding)


        if not daftar_encoding:
            return jsonify({
                "success": False,
                "message": (
                    "Tidak ada wajah yang berhasil diproses. "
                    "Pastikan foto hanya menampilkan satu wajah."
                )
            }), 400
        encoding_rata_rata = np.mean(
            daftar_encoding,
            axis=0
        )
        norma = np.linalg.norm(encoding_rata_rata)

        if norma <= 1e-12:
            return jsonify({
                "success": False,
                "message": "Embedding wajah tidak valid."
            }), 400

        encoding_rata_rata = (
            encoding_rata_rata / norma
        )


        siswa.face_encoding = json.dumps(
            encoding_rata_rata.tolist()
        )

        db.session.commit()

        return jsonify({
            "success": True,
            "message": (
                f"Pendaftaran wajah {siswa.nama} berhasil! "
                "3 sampel wajah telah disimpan."
            )
        })

    except Exception as error:

        db.session.rollback()

        print("ERROR FACE REGISTRATION:", error)

        return jsonify({
            "success": False,
            "message": (
                "Terjadi kesalahan saat memproses wajah. "
                "Periksa kembali kamera dan kualitas gambar."
            )
        }), 500


@app.route("/admin/guru", methods=["GET", "POST"])
@login_required
def admin_guru():

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    if request.method == "POST":

        nama = request.form.get("nama", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if not nama or not username or not password:
            flash("Semua data wajib diisi!", "error")

        elif User.query.filter_by(username=username).first():
            flash("Username sudah digunakan!", "error")

        else:
            guru = User(
                nama=nama,
                username=username,
                password=generate_password_hash(password),
                role="guru",
                aktif=True
            )

            db.session.add(guru)
            db.session.commit()

            flash("Akun Guru berhasil dibuat!", "success")

        return redirect(url_for("admin_guru"))

    daftar_guru = User.query.filter_by(
        role="guru",
        aktif=True
    ).order_by(User.nama).all()

    return render_template(
        "admin/guru.html",
        daftar_guru=daftar_guru
    )


@app.route("/admin/guru/edit/<int:guru_id>", methods=["GET", "POST"])
@login_required
def edit_guru(guru_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    guru = db.get_or_404(User, guru_id)

    if guru.role != "guru":
        return "Data guru tidak ditemukan!", 404

    if request.method == "POST":
        nama = request.form.get("nama", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if not nama or not username:
            flash("Nama dan username wajib diisi!", "error")
            return redirect(url_for("edit_guru", guru_id=guru.id))

        username_dipakai = User.query.filter(
            User.username == username,
            User.id != guru.id
        ).first()

        if username_dipakai:
            flash("Username sudah digunakan akun lain!", "error")
            return redirect(url_for("edit_guru", guru_id=guru.id))

        guru.nama = nama
        guru.username = username

        if password:
            guru.password = generate_password_hash(password)

        db.session.commit()

        flash("Data guru berhasil diperbarui!", "success")
        return redirect(url_for("admin_guru"))

    return render_template(
        "admin/edit_guru.html",
        guru=guru
    )


@app.route("/admin/guru/hapus/<int:guru_id>", methods=["POST"])
@login_required
def hapus_guru(guru_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    guru = db.get_or_404(User, guru_id)

    if guru.role != "guru":
        return "Data guru tidak ditemukan!", 404

    try:
        # Nonaktifkan seluruh jadwal milik guru
        Jadwal.query.filter_by(
            guru_id=guru.id
        ).update(
            {"aktif": False},
            synchronize_session=False
        )

        # Nonaktifkan akun guru
        guru.aktif = False

        # Simpan perubahan tanpa menghapus riwayat
        db.session.commit()

        flash(
            "Akun guru berhasil dinonaktifkan. "
            "Seluruh jadwal telah dinonaktifkan dan "
            "riwayat laporan absensi tetap tersimpan.",
            "success"
        )

    except Exception as error:
        db.session.rollback()

        print("ERROR NONAKTIFKAN GURU:", error)

        flash(
            "Gagal menonaktifkan akun guru!",
            "error"
        )

    return redirect(url_for("admin_guru"))


@app.route("/admin/jadwal", methods=["GET", "POST"])
@login_required
def admin_jadwal():

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    daftar_guru = User.query.filter_by(
        role="guru",
        aktif=True
    ).order_by(User.nama).all()

    daftar_kelas = Kelas.query.order_by(
        Kelas.nama_kelas
    ).all()

    daftar_hari = [
        "Senin",
        "Selasa",
        "Rabu",
        "Kamis",
        "Jumat",
        "Sabtu"
    ]

    if request.method == "POST":

        guru_id = request.form.get("guru_id", "").strip()
        kelas_id = request.form.get("kelas_id", "").strip()
        mata_pelajaran = request.form.get(
            "mata_pelajaran", ""
        ).strip()
        hari = request.form.get("hari", "").strip()
        jam_mulai = request.form.get("jam_mulai", "").strip()
        jam_selesai = request.form.get("jam_selesai", "").strip()

        if not all([
            guru_id,
            kelas_id,
            mata_pelajaran,
            hari,
            jam_mulai,
            jam_selesai
        ]):
            flash("Semua data jadwal wajib diisi!", "error")

        elif hari not in daftar_hari:
            flash("Hari yang dipilih tidak valid!", "error")

        elif jam_mulai >= jam_selesai:
            flash("Jam selesai harus lebih besar dari jam mulai!", "error")

        else:
            try:
                guru_id = int(guru_id)
                kelas_id = int(kelas_id)

                guru = db.session.get(User, guru_id)
                kelas = db.session.get(Kelas, kelas_id)

                if guru is None or guru.role != "guru" or not guru.aktif:
                    flash("Guru tidak ditemukan atau sudah dinonaktifkan!", "error")

                elif kelas is None:
                    flash("Kelas tidak ditemukan!", "error")

                else:
                    jadwal = Jadwal(
                        guru_id=guru.id,
                        kelas_id=kelas.id,
                        mata_pelajaran=mata_pelajaran,
                        hari=hari,
                        jam_mulai=jam_mulai,
                        jam_selesai=jam_selesai
                    )

                    db.session.add(jadwal)
                    db.session.commit()

                    flash(
                        "Jadwal pelajaran berhasil ditambahkan!",
                        "success"
                    )

            except ValueError:
                flash("Data Guru atau Kelas tidak valid!", "error")

            except Exception as error:
                db.session.rollback()
                print("ERROR JADWAL:", error)
                flash(
                    "Terjadi kesalahan saat menyimpan jadwal!",
                    "error"
                )

        return redirect(url_for("admin_jadwal"))

    daftar_jadwal = Jadwal.query.filter_by(
        aktif=True
    ).order_by(
        Jadwal.hari,
        Jadwal.jam_mulai
    ).all()

    return render_template(
        "admin/jadwal.html",
        daftar_guru=daftar_guru,
        daftar_kelas=daftar_kelas,
        daftar_hari=daftar_hari,
        daftar_jadwal=daftar_jadwal
    )

@app.route("/admin/jadwal/edit/<int:jadwal_id>", methods=["GET", "POST"])
@login_required
def edit_jadwal(jadwal_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    jadwal = db.get_or_404(Jadwal, jadwal_id)

    if not jadwal.aktif:
        flash("Jadwal ini sudah dinonaktifkan!", "error")
        return redirect(url_for("admin_jadwal"))

    daftar_guru = User.query.filter_by(
        role="guru",
        aktif=True
    ).order_by(User.nama).all()

    daftar_kelas = Kelas.query.order_by(
        Kelas.nama_kelas
    ).all()

    daftar_hari = [
        "Senin", "Selasa", "Rabu",
        "Kamis", "Jumat", "Sabtu"
    ]

    if request.method == "POST":

        guru_id = request.form.get("guru_id", "").strip()
        kelas_id = request.form.get("kelas_id", "").strip()
        mata_pelajaran = request.form.get(
            "mata_pelajaran", ""
        ).strip()
        hari = request.form.get("hari", "").strip()
        jam_mulai = request.form.get("jam_mulai", "").strip()
        jam_selesai = request.form.get("jam_selesai", "").strip()

        if not all([
            guru_id, kelas_id, mata_pelajaran,
            hari, jam_mulai, jam_selesai
        ]):
            flash("Semua data wajib diisi!", "error")

        elif hari not in daftar_hari:
            flash("Hari tidak valid!", "error")

        elif (
            ubah_jam_ke_time(jam_mulai) is None
            or ubah_jam_ke_time(jam_selesai) is None
        ):
            flash("Format jam tidak valid!", "error")

        elif jam_mulai >= jam_selesai:
            flash("Jam selesai harus lebih besar dari jam mulai!", "error")

        else:
            sekarang = waktu_lokal_sekarang()
            hari_sekarang = hari_lokal_hari_ini()
            if hari == hari_sekarang:
                jam_baru = ubah_jam_ke_time(jam_mulai)
                waktu_mulai_baru = datetime.combine(
                    sekarang.date(),
                    jam_baru
                )

                if waktu_mulai_baru <= sekarang:
                    flash(
                        "Tidak bisa mengubah jadwal ke jam yang sudah berlalu hari ini!",
                        "error"
                    )
                    return redirect(
                        url_for("edit_jadwal", jadwal_id=jadwal.id)
                    )

            try:
                guru = db.session.get(User, int(guru_id))
                kelas = db.session.get(Kelas, int(kelas_id))

                if guru is None or guru.role != "guru" or not guru.aktif:
                    flash("Guru tidak ditemukan atau sudah dinonaktifkan!", "error")

                elif kelas is None:
                    flash("Kelas tidak ditemukan!", "error")

                else:
                    jadwal.guru_id = guru.id
                    jadwal.kelas_id = kelas.id
                    jadwal.mata_pelajaran = mata_pelajaran
                    jadwal.hari = hari
                    jadwal.jam_mulai = jam_mulai
                    jadwal.jam_selesai = jam_selesai

                    db.session.commit()

                    flash("Jadwal berhasil diperbarui!", "success")
                    return redirect(url_for("admin_jadwal"))

            except (ValueError, TypeError):
                flash("Data Guru atau Kelas tidak valid!", "error")

            except Exception as error:
                db.session.rollback()
                print("ERROR EDIT JADWAL:", error)
                flash("Gagal memperbarui jadwal!", "error")

    return render_template(
        "admin/edit_jadwal.html",
        jadwal=jadwal,
        daftar_guru=daftar_guru,
        daftar_kelas=daftar_kelas,
        daftar_hari=daftar_hari
    )

@app.route("/admin/jadwal/hapus/<int:jadwal_id>", methods=["POST"])
@login_required
def hapus_jadwal(jadwal_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    jadwal = db.get_or_404(Jadwal, jadwal_id)

    if not jadwal.aktif:
        flash("Jadwal sudah dinonaktifkan!", "error")

    else:
        try:
            jadwal.aktif = False

            db.session.commit()

            flash(
                "Jadwal berhasil dinonaktifkan. Riwayat absensi tetap tersimpan!",
                "success"
            )

        except Exception as error:
            db.session.rollback()

            print("ERROR NONAKTIFKAN JADWAL:", error)

            flash(
                "Terjadi kesalahan saat menonaktifkan jadwal!",
                "error"
            )

    return redirect(url_for("admin_jadwal"))

@app.route("/guru/jadwal")
@login_required
def guru_jadwal():

    if current_user.role != "guru":
        return "Akses ditolak!", 403

    daftar_jadwal = Jadwal.query.filter_by(
        guru_id=current_user.id,
        aktif=True
    ).all()

    urutan_hari = {
        "Senin": 1,
        "Selasa": 2,
        "Rabu": 3,
        "Kamis": 4,
        "Jumat": 5,
        "Sabtu": 6
    }

    daftar_jadwal.sort(
        key=lambda jadwal: (
            urutan_hari.get(jadwal.hari, 7),
            jadwal.jam_mulai
        )
    )

    kelas_by_id = {
        kelas.id: kelas.nama_kelas
        for kelas in Kelas.query.all()
    }

    return render_template(
        "teacher/jadwal.html",
        daftar_jadwal=daftar_jadwal,
        kelas_by_id=kelas_by_id
    )

@app.route("/guru/absensi")
@login_required
def guru_absensi():

    if current_user.role != "guru":
        return "Akses ditolak!", 403

    hari_ini = hari_lokal_hari_ini()

    daftar_jadwal = Jadwal.query.filter_by(
        guru_id=current_user.id,
        hari=hari_ini,
        aktif=True
    ).order_by(Jadwal.jam_mulai).all()

    kelas_by_id = {
        kelas.id: kelas.nama_kelas
        for kelas in Kelas.query.all()
    }

    return render_template(
        "teacher/absensi.html",
        daftar_jadwal=daftar_jadwal,
        kelas_by_id=kelas_by_id,
        hari_ini=hari_ini
    )


@app.route("/guru/absensi/mulai/<int:jadwal_id>", methods=["POST"])
@login_required
def mulai_absensi(jadwal_id):

    if current_user.role != "guru":
        return "Akses ditolak!", 403

    jadwal = Jadwal.query.filter_by(
        id=jadwal_id,
        guru_id=current_user.id,
        aktif=True
    ).first_or_404()

    tanggal_hari_ini = tanggal_lokal_hari_ini()
    hari_ini = hari_lokal_hari_ini()

    if jadwal.hari != hari_ini:
        flash(
            "Jadwal ini bukan jadwal mengajar hari ini!",
            "error"
        )
        return redirect(url_for("guru_absensi"))

    sesi = SesiPelajaran.query.filter_by(
        jadwal_id=jadwal.id,
        tanggal=tanggal_hari_ini
    ).first()

    if sesi is None:

        guru = db.session.get(User, jadwal.guru_id)
        kelas = db.session.get(Kelas, jadwal.kelas_id)

        sesi = SesiPelajaran(
            jadwal_id=jadwal.id,
            tanggal=tanggal_hari_ini,
            status="Berlangsung",
            guru_id_snapshot=guru.id,
            kelas_id_snapshot=kelas.id,
            nama_guru=guru.nama,
            nama_kelas=kelas.nama_kelas,
            mata_pelajaran=jadwal.mata_pelajaran,
            hari=jadwal.hari,
            jam_mulai=jadwal.jam_mulai,
            jam_selesai=jadwal.jam_selesai
        )

        db.session.add(sesi)
        db.session.commit()

    return redirect(
        url_for("halaman_sesi_absensi", sesi_id=sesi.id)
    )

@app.route("/guru/absensi/sesi/<int:sesi_id>")
@login_required
def halaman_sesi_absensi(sesi_id):

    if current_user.role != "guru":
        return "Akses ditolak!", 403

    sesi = db.get_or_404(SesiPelajaran, sesi_id)
    jadwal = db.session.get(Jadwal, sesi.jadwal_id)

    if jadwal is None:
        return "Data jadwal tidak ditemukan!", 404
    guru_id_sesi = (
        sesi.guru_id_snapshot
        if sesi.guru_id_snapshot is not None
        else jadwal.guru_id
    )

    if guru_id_sesi != current_user.id:
        return "Akses ditolak!", 403
    kelas_id_sesi = (
        sesi.kelas_id_snapshot
        if sesi.kelas_id_snapshot is not None
        else jadwal.kelas_id
    )

    daftar_siswa = Siswa.query.filter_by(
        kelas_id=kelas_id_sesi
    ).order_by(Siswa.nama).all()

    kelas = db.session.get(Kelas, kelas_id_sesi)

    return render_template(
        "teacher/sesi_absensi.html",
        sesi=sesi,
        jadwal=jadwal,
        kelas=kelas,
        daftar_siswa=daftar_siswa
    )

@app.route("/api/scan-wajah/<int:sesi_id>", methods=["POST"])
@login_required
def scan_wajah(sesi_id):

    if current_user.role != "guru":
        return jsonify({
            "success": False,
            "recognized": False,
            "message": "Akses ditolak."
        }), 403

    try:

        sesi = db.session.get(SesiPelajaran, sesi_id)

        if sesi is None:
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Sesi absensi tidak ditemukan."
            }), 404

        jadwal = db.session.get(Jadwal, sesi.jadwal_id)

        if jadwal is None:
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Jadwal pelajaran tidak ditemukan."
            }), 404

        guru_id_sesi = (
            sesi.guru_id_snapshot
            if sesi.guru_id_snapshot is not None
            else jadwal.guru_id
        )

        if guru_id_sesi != current_user.id:
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Anda tidak memiliki akses ke sesi ini."
            }), 403

        if sesi.status != "Berlangsung":
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Sesi absensi sudah tidak berlangsung."
            }), 400

        kelas_id_sesi = (
            sesi.kelas_id_snapshot
            if sesi.kelas_id_snapshot is not None
            else jadwal.kelas_id
        )

        hari_sesi = sesi.hari or jadwal.hari

        if hari_sesi != hari_lokal_hari_ini():
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Sesi ini bukan jadwal untuk hari ini."
            }), 400

        if "image" not in request.files:
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Gambar kamera tidak ditemukan."
            }), 400

        file = request.files["image"]

        if file.filename == "":
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Gambar belum dipilih."
            }), 400

        image_bytes = file.read()

        if not image_bytes:
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Gambar kosong."
            }), 400

        image_array = np.frombuffer(
            image_bytes,
            np.uint8
        )

        frame = cv2.imdecode(
            image_array,
            cv2.IMREAD_COLOR
        )

        if frame is None:
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Gambar tidak dapat dibaca."
            }), 400

        hasil_ai = face_ai.process_face(frame)
        if not hasil_ai.get("success", False):

            return jsonify({
                "success": False,
                "recognized": False,
                "message": hasil_ai.get(
                    "message",
                    "Wajah belum lolos validasi AI."
                ),
                "face_count": hasil_ai.get("face_count", 0),
                "hand_detected": hasil_ai.get(
                    "hand_detected", False
                ),
                "occluded": hasil_ai.get(
                    "occluded", False
                ),
                "quality_checks": hasil_ai.get(
                    "quality_checks", {}
                )
            }), 200

        potongan_wajah = hasil_ai.get("face_crop")

        if potongan_wajah is None or potongan_wajah.size == 0:
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Potongan wajah tidak valid."
            }), 200

        encoding_wajah = face_cnn.get_embedding(
            potongan_wajah,
            color_order="BGR"
        )

        if encoding_wajah.shape != (128,):
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Dimensi embedding CNN500 tidak valid."
            }), 200

        daftar_siswa = Siswa.query.filter_by(
            kelas_id=kelas_id_sesi
        ).all()

        for i in range(len(daftar_siswa)):
            for j in range(i + 1, len(daftar_siswa)):

                siswa_a = daftar_siswa[i]
                siswa_b = daftar_siswa[j]

                if not siswa_a.face_encoding or not siswa_b.face_encoding:
                    continue

                emb_a = np.asarray(
                    json.loads(siswa_a.face_encoding),
                    dtype=np.float32
                )

                emb_b = np.asarray(
                    json.loads(siswa_b.face_encoding),
                    dtype=np.float32
                )

                if emb_a.shape != (128,) or emb_b.shape != (128,):
                    continue

                norma_a = np.linalg.norm(emb_a)
                norma_b = np.linalg.norm(emb_b)

                if norma_a <= 1e-12 or norma_b <= 1e-12:
                    continue

                similarity_db = float(
                    np.dot(emb_a, emb_b) /
                    (norma_a * norma_b)
                )

                print(
                    f"[DEBUG DATABASE] "
                    f"{siswa_a.nama} vs {siswa_b.nama} "
                    f"= {similarity_db:.6f}"
                )

        siswa_cocok = None
        similarity_terbaik = -1.0

        for siswa in daftar_siswa:

            if not siswa.face_encoding:
                continue

            try:
                encoding_tersimpan = np.asarray(
                    json.loads(siswa.face_encoding),
                    dtype=np.float32
                )

                if encoding_tersimpan.shape != (128,):
                    continue

                if not np.all(np.isfinite(encoding_tersimpan)):
                    continue

                norma_tersimpan = np.linalg.norm(
                    encoding_tersimpan
                )

                norma_input = np.linalg.norm(
                    encoding_wajah
                )

                if norma_tersimpan <= 1e-12 or norma_input <= 1e-12:
                    continue

                similarity = float(
                    np.dot(
                        encoding_tersimpan,
                        encoding_wajah
                    ) / (norma_tersimpan * norma_input)
                )

                print(
                    f"[DEBUG CNN500] "
                    f"Nama: {siswa.nama} | "
                    f"NIS: {siswa.nis} | "
                    f"Similarity: {similarity:.6f} | "
                    f"Norm: {norma_tersimpan:.6f}"
                )

                if similarity > similarity_terbaik:
                    similarity_terbaik = similarity
                    siswa_cocok = siswa

            except (ValueError, TypeError, json.JSONDecodeError) as error:

                print(
                    f"ERROR ENCODING SISWA {siswa.id}:",
                    error
                )

        if siswa_cocok is None:
            return jsonify({
                "success": False,
                "recognized": False,
                "message": "Belum ada embedding CNN500 siswa yang valid."
            }), 200

        return jsonify({
            "success": True,
            "recognized": True,
            "message": "Wajah berhasil dicocokkan!",
            "siswa_id": siswa_cocok.id,
            "nama": siswa_cocok.nama,
            "nis": siswa_cocok.nis,
            "similarity": round(float(similarity_terbaik), 4)
        })


    

    except Exception as error:

        db.session.rollback()

        print("ERROR SCAN WAJAH:", error)

        return jsonify({
            "success": False,
            "recognized": False,
            "message": "Terjadi kesalahan saat memproses wajah."
        }), 500

@app.route("/api/catat-absensi/<int:sesi_id>", methods=["POST"])
@login_required
def catat_absensi(sesi_id):

    if current_user.role != "guru":
        return jsonify({
            "success": False,
            "message": "Akses ditolak."
        }), 403

    try:

        data = request.get_json(silent=True) or {}

        siswa_id = data.get("siswa_id")
        jenis = data.get("jenis")

        if not siswa_id or jenis not in ["masuk", "keluar"]:
            return jsonify({
                "success": False,
                "message": "Data absensi tidak valid."
            }), 400

        sesi = db.session.get(SesiPelajaran, sesi_id)

        if sesi is None:
            return jsonify({
                "success": False,
                "message": "Sesi absensi tidak ditemukan."
            }), 404

        jadwal = db.session.get(Jadwal, sesi.jadwal_id)

        if jadwal is None:
            return jsonify({
                "success": False,
                "message": "Jadwal pelajaran tidak ditemukan."
            }), 404

        guru_id_sesi = (
            sesi.guru_id_snapshot
            if sesi.guru_id_snapshot is not None
            else jadwal.guru_id
        )

        if guru_id_sesi != current_user.id:
            return jsonify({
                "success": False,
                "message": "Anda tidak memiliki akses ke sesi ini."
            }), 403

        if sesi.status != "Berlangsung":
            return jsonify({
                "success": False,
                "message": "Sesi absensi sudah tidak berlangsung."
            }), 400

        kelas_id_sesi = (
            sesi.kelas_id_snapshot
            if sesi.kelas_id_snapshot is not None
            else jadwal.kelas_id
        )

        hari_sesi = sesi.hari or jadwal.hari

        if hari_sesi != hari_lokal_hari_ini():
            return jsonify({
                "success": False,
                "message": "Sesi ini bukan jadwal untuk hari ini."
            }), 400

        siswa = Siswa.query.filter_by(
            id=int(siswa_id),
            kelas_id=kelas_id_sesi
        ).first()

        if siswa is None:
            return jsonify({
                "success": False,
                "message": "Siswa tidak ditemukan dalam kelas sesi ini."
            }), 404

        sekarang = waktu_lokal_sekarang()

        jam_mulai = ubah_jam_ke_time(
            sesi.jam_mulai or jadwal.jam_mulai
        )

        jam_selesai = ubah_jam_ke_time(
            sesi.jam_selesai or jadwal.jam_selesai
        )

        if jam_mulai is None or jam_selesai is None:
            return jsonify({
                "success": False,
                "message": "Jam jadwal tidak valid."
            }), 400

        waktu_mulai = datetime.combine(
            sekarang.date(),
            jam_mulai
        )

        waktu_selesai = datetime.combine(
            sekarang.date(),
            jam_selesai
        )

        if jenis == "masuk":

            batas_awal = waktu_mulai - timedelta(minutes=5)
            batas_akhir = waktu_mulai + timedelta(minutes=15)

            if sekarang < batas_awal:
                return jsonify({
                    "success": False,
                    "message": (
                        "Absensi masuk belum dibuka. "
                        "Absensi dibuka 5 menit sebelum pelajaran dimulai."
                    )
                }), 400

            if sekarang > batas_akhir:
                return jsonify({
                    "success": False,
                    "message": (
                        "Batas waktu absensi masuk sudah berakhir. "
                        "Silakan hubungi guru."
                    )
                }), 400

        elif jenis == "keluar":

            batas_awal = waktu_selesai - timedelta(minutes=5)
            batas_akhir = waktu_selesai + timedelta(minutes=15)

            if sekarang < batas_awal:
                return jsonify({
                    "success": False,
                    "message": (
                        "Absensi keluar belum dibuka. "
                        "Absensi keluar dibuka 5 menit sebelum pelajaran selesai."
                    )
                }), 400

            if sekarang > batas_akhir:
                return jsonify({
                    "success": False,
                    "message": (
                        "Batas waktu absensi keluar sudah berakhir. "
                        "Silakan hubungi guru."
                    )
                }), 400

        absensi = Absensi.query.filter_by(
            sesi_id=sesi.id,
            siswa_id=siswa.id
        ).first()

        if absensi is None:

            if jenis == "keluar":
                return jsonify({
                    "success": False,
                    "message": (
                        "Siswa belum melakukan absensi masuk."
                    )
                }), 400

            absensi = Absensi(
                sesi_id=sesi.id,
                siswa_id=siswa.id,
                status="Hadir",
                waktu_masuk=sekarang
            )

            db.session.add(absensi)

        else:

            if jenis == "masuk":

                if absensi.waktu_masuk is not None:
                    return jsonify({
                        "success": False,
                        "message": "Siswa sudah melakukan absensi masuk."
                    }), 400

                absensi.waktu_masuk = sekarang
                absensi.status = "Hadir"

            elif jenis == "keluar":

                if absensi.waktu_masuk is None:
                    return jsonify({
                        "success": False,
                        "message": "Siswa belum melakukan absensi masuk."
                    }), 400

                if absensi.waktu_keluar is not None:
                    return jsonify({
                        "success": False,
                        "message": "Siswa sudah melakukan absensi keluar."
                    }), 400

                absensi.waktu_keluar = sekarang

        db.session.commit()

        if jenis == "masuk":
            pesan = "Absensi masuk berhasil dicatat!"
        else:
            pesan = "Absensi keluar berhasil dicatat!"

        return jsonify({
            "success": True,
            "message": pesan,
            "siswa": siswa.nama
        })

    except ValueError:
        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "ID siswa tidak valid."
        }), 400

    except Exception as error:
        db.session.rollback()

        print("ERROR CATAT ABSENSI:", error)

        return jsonify({
            "success": False,
            "message": "Terjadi kesalahan saat menyimpan absensi."
        }), 500

@app.route(
    "/guru/absensi/verifikasi/<int:sesi_id>",
    methods=["GET", "POST"]
)
@login_required
def verifikasi_absensi(sesi_id):

    if current_user.role != "guru":
        return "Akses ditolak!", 403

    sesi = db.get_or_404(SesiPelajaran, sesi_id)
    jadwal = db.session.get(Jadwal, sesi.jadwal_id)

    if jadwal is None:
        return "Jadwal tidak ditemukan!", 404

    guru_id_sesi = (
        sesi.guru_id_snapshot
        if sesi.guru_id_snapshot is not None
        else jadwal.guru_id
    )

    if guru_id_sesi != current_user.id:
        return "Akses ditolak!", 403

    kelas_id_sesi = (
        sesi.kelas_id_snapshot
        if sesi.kelas_id_snapshot is not None
        else jadwal.kelas_id
    )

    kelas = db.session.get(Kelas, kelas_id_sesi)

    if kelas is None:
        return "Kelas tidak ditemukan!", 404

    if request.method == "POST":
        absensi_id = request.form.get("absensi_id", type=int)

        if absensi_id is None:
            flash("ID absensi tidak valid.", "error")
            return redirect(url_for(
                "verifikasi_absensi",
                sesi_id=sesi.id
            ))

        absensi = db.session.get(Absensi, absensi_id)

        if absensi is None or absensi.sesi_id != sesi.id:
            flash("Data absensi tidak ditemukan.", "error")
            return redirect(url_for(
                "verifikasi_absensi",
                sesi_id=sesi.id
            ))

        if not absensi.waktu_masuk or not absensi.waktu_keluar:
            flash(
                "Absensi belum lengkap. Check-in dan check-out harus tersedia.",
                "error"
            )
            return redirect(url_for(
                "verifikasi_absensi",
                sesi_id=sesi.id
            ))

        if not absensi.diverifikasi:
            absensi.diverifikasi = True
            db.session.commit()
            flash("Absensi berhasil diverifikasi.", "success")
        else:
            flash("Absensi sudah diverifikasi sebelumnya.", "info")

        return redirect(url_for(
            "verifikasi_absensi",
            sesi_id=sesi.id
        ))

    daftar_absensi = Absensi.query.filter_by(
        sesi_id=sesi.id
    ).all()

    siswa_by_id = {
        siswa.id: siswa
        for siswa in Siswa.query.filter_by(
            kelas_id=kelas_id_sesi
        ).all()
    }

    daftar_absensi_dengan_siswa = [
        (absensi, siswa_by_id.get(absensi.siswa_id))
        for absensi in daftar_absensi
    ]

    return render_template(
        "teacher/verifikasi.html",
        sesi=sesi,
        jadwal=jadwal,
        kelas=kelas,
        daftar_absensi=daftar_absensi_dengan_siswa,
        siswa_by_id=siswa_by_id
    )

@app.route("/guru/absensi/tutup/<int:sesi_id>", methods=["POST"])
@login_required
def tutup_sesi_absensi(sesi_id):

    if current_user.role != "guru":
        return "Akses ditolak!", 403

    sesi = db.get_or_404(SesiPelajaran, sesi_id)

    jadwal = db.session.get(Jadwal, sesi.jadwal_id)

    if jadwal is None:
        return "Jadwal tidak ditemukan!", 404

    guru_id_sesi = (
        sesi.guru_id_snapshot
        if sesi.guru_id_snapshot is not None
        else jadwal.guru_id
    )

    if guru_id_sesi != current_user.id:
        return "Akses ditolak!", 403

    try:
        sesi.status = "Selesai"

        db.session.commit()

        flash("Sesi absensi berhasil ditutup!", "success")

    except Exception as error:
        db.session.rollback()

        print("ERROR TUTUP SESI:", error)

        flash("Gagal menutup sesi absensi!", "error")

    return redirect(
        url_for("guru_absensi")
    )


@app.route("/guru/laporan")
@login_required
def guru_laporan():

    if current_user.role != "guru":
        return "Akses ditolak!", 403
    tanggal_input = request.args.get("tanggal")

    if tanggal_input:
        try:
            tanggal_aktif = datetime.strptime(
                tanggal_input, "%Y-%m-%d"
            ).date()
        except ValueError:
            tanggal_aktif = tanggal_lokal_hari_ini()
    else:
        tanggal_aktif = tanggal_lokal_hari_ini()
    query_kalender = SesiPelajaran.query.filter(
        db.or_(
            SesiPelajaran.guru_id_snapshot == current_user.id,
            db.and_(
                SesiPelajaran.guru_id_snapshot.is_(None),
                SesiPelajaran.jadwal_id.in_(
                    db.session.query(Jadwal.id).filter_by(
                        guru_id=current_user.id
                    )
                )
            )
        )
    ).all()

    tanggal_ada_aktivitas = sorted({
        sesi.tanggal.isoformat()
        for sesi in query_kalender
        if sesi.tanggal
    })
    query_sesi = SesiPelajaran.query.filter(
        db.or_(
            SesiPelajaran.guru_id_snapshot == current_user.id,
            db.and_(
                SesiPelajaran.guru_id_snapshot.is_(None),
                SesiPelajaran.jadwal_id.in_(
                    db.session.query(Jadwal.id).filter_by(
                        guru_id=current_user.id
                    )
                )
            )
        ),
        SesiPelajaran.tanggal == tanggal_aktif
    )

    daftar_sesi = query_sesi.order_by(
        SesiPelajaran.jam_mulai.asc()
    ).all()
    total_sesi = len(daftar_sesi)
    total_siswa = 0
    total_hadir = 0
    total_belum_lengkap = 0
    total_tidak_hadir = 0

    riwayat_sesi = []

    for sesi in daftar_sesi:

        jadwal = db.session.get(Jadwal, sesi.jadwal_id)

        kelas_id = (
            sesi.kelas_id_snapshot
            if sesi.kelas_id_snapshot is not None
            else jadwal.kelas_id if jadwal else None
        )

        daftar_siswa = (
            Siswa.query.filter_by(kelas_id=kelas_id).all()
            if kelas_id else []
        )

        jumlah_siswa = len(daftar_siswa)

        daftar_absensi = Absensi.query.filter_by(
            sesi_id=sesi.id
        ).all()

        absensi_map = {
            a.siswa_id: a for a in daftar_absensi
        }

        hadir = 0
        belum_lengkap = 0

        for siswa in daftar_siswa:

            absensi = absensi_map.get(siswa.id)

            if absensi and absensi.waktu_masuk:
                if absensi.waktu_keluar:
                    hadir += 1
                else:
                    belum_lengkap += 1

        tidak_hadir = jumlah_siswa - hadir - belum_lengkap

        total_siswa += jumlah_siswa
        total_hadir += hadir
        total_belum_lengkap += belum_lengkap
        total_tidak_hadir += tidak_hadir

        persentase = (
            round((hadir / jumlah_siswa) * 100, 1)
            if jumlah_siswa else 0
        )

        riwayat_sesi.append({
            "sesi": sesi,
            "status_tampilan": (
                "Selesai"
                if sesi.tanggal < tanggal_lokal_hari_ini()
             else (sesi.status or "-")
    ),
            "mata_pelajaran": (
                sesi.mata_pelajaran
                or (jadwal.mata_pelajaran if jadwal else "-")
            ),
            "nama_kelas": (
                sesi.nama_kelas
                or (
                    db.session.get(Kelas, kelas_id).nama_kelas
                    if kelas_id and db.session.get(Kelas, kelas_id)
                    else "-"
                )
            ),
            "jam_mulai": sesi.jam_mulai,
            "jam_selesai": sesi.jam_selesai,
            "jumlah_siswa": jumlah_siswa,
            "hadir": hadir,
            "belum_lengkap": belum_lengkap,
            "tidak_hadir": tidak_hadir,
            "persentase": persentase
        })

    return render_template(
        "teacher/laporan.html",
        daftar_sesi=daftar_sesi,
        riwayat_sesi=riwayat_sesi,
        tanggal_aktif=tanggal_aktif,
        tanggal_ada_aktivitas=tanggal_ada_aktivitas,
        total_sesi=total_sesi,
        total_siswa=total_siswa,
        total_hadir=total_hadir,
        total_belum_lengkap=total_belum_lengkap,
        total_tidak_hadir=total_tidak_hadir
    )

@app.route("/guru/laporan/detail/<int:sesi_id>")
@login_required
def guru_detail_laporan(sesi_id):

    if current_user.role != "guru":
        return "Akses ditolak!", 403

    sesi = db.get_or_404(SesiPelajaran, sesi_id)

    jadwal = db.session.get(Jadwal, sesi.jadwal_id)

    if jadwal is None:
        return "Jadwal tidak ditemukan!", 404
    guru_id_sesi = (
        sesi.guru_id_snapshot
        if sesi.guru_id_snapshot is not None
        else jadwal.guru_id
    )

    if guru_id_sesi != current_user.id:
        return "Akses ditolak!", 403
    kelas_id = (
        sesi.kelas_id_snapshot
        if sesi.kelas_id_snapshot is not None
        else jadwal.kelas_id
    )

    kelas = db.session.get(Kelas, kelas_id)

    daftar_siswa = Siswa.query.filter_by(
        kelas_id=kelas_id
    ).order_by(
        Siswa.nama.asc()
    ).all()

    daftar_absensi = Absensi.query.filter_by(
        sesi_id=sesi.id
    ).all()

    absensi_map = {
        absensi.siswa_id: absensi
        for absensi in daftar_absensi
    }
    detail_siswa = []

    total_hadir = 0
    total_belum_lengkap = 0
    total_tidak_hadir = 0

    for siswa in daftar_siswa:

        absensi = absensi_map.get(siswa.id)

        if absensi and absensi.waktu_masuk:

            jam_absen = absensi.waktu_masuk.strftime("%H:%M")

            if absensi.waktu_keluar:
                status = "Hadir"
                keterangan = "-"
                total_hadir += 1
            else:
                status = "Belum Lengkap"
                keterangan = "Hanya check-in, belum check-out."
                total_belum_lengkap += 1

        else:
            status = "Tidak Hadir"
            jam_absen = "-"
            keterangan = "Tidak melakukan absensi."
            total_tidak_hadir += 1

        detail_siswa.append({
            "siswa": siswa,
            "status": status,
            "jam_absen": jam_absen,
            "keterangan": keterangan
        })

    total_siswa = len(daftar_siswa)

    data_sesi = ambil_data_sesi(sesi)

    return render_template(
        "teacher/detail_laporan.html",
        sesi=sesi,
        kelas=kelas,
        data_sesi=data_sesi,
        detail_siswa=detail_siswa,
        total_siswa=total_siswa,
        total_hadir=total_hadir,
        total_belum_lengkap=total_belum_lengkap,
        total_tidak_hadir=total_tidak_hadir
    )

def ambil_kelas_dari_sesi(sesi):
    """
    Mengambil ID kelas berdasarkan snapshot sesi.
    Jika snapshot belum tersedia, gunakan data jadwal lama.
    """
    if sesi.kelas_id_snapshot is not None:
        return sesi.kelas_id_snapshot

    jadwal = db.session.get(Jadwal, sesi.jadwal_id)

    if jadwal:
        return jadwal.kelas_id

    return None


def ambil_data_sesi(sesi):
    """
    Mengambil informasi sesi dengan mengutamakan snapshot.
    """
    jadwal = db.session.get(Jadwal, sesi.jadwal_id)

    return {
        "kelas_id": (
            sesi.kelas_id_snapshot
            if sesi.kelas_id_snapshot is not None
            else jadwal.kelas_id if jadwal else None
        ),
        "nama_kelas": (
            sesi.nama_kelas
            or (
                db.session.get(Kelas, jadwal.kelas_id).nama_kelas
                if jadwal and db.session.get(Kelas, jadwal.kelas_id)
                else "-"
            )
        ),
        "mata_pelajaran": (
            sesi.mata_pelajaran
            or (jadwal.mata_pelajaran if jadwal else "-")
        ),
        "nama_guru": (
            sesi.nama_guru
            or (
                db.session.get(User, jadwal.guru_id).nama
                if jadwal and db.session.get(User, jadwal.guru_id)
                else "-"
            )
        ),
        "jam_mulai": (
            sesi.jam_mulai
            or (jadwal.jam_mulai if jadwal else None)
        ),
        "jam_selesai": (
            sesi.jam_selesai
            or (jadwal.jam_selesai if jadwal else None)
        )
    }


@app.route("/admin/laporan")
@login_required
def admin_laporan():

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    hari_ini = tanggal_lokal_hari_ini()

    tanggal_input = request.args.get("tanggal")

    if tanggal_input:
        try:
            tanggal_aktif = datetime.strptime(
                tanggal_input,
                "%Y-%m-%d"
            ).date()
        except ValueError:
            tanggal_aktif = hari_ini
    else:
        tanggal_aktif = hari_ini

    try:
        bulan = int(request.args.get("bulan", tanggal_aktif.month))
        tahun = int(request.args.get("tahun", tanggal_aktif.year))

        if bulan < 1 or bulan > 12:
            raise ValueError

        if tahun < 2000 or tahun > 2100:
            raise ValueError

    except (ValueError, TypeError):
        bulan = tanggal_aktif.month
        tahun = tanggal_aktif.year

    kalender = calendar_module.monthcalendar(tahun, bulan)

    nama_bulan = [
        "Januari", "Februari", "Maret", "April",
        "Mei", "Juni", "Juli", "Agustus",
        "September", "Oktober", "November", "Desember"
    ][bulan - 1]
    if bulan == 1:
        bulan_sebelumnya = 12
        tahun_sebelumnya = tahun - 1
    else:
        bulan_sebelumnya = bulan - 1
        tahun_sebelumnya = tahun
    if bulan == 12:
        bulan_berikutnya = 1
        tahun_berikutnya = tahun + 1
    else:
        bulan_berikutnya = bulan + 1
        tahun_berikutnya = tahun

    awal_bulan = date(tahun, bulan, 1)

    if bulan == 12:
        awal_bulan_berikutnya = date(tahun + 1, 1, 1)
    else:
        awal_bulan_berikutnya = date(tahun, bulan + 1, 1)

    sesi_bulan = SesiPelajaran.query.filter(
        SesiPelajaran.tanggal >= awal_bulan,
        SesiPelajaran.tanggal < awal_bulan_berikutnya
    ).all()

    id_sesi_bulan = [sesi.id for sesi in sesi_bulan]

    aktivitas_tanggal = set()

    if id_sesi_bulan:
        absensi_bulan = Absensi.query.filter(
            Absensi.sesi_id.in_(id_sesi_bulan)
        ).all()

        sesi_aktif = {
            absensi.sesi_id
            for absensi in absensi_bulan
        }

        aktivitas_tanggal = {
            sesi.tanggal.strftime("%Y-%m-%d")
            for sesi in sesi_bulan
            if sesi.id in sesi_aktif
        }

    daftar_sesi = SesiPelajaran.query.filter_by(
        tanggal=tanggal_aktif
    ).order_by(
        SesiPelajaran.id.asc()
    ).all()
    sesi_per_kelas = {}

    for sesi in daftar_sesi:
        data_sesi = ambil_data_sesi(sesi)
        kelas_id = data_sesi["kelas_id"]

        if kelas_id is None:
            continue

        if kelas_id not in sesi_per_kelas:
            sesi_per_kelas[kelas_id] = []

        sesi_per_kelas[kelas_id].append(sesi)

    id_sesi = [sesi.id for sesi in daftar_sesi]

    daftar_absensi = []

    if id_sesi:
        daftar_absensi = Absensi.query.filter(
            Absensi.sesi_id.in_(id_sesi)
        ).all()

    absensi_per_sesi = {}

    for absensi in daftar_absensi:
        absensi_per_sesi.setdefault(
            absensi.sesi_id,
            {}
        )[absensi.siswa_id] = absensi

    rekap_kelas = []

    total_siswa = 0
    total_hadir = 0
    total_belum_lengkap = 0
    total_tidak_hadir = 0

    for kelas_id, sesi_kelas in sesi_per_kelas.items():

        kelas = db.session.get(Kelas, kelas_id)

        nama_kelas = (
            sesi_kelas[0].nama_kelas
            or (kelas.nama_kelas if kelas else "Kelas tidak ditemukan")
        )

        daftar_siswa = Siswa.query.filter_by(
            kelas_id=kelas_id
        ).order_by(
            Siswa.nama.asc()
        ).all()

        jumlah_siswa = len(daftar_siswa)

        hadir = 0
        belum_lengkap = 0
        tidak_hadir = 0

        for siswa in daftar_siswa:

            status_siswa = "Tidak Hadir"

            for sesi in sesi_kelas:

                absensi = absensi_per_sesi.get(
                    sesi.id, {}
                ).get(siswa.id)

                if absensi and absensi.waktu_masuk:
                    if absensi.waktu_keluar:
                        status_siswa = "Hadir"
                        break

                    status_siswa = "Belum Lengkap"

            if status_siswa == "Hadir":
                hadir += 1
            elif status_siswa == "Belum Lengkap":
                belum_lengkap += 1
            else:
                tidak_hadir += 1

        persentase = (
            round((hadir / jumlah_siswa) * 100, 1)
            if jumlah_siswa > 0
            else 0
        )

        rekap_kelas.append({
            "kelas_id": kelas_id,
            "nama_kelas": nama_kelas,
            "total_siswa": jumlah_siswa,
            "hadir": hadir,
            "belum_lengkap": belum_lengkap,
            "tidak_hadir": tidak_hadir,
            "persentase": persentase
        })

        total_siswa += jumlah_siswa
        total_hadir += hadir
        total_belum_lengkap += belum_lengkap
        total_tidak_hadir += tidak_hadir

    rekap_kelas.sort(
        key=lambda item: item["nama_kelas"]
    )

    tanggal_label = tanggal_aktif.strftime("%d-%m-%Y")

    return render_template(
        "admin/laporan.html",
        tanggal_pilihan=tanggal_input,
        tanggal_terpilih=tanggal_aktif,
        tanggal_label=tanggal_label,
        hari_ini=hari_ini,
        nama_bulan=nama_bulan,
        bulan_kalender=bulan,
        tahun_kalender=tahun,
        bulan_sebelumnya=bulan_sebelumnya,
        tahun_sebelumnya=tahun_sebelumnya,
        bulan_berikutnya=bulan_berikutnya,
        tahun_berikutnya=tahun_berikutnya,
        kalender=kalender,
        aktivitas_tanggal=aktivitas_tanggal,
        rekap_kelas=rekap_kelas,
        total_siswa=total_siswa,
        total_hadir=total_hadir,
        total_belum_lengkap=total_belum_lengkap,
        total_tidak_hadir=total_tidak_hadir
    )

@app.route("/admin/laporan/kelas/<int:kelas_id>")
@login_required
def admin_detail_laporan_kelas(kelas_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    kelas = db.get_or_404(Kelas, kelas_id)

    hari_ini = tanggal_lokal_hari_ini()

    tanggal_input = request.args.get("tanggal")

    if tanggal_input:
        try:
            tanggal_aktif = datetime.strptime(
                tanggal_input,
                "%Y-%m-%d"
            ).date()
        except ValueError:
            tanggal_aktif = hari_ini
    else:
        tanggal_aktif = hari_ini

    semua_sesi = SesiPelajaran.query.filter_by(
        tanggal=tanggal_aktif
    ).order_by(
        SesiPelajaran.id.asc()
    ).all()
    daftar_sesi = []

    for sesi in semua_sesi:
        data_sesi = ambil_data_sesi(sesi)

        if data_sesi["kelas_id"] == kelas_id:
            daftar_sesi.append(sesi)

    daftar_siswa = Siswa.query.filter_by(
        kelas_id=kelas_id
    ).order_by(
        Siswa.nama.asc()
    ).all()

    id_sesi = [sesi.id for sesi in daftar_sesi]

    daftar_absensi = []

    if id_sesi:
        daftar_absensi = Absensi.query.filter(
            Absensi.sesi_id.in_(id_sesi)
        ).all()

    absensi_per_sesi = {}

    for absensi in daftar_absensi:
        absensi_per_sesi.setdefault(
            absensi.sesi_id,
            {}
        )[absensi.siswa_id] = absensi

    rekap_mapel = []

    for sesi in daftar_sesi:

        data_sesi = ambil_data_sesi(sesi)

        hadir = 0
        belum_lengkap = 0
        tidak_hadir = 0

        for siswa in daftar_siswa:

            absensi = absensi_per_sesi.get(
                sesi.id, {}
            ).get(siswa.id)

            if absensi and absensi.waktu_masuk:
                if absensi.waktu_keluar:
                    hadir += 1
                else:
                    belum_lengkap += 1
            else:
                tidak_hadir += 1

        total = len(daftar_siswa)

        persentase = (
            round((hadir / total) * 100, 1)
            if total > 0
            else 0
        )

        rekap_mapel.append({
            "sesi": sesi,
            "mata_pelajaran": data_sesi["mata_pelajaran"],
            "nama_guru": data_sesi["nama_guru"],
            "jam_mulai": data_sesi["jam_mulai"],
            "jam_selesai": data_sesi["jam_selesai"],
            "hadir": hadir,
            "belum_lengkap": belum_lengkap,
            "tidak_hadir": tidak_hadir,
            "persentase": persentase
        })

    return render_template(
        "admin/detail_laporan_kelas.html",
        kelas=kelas,
        tanggal_aktif=tanggal_aktif,
        daftar_siswa=daftar_siswa,
        daftar_sesi=daftar_sesi,
        daftar_absensi=daftar_absensi,
        absensi_per_sesi=absensi_per_sesi,
        rekap_mapel=rekap_mapel
    )

@app.route("/admin/laporan/<int:sesi_id>")
@login_required
def admin_detail_laporan(sesi_id):

    if current_user.role != "admin":
        return "Akses ditolak!", 403

    sesi = db.get_or_404(SesiPelajaran, sesi_id)

    daftar_absensi = Absensi.query.filter_by(
        sesi_id=sesi.id
    ).all()

    siswa_by_id = {
        siswa.id: siswa
        for siswa in Siswa.query.all()
    }

    return render_template(
        "admin/detail_laporan.html",
        sesi=sesi,
        daftar_absensi=daftar_absensi,
        siswa_by_id=siswa_by_id
    )

@app.route("/profil")
@login_required
def profil():

    return render_template(
        "profil.html",
        user=current_user
    )

@app.errorhandler(404)
def halaman_tidak_ditemukan(error):

    return render_template(
        "errors/404.html"
    ), 404


@app.errorhandler(500)
def kesalahan_server(error):

    db.session.rollback()

    return render_template(
        "errors/500.html"
    ), 500

@app.route("/api/validasi-wajah-live", methods=["POST"])
@login_required
def validasi_wajah_live():

    try:
        file = request.files.get("image")

        if file is None:
            return jsonify({
                "success": False,
                "message": "Gambar kamera tidak ditemukan."
            }), 400

        image_bytes = file.read()

        if not image_bytes:
            return jsonify({
                "success": False,
                "message": "Gambar kamera kosong."
            }), 400

        image_array = np.frombuffer(
            image_bytes, np.uint8
        )

        frame = cv2.imdecode(
            image_array, cv2.IMREAD_COLOR
        )

        if frame is None:
            return jsonify({
                "success": False,
                "message": "Format gambar tidak valid."
            }), 400
        result = face_ai.process_face(frame)

        processed_frame = result.get("frame")

        if processed_frame is None:
            return jsonify({
                "success": False,
                "message": "Gagal memproses overlay AI."
            }), 500
        difference = cv2.absdiff(
            processed_frame,
            frame
        )
        alpha = np.max(difference, axis=2)
        alpha = np.clip(
            alpha.astype(np.float32) * 4,
            0,
            255
        ).astype(np.uint8)
        overlay = cv2.cvtColor(
            processed_frame,
            cv2.COLOR_BGR2BGRA
        )

        overlay[:, :, 3] = alpha
        encoded_success, buffer = cv2.imencode(
            ".png",
            overlay,
            [cv2.IMWRITE_PNG_COMPRESSION, 3]
        )

        if not encoded_success:
            return jsonify({
                "success": False,
                "message": "Gagal membuat overlay AI."
            }), 500

        image_base64 = base64.b64encode(
            buffer.tobytes()
        ).decode("utf-8")

        return jsonify({
            "success": result.get("success", False),
            "message": result.get(
                "message", "Validasi selesai."
            ),
            "face_count": result.get("face_count", 0),
            "hand_detected": result.get(
                "hand_detected", False
            ),
            "occluded": result.get("occluded", False),
            "normal_probability": result.get(
                "normal_probability", 0
            ),
            "occluded_probability": result.get(
                "occluded_probability", 0
            ),
            "quality_checks": result.get(
                "quality_checks", {}
            ),
            "frame": (
                "data:image/png;base64,"
                + image_base64
            )
        })

    except Exception as error:

        print("ERROR LIVE FACE VALIDATION:", error)

        return jsonify({
            "success": False,
            "message": "Terjadi kesalahan pada mesin AI."
        }), 500


if __name__ == "__main__":
    app.run(
        debug=True,
        use_reloader=False
    )
