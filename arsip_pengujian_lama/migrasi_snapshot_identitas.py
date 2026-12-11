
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

        cursor.execute("PRAGMA table_info(sesi_pelajaran)")

        kolom = {
            item[1] for item in cursor.fetchall()
        }

        if "guru_id_snapshot" not in kolom:
            cursor.execute("""
                ALTER TABLE sesi_pelajaran
                ADD COLUMN guru_id_snapshot INTEGER
            """)
            print("Kolom guru_id_snapshot ditambahkan.")

        if "kelas_id_snapshot" not in kolom:
            cursor.execute("""
                ALTER TABLE sesi_pelajaran
                ADD COLUMN kelas_id_snapshot INTEGER
            """)
            print("Kolom kelas_id_snapshot ditambahkan.")

        # Isi identitas sesi lama berdasarkan jadwal yang tersedia.
        cursor.execute("""
            UPDATE sesi_pelajaran
            SET
                guru_id_snapshot = COALESCE(
                    guru_id_snapshot,
                    (
                        SELECT guru_id
                        FROM jadwal
                        WHERE jadwal.id = sesi_pelajaran.jadwal_id
                    )
                ),
                kelas_id_snapshot = COALESCE(
                    kelas_id_snapshot,
                    (
                        SELECT kelas_id
                        FROM jadwal
                        WHERE jadwal.id = sesi_pelajaran.jadwal_id
                    )
                )
        """)

        koneksi.commit()

        print("MIGRASI IDENTITAS SNAPSHOT BERHASIL!")

    except Exception as error:
        koneksi.rollback()
        print("MIGRASI GAGAL:", error)

    finally:
        koneksi.close()


if __name__ == "__main__":
    migrasi()
