from datetime import datetime
from extensions import db
from flask_login import UserMixin

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    nama = db.Column(db.String(150), nullable=False)

    aktif = db.Column(
        db.Boolean,
        nullable=False,
        default=True
    )

class Kelas(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama_kelas = db.Column(db.String(50), unique=True, nullable=False)

class Siswa(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nis = db.Column(db.String(30), unique=True, nullable=False)
    nama = db.Column(db.String(150), nullable=False)

    kelas_id = db.Column(
        db.Integer,
        db.ForeignKey("kelas.id"),
        nullable=False
    )

    face_encoding = db.Column(db.Text, nullable=True)

    kelas = db.relationship("Kelas", backref="siswa")

class Jadwal(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    guru_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    kelas_id = db.Column(
        db.Integer,
        db.ForeignKey("kelas.id"),
        nullable=False
    )

    mata_pelajaran = db.Column(db.String(100), nullable=False)
    hari = db.Column(db.String(20), nullable=False)
    jam_mulai = db.Column(db.String(10), nullable=False)
    jam_selesai = db.Column(db.String(10), nullable=False)
    aktif = db.Column(
        db.Boolean,
        nullable=False,
        default=True,
        server_default=db.true()
    )

class SesiPelajaran(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    jadwal_id = db.Column(
        db.Integer,
        db.ForeignKey("jadwal.id"),
        nullable=False
    )

    tanggal = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(30), default="Berlangsung")
    nama_guru = db.Column(db.String(150), nullable=True)
    nama_kelas = db.Column(db.String(50), nullable=True)
    mata_pelajaran = db.Column(db.String(100), nullable=True)
    hari = db.Column(db.String(20), nullable=True)
    jam_mulai = db.Column(db.String(10), nullable=True)
    jam_selesai = db.Column(db.String(10), nullable=True)

    guru_id_snapshot = db.Column(db.Integer, nullable=True)
    kelas_id_snapshot = db.Column(db.Integer, nullable=True)

class Absensi(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    siswa_id = db.Column(
        db.Integer,
        db.ForeignKey("siswa.id"),
        nullable=False
    )

    sesi_id = db.Column(
        db.Integer,
        db.ForeignKey("sesi_pelajaran.id"),
        nullable=False
    )

    waktu_masuk = db.Column(db.DateTime, nullable=True)
    waktu_keluar = db.Column(db.DateTime, nullable=True)

    status = db.Column(
        db.String(40),
        default="Pending Verification"
    )

    diverifikasi = db.Column(db.Boolean, default=False)
    waktu_dibuat = db.Column(db.DateTime, default=datetime.now)
