from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from database import DEFAULT_DB_PATH, buat_koneksi, inisialisasi_database

DATA_STUDIO = [
    (1, "Studio 1", 48, "Regular"),
    (2, "Studio 2", 48, "Premiere"),
]

DATA_FILM = [
    (
        1,
        "Laskar Bintang",
        "Petualangan",
        118,
        "SU",
        "Kisah sekelompok remaja yang berjuang meraih mimpi melalui festival sains nasional.",
    ),
    (
        2,
        "Senja di Kota Tua",
        "Drama",
        105,
        "13+",
        "Dua sahabat lama kembali bertemu di sebuah kafe bersejarah dan membuka rahasia masa lalu.",
    ),
    (
        3,
        "Jejak Bayangan",
        "Thriller",
        125,
        "17+",
        "Seorang detektif muda memecahkan kasus hilangnya arsip penting di perpustakaan kota.",
    ),
    (
        4,
        "Harmoni Nusantara",
        "Musikal",
        110,
        "SU",
        "Perjalanan seorang musisi daerah menggabungkan alat musik tradisional dan modern.",
    ),
    (
        5,
        "Orbit Terakhir",
        "Fiksi Ilmiah",
        132,
        "13+",
        "Misi penyelamatan satelit komunikasi yang membawa harapan bagi seluruh wilayah kepulauan.",
    ),
]


def buat_data_jadwal():
    """Membuat 10 jadwal tayang relatif terhadap tanggal eksekusi seeder."""
    besok = datetime.now() + timedelta(days=1)
    lusa = datetime.now() + timedelta(days=2)
    t1 = besok.strftime("%Y-%m-%d")
    t2 = lusa.strftime("%Y-%m-%d")

    return [
        # (id_jadwal, id_film, id_studio, tanggal, jam_tayang, harga)
        (1, 1, 1, t1, "10:00", 40000),
        (2, 1, 2, t2, "13:00", 45000),
        (3, 2, 1, t1, "13:00", 40000),
        (4, 2, 2, t1, "10:00", 40000),
        (5, 3, 1, t1, "16:00", 50000),
        (6, 3, 2, t2, "16:00", 50000),
        (7, 4, 2, t1, "13:00", 40000),
        (8, 4, 1, t2, "10:00", 40000),
        (9, 5, 2, t1, "16:00", 55000),
        (10, 5, 1, t2, "16:00", 55000),
    ]


def jalankan_seed(db_path=None):
    """Mengisi data awal secara idempoten (tidak menggandakan data jika dijalankan ulang)."""
    path = db_path or DEFAULT_DB_PATH
    inisialisasi_database(path)

    conn = buat_koneksi(path)
    try:
        # Studio
        for studio in DATA_STUDIO:
            conn.execute(
                "INSERT OR IGNORE INTO studio (id_studio, nama_studio, kapasitas, tipe_studio) VALUES (?, ?, ?, ?)",
                studio,
            )

        # Film
        for film in DATA_FILM:
            conn.execute(
                "INSERT OR IGNORE INTO film (id_film, judul, genre, durasi, rating_usia, sinopsis) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                film,
            )

        # Jadwal (hanya masukkan jika tabel jadwal masih kosong agar aman saat dijalankan ulang)
        jumlah_jadwal = conn.execute("SELECT COUNT(*) AS jumlah FROM jadwal").fetchone()["jumlah"]
        if jumlah_jadwal == 0:
            for jadwal in buat_data_jadwal():
                conn.execute(
                    "INSERT OR IGNORE INTO jadwal (id_jadwal, id_film, id_studio, tanggal, jam_tayang, harga) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    jadwal,
                )

        # Admin default
        admin_ada = conn.execute("SELECT 1 FROM admin WHERE username = ?", ("admin",)).fetchone()
        if admin_ada is None:
            password_hash = generate_password_hash("admin123")
            conn.execute(
                "INSERT INTO admin (username, password_hash) VALUES (?, ?)",
                ("admin", password_hash),
            )

        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    jalankan_seed()
    print("Seed data CineBook selesai.")
    print("Akun admin default -> username: admin | password: admin123")
