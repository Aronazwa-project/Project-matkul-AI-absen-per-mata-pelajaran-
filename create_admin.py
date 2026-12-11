
from getpass import getpass
from werkzeug.security import generate_password_hash

from app import app
from extensions import db
from modules.models import User


with app.app_context():

    print("=== PEMBUATAN AKUN ADMIN SMA X ===")

    username = input("Masukkan username Admin: ").strip()
    nama = input("Masukkan nama Admin: ").strip()
    password = getpass("Masukkan password Admin: ")
    konfirmasi = getpass("Ulangi password Admin: ")

    if not username or not nama or not password:
        print("Semua kolom wajib diisi!")
    elif password != konfirmasi:
        print("Password tidak sama!")
    elif len(password) < 8:
        print("Password minimal 8 karakter!")
    elif User.query.filter_by(username=username).first():
        print("Username sudah digunakan!")
    else:
        admin = User(
            username=username,
            password=generate_password_hash(password),
            role="admin",
            nama=nama
        )

        db.session.add(admin)
        db.session.commit()

        print("\nAKUN ADMIN BERHASIL DIBUAT!")
        print("Username:", username)
        print("Role: admin")
