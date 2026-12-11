
import sqlite3
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

DATABASE_PATH = os.path.join(
    BASE_DIR,
    "database",
    "attendance.db"
)

def migrasi():

    koneksi = sqlite3.connect(DATABASE_PATH)

    try:
        cursor = koneksi.cursor()

        cursor.execute("PRAGMA table_info(jadwal)")

        kolom = {
            data[1] for data in cursor.fetchall()
        }

        if "aktif" not in kolom:

            cursor.execute("""
                ALTER TABLE jadwal
                ADD COLUMN aktif BOOLEAN NOT NULL DEFAULT 1
            """)

            print("Kolom aktif berhasil ditambahkan.")

        else:
            print("Kolom aktif sudah tersedia.")

        koneksi.commit()

        print("MIGRASI JADWAL BERHASIL!")

    except Exception as error:

        koneksi.rollback()
        print("MIGRASI GAGAL:", error)

    finally:
        koneksi.close()


if __name__ == "__main__":
    migrasi()
