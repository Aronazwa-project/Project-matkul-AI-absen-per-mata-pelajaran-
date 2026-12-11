
import sqlite3
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

DATABASE_PATH = os.path.join(
    BASE_DIR,
    "database",
    "attendance.db"
)

KOLOM_SESI = {
    "nama_guru": "VARCHAR(150)",
    "nama_kelas": "VARCHAR(50)",
    "mata_pelajaran": "VARCHAR(100)",
    "hari": "VARCHAR(20)",
    "jam_mulai": "VARCHAR(10)",
    "jam_selesai": "VARCHAR(10)"
}


def migrasi_database():

    if not os.path.exists(DATABASE_PATH):
        print("ERROR: Database tidak ditemukan!")
        return

    koneksi = sqlite3.connect(DATABASE_PATH)

    try:
        cursor = koneksi.cursor()
        cursor.execute("""
            PRAGMA table_info(sesi_pelajaran)
        """)

        kolom_tersedia = {
            kolom[1] for kolom in cursor.fetchall()
        }

        if not kolom_tersedia:
            print("ERROR: Tabel sesi_pelajaran tidak ditemukan!")
            return
        for nama_kolom, tipe_kolom in KOLOM_SESI.items():

            if nama_kolom not in kolom_tersedia:

                cursor.execute(
                    f"""
                    ALTER TABLE sesi_pelajaran
                    ADD COLUMN {nama_kolom} {tipe_kolom}
                    """
                )

                print(f"Kolom {nama_kolom} berhasil ditambahkan.")

            else:
                print(f"Kolom {nama_kolom} sudah tersedia.")
        cursor.execute("""
            UPDATE sesi_pelajaran
            SET
                nama_guru = COALESCE(
                    nama_guru,
                    (
                        SELECT user.nama
                        FROM jadwal
                        JOIN user ON user.id = jadwal.guru_id
                        WHERE jadwal.id = sesi_pelajaran.jadwal_id
                    )
                ),

                nama_kelas = COALESCE(
                    nama_kelas,
                    (
                        SELECT kelas.nama_kelas
                        FROM jadwal
                        JOIN kelas ON kelas.id = jadwal.kelas_id
                        WHERE jadwal.id = sesi_pelajaran.jadwal_id
                    )
                ),

                mata_pelajaran = COALESCE(
                    mata_pelajaran,
                    (
                        SELECT jadwal.mata_pelajaran
                        FROM jadwal
                        WHERE jadwal.id = sesi_pelajaran.jadwal_id
                    )
                ),

                hari = COALESCE(
                    hari,
                    (
                        SELECT jadwal.hari
                        FROM jadwal
                        WHERE jadwal.id = sesi_pelajaran.jadwal_id
                    )
                ),

                jam_mulai = COALESCE(
                    jam_mulai,
                    (
                        SELECT jadwal.jam_mulai
                        FROM jadwal
                        WHERE jadwal.id = sesi_pelajaran.jadwal_id
                    )
                ),

                jam_selesai = COALESCE(
                    jam_selesai,
                    (
                        SELECT jadwal.jam_selesai
                        FROM jadwal
                        WHERE jadwal.id = sesi_pelajaran.jadwal_id
                    )
                )
        """)

        jumlah = cursor.rowcount

        koneksi.commit()

        print("\n================================")
        print("MIGRASI DATABASE BERHASIL!")
        print("================================")
        print("Jumlah sesi diperiksa:", jumlah)
        print("Snapshot jadwal berhasil disiapkan.")

    except Exception as error:

        koneksi.rollback()

        print("MIGRASI GAGAL:", error)

    finally:
        koneksi.close()


if __name__ == "__main__":
    migrasi_database()
