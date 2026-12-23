import os
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "cinebook.db")


def buat_koneksi(db_path=None):
    """Membuka koneksi SQLite dengan foreign key aktif."""
    path = db_path or DEFAULT_DB_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def inisialisasi_database(db_path=None):
    """Membuat tabel-tabel database CineBook jika belum ada."""
    conn = buat_koneksi(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS film (
                id_film INTEGER PRIMARY KEY,
                judul TEXT NOT NULL,
                genre TEXT,
                durasi INTEGER,
                rating_usia TEXT,
                sinopsis TEXT
            );

            CREATE TABLE IF NOT EXISTS studio (
                id_studio INTEGER PRIMARY KEY,
                nama_studio TEXT NOT NULL,
                kapasitas INTEGER,
                tipe_studio TEXT NOT NULL DEFAULT 'Regular'
            );

            CREATE TABLE IF NOT EXISTS tarif_tiket (
                id_tarif INTEGER PRIMARY KEY,
                tipe_studio TEXT NOT NULL,
                kategori_hari TEXT NOT NULL,
                harga INTEGER NOT NULL,
                UNIQUE(tipe_studio, kategori_hari)
            );

            CREATE TABLE IF NOT EXISTS hari_libur (
                id_libur INTEGER PRIMARY KEY,
                tanggal TEXT UNIQUE NOT NULL,
                keterangan TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pengaturan (
                kunci TEXT PRIMARY KEY,
                nilai TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS jadwal (
                id_jadwal INTEGER PRIMARY KEY,
                id_film INTEGER REFERENCES film(id_film),
                id_studio INTEGER REFERENCES studio(id_studio),
                tanggal TEXT,
                jam_tayang TEXT,
                harga INTEGER
            );

            CREATE TABLE IF NOT EXISTS customer (
                id_customer INTEGER PRIMARY KEY,
                nama_lengkap TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                nomor_hp TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                waktu_daftar TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pemesanan (
                id_pemesanan INTEGER PRIMARY KEY,
                kode_booking TEXT UNIQUE,
                id_jadwal INTEGER REFERENCES jadwal(id_jadwal),
                id_customer INTEGER REFERENCES customer(id_customer),
                nama_pelanggan TEXT,
                harga_tiket INTEGER,
                subtotal INTEGER,
                biaya_layanan INTEGER,
                total_harga INTEGER,
                metode_pembayaran TEXT,
                status TEXT,
                waktu_pemesanan TEXT,
                batas_waktu_pembayaran TEXT,
                waktu_pembayaran TEXT
            );

            CREATE TABLE IF NOT EXISTS detail_pemesanan (
                id_detail INTEGER PRIMARY KEY,
                id_pemesanan INTEGER REFERENCES pemesanan(id_pemesanan),
                id_jadwal INTEGER REFERENCES jadwal(id_jadwal),
                nomor_kursi TEXT,
                aktif INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS admin (
                id_admin INTEGER PRIMARY KEY,
                username TEXT UNIQUE,
                password_hash TEXT
            );
            """
        )
        # Migrasi aman kolom tambahan pada studio, pemesanan, dan detail_pemesanan
        kolom_studio = [
            row["name"] for row in conn.execute("PRAGMA table_info(studio)").fetchall()
        ]
        if "tipe_studio" not in kolom_studio:
            conn.execute(
                "ALTER TABLE studio ADD COLUMN tipe_studio TEXT NOT NULL DEFAULT 'Regular'"
            )
            # Berikan contoh tipe studio Premiere pada studio 2 saat migrasi pertama
            conn.execute(
                "UPDATE studio SET tipe_studio = 'Premiere' WHERE id_studio = 2"
            )

        kolom_pemesanan = [
            row["name"] for row in conn.execute("PRAGMA table_info(pemesanan)").fetchall()
        ]
        if "id_customer" not in kolom_pemesanan:
            conn.execute(
                "ALTER TABLE pemesanan ADD COLUMN id_customer INTEGER REFERENCES customer(id_customer)"
            )
        for nama_kolom, definisi in [
            ("harga_tiket", "INTEGER"),
            ("subtotal", "INTEGER"),
            ("biaya_layanan", "INTEGER"),
            ("metode_pembayaran", "TEXT"),
            ("batas_waktu_pembayaran", "TEXT"),
            ("waktu_pembayaran", "TEXT"),
        ]:
            if nama_kolom not in kolom_pemesanan:
                conn.execute(f"ALTER TABLE pemesanan ADD COLUMN {nama_kolom} {definisi}")

        kolom_detail = [
            row["name"] for row in conn.execute("PRAGMA table_info(detail_pemesanan)").fetchall()
        ]
        if "id_jadwal" not in kolom_detail:
            conn.execute(
                "ALTER TABLE detail_pemesanan ADD COLUMN id_jadwal INTEGER REFERENCES jadwal(id_jadwal)"
            )
        if "aktif" not in kolom_detail:
            conn.execute(
                "ALTER TABLE detail_pemesanan ADD COLUMN aktif INTEGER NOT NULL DEFAULT 1"
            )

        # Backfill id_jadwal dan aktif untuk data detail_pemesanan lama (jika ada)
        conn.execute(
            "UPDATE detail_pemesanan SET id_jadwal = ("
            "  SELECT p.id_jadwal FROM pemesanan p WHERE p.id_pemesanan = detail_pemesanan.id_pemesanan"
            ") WHERE id_jadwal IS NULL"
        )
        conn.execute(
            "UPDATE detail_pemesanan SET aktif = CASE "
            "  WHEN EXISTS ("
            "    SELECT 1 FROM pemesanan p WHERE p.id_pemesanan = detail_pemesanan.id_pemesanan "
            "    AND p.status IN ('MENUNGGU_PEMBAYARAN', 'BERHASIL')"
            "  ) THEN 1 ELSE 0 END "
            "WHERE id_jadwal IS NOT NULL"
        )

        # Constraint unik untuk mencegah double booking kursi aktif pada jadwal yang sama
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_kursi_unik_aktif "
            "ON detail_pemesanan (id_jadwal, nomor_kursi) "
            "WHERE aktif = 1 AND id_jadwal IS NOT NULL"
        )

        # Data tarif awal (tidak menimpa jika admin sudah mengubah)
        tarif_awal = [
            ("Regular", "SENIN_KAMIS", 35000),
            ("Regular", "JUMAT", 40000),
            ("Regular", "AKHIR_PEKAN_LIBUR", 50000),
            ("Premiere", "SENIN_KAMIS", 75000),
            ("Premiere", "JUMAT", 100000),
            ("Premiere", "AKHIR_PEKAN_LIBUR", 125000),
        ]
        for tipe, kategori, harga in tarif_awal:
            conn.execute(
                "INSERT OR IGNORE INTO tarif_tiket (tipe_studio, kategori_hari, harga) "
                "VALUES (?, ?, ?)",
                (tipe, kategori, harga),
            )

        # Pengaturan biaya layanan awal Rp3.000 per tiket
        conn.execute(
            "INSERT OR IGNORE INTO pengaturan (kunci, nilai) VALUES ('biaya_layanan_per_tiket', '3000')"
        )

        conn.commit()
    finally:
        conn.close()


def muat_multilist_dari_db(multilist, db_path=None):
    """Memuat seluruh data film dan jadwal dari SQLite ke dalam Multilist."""
    multilist.kosongkan()
    conn = buat_koneksi(db_path)
    try:
        daftar_film = conn.execute(
            "SELECT id_film, judul, genre, durasi, rating_usia, sinopsis FROM film ORDER BY id_film ASC"
        ).fetchall()

        for film in daftar_film:
            multilist.tambah_film(
                film["id_film"],
                film["judul"],
                film["genre"],
                film["durasi"],
                film["rating_usia"],
                film["sinopsis"],
            )

        daftar_jadwal = conn.execute(
            "SELECT id_jadwal, id_film, id_studio, tanggal, jam_tayang, harga "
            "FROM jadwal ORDER BY tanggal ASC, jam_tayang ASC, id_jadwal ASC"
        ).fetchall()

        for jadwal in daftar_jadwal:
            multilist.tambah_jadwal(
                jadwal["id_film"],
                jadwal["id_jadwal"],
                jadwal["id_studio"],
                jadwal["tanggal"],
                jadwal["jam_tayang"],
                jadwal["harga"],
            )
    finally:
        conn.close()


def ambil_semua_studio(db_path=None):
    """Mengembalikan daftar studio yang tersedia beserta tipe studionya."""
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT id_studio, nama_studio, kapasitas, tipe_studio FROM studio ORDER BY id_studio ASC"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def ubah_tipe_studio_db(id_studio, tipe_studio, db_path=None):
    """Mengubah tipe studio (Regular / Premiere)."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "UPDATE studio SET tipe_studio = ? WHERE id_studio = ?",
            (tipe_studio, id_studio),
        )
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ==================== OPERASI TARIF, HARI LIBUR, & BIAYA LAYANAN ====================

KATEGORI_HARI_LABEL = {
    "SENIN_KAMIS": "Senin–Kamis",
    "JUMAT": "Jumat",
    "AKHIR_PEKAN_LIBUR": "Sabtu, Minggu & Hari Libur",
}

TIPE_STUDIO_VALID = ["Regular", "Premiere"]


def ambil_semua_tarif(db_path=None):
    """Mengambil seluruh daftar tarif tiket berdasarkan tipe studio dan kategori hari."""
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT id_tarif, tipe_studio, kategori_hari, harga FROM tarif_tiket "
            "ORDER BY CASE tipe_studio WHEN 'Regular' THEN 1 ELSE 2 END, "
            "CASE kategori_hari WHEN 'SENIN_KAMIS' THEN 1 WHEN 'JUMAT' THEN 2 ELSE 3 END"
        ).fetchall()
        hasil = []
        for row in rows:
            item = dict(row)
            item["label_kategori"] = KATEGORI_HARI_LABEL.get(item["kategori_hari"], item["kategori_hari"])
            hasil.append(item)
        return hasil
    finally:
        conn.close()


def ubah_tarif_db(id_tarif, harga, db_path=None):
    """Mengubah nominal harga pada satu aturan tarif tiket."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "UPDATE tarif_tiket SET harga = ? WHERE id_tarif = ?",
            (int(harga), id_tarif),
        )
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ambil_semua_hari_libur(db_path=None):
    """Mengambil daftar hari libur yang ditentukan admin."""
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT id_libur, tanggal, keterangan FROM hari_libur ORDER BY tanggal ASC"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def tambah_hari_libur_db(tanggal, keterangan, db_path=None):
    """Menambahkan tanggal hari libur baru."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "INSERT INTO hari_libur (tanggal, keterangan) VALUES (?, ?)",
            (tanggal, keterangan),
        )
        conn.commit()
        return cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def hapus_hari_libur_db(id_libur, db_path=None):
    """Menghapus tanggal hari libur."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute("DELETE FROM hari_libur WHERE id_libur = ?", (id_libur,))
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def apakah_hari_libur(tanggal, db_path=None):
    """Mengecek apakah suatu tanggal terdaftar sebagai hari libur."""
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT 1 FROM hari_libur WHERE tanggal = ?",
            (tanggal,),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def tentukan_kategori_hari(tanggal, db_path=None):
    """Menentukan kategori hari dari tanggal YYYY-MM-DD (memperhatikan hari libur manual)."""
    if apakah_hari_libur(tanggal, db_path=db_path):
        return "AKHIR_PEKAN_LIBUR"
    hari = datetime.strptime(tanggal, "%Y-%m-%d").weekday()  # 0=Senin .. 6=Minggu
    if hari in (5, 6):
        return "AKHIR_PEKAN_LIBUR"
    if hari == 4:
        return "JUMAT"
    return "SENIN_KAMIS"


def ambil_tarif_untuk_jadwal(id_studio, tanggal, db_path=None):
    """Menentukan harga tiket otomatis berdasarkan tipe studio dan kategori hari."""
    kategori = tentukan_kategori_hari(tanggal, db_path=db_path)
    conn = buat_koneksi(db_path)
    try:
        studio = conn.execute(
            "SELECT tipe_studio FROM studio WHERE id_studio = ?",
            (id_studio,),
        ).fetchone()
        if studio is None:
            return None, None, kategori
        tipe = studio["tipe_studio"]
        tarif = conn.execute(
            "SELECT harga FROM tarif_tiket WHERE tipe_studio = ? AND kategori_hari = ?",
            (tipe, kategori),
        ).fetchone()
        if tarif is None:
            return None, tipe, kategori
        return int(tarif["harga"]), tipe, kategori
    finally:
        conn.close()


def ambil_biaya_layanan_per_tiket(db_path=None):
    """Mengambil nominal biaya layanan simulasi per tiket dari tabel pengaturan."""
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT nilai FROM pengaturan WHERE kunci = 'biaya_layanan_per_tiket'"
        ).fetchone()
        if row is None:
            return 3000
        return int(row["nilai"])
    finally:
        conn.close()


def ubah_biaya_layanan_per_tiket(nilai, db_path=None):
    """Memperbarui nominal biaya layanan simulasi per tiket."""
    conn = buat_koneksi(db_path)
    try:
        conn.execute(
            "INSERT INTO pengaturan (kunci, nilai) VALUES ('biaya_layanan_per_tiket', ?) "
            "ON CONFLICT(kunci) DO UPDATE SET nilai = excluded.nilai",
            (str(int(nilai)),),
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ambil_admin_by_username(username, db_path=None):
    """Mengambil data admin berdasarkan username."""
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT id_admin, username, password_hash FROM admin WHERE username = ?",
            (username,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ==================== OPERASI DATABASE CUSTOMER ====================

def simpan_customer_db(nama_lengkap, email, nomor_hp, password_hash, waktu_daftar, db_path=None):
    """Menyimpan akun customer baru ke SQLite dan mengembalikan id_customer."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "INSERT INTO customer (nama_lengkap, email, nomor_hp, password_hash, waktu_daftar) "
            "VALUES (?, ?, ?, ?, ?)",
            (nama_lengkap, email, nomor_hp, password_hash, waktu_daftar),
        )
        conn.commit()
        return cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ambil_customer_by_email(email, db_path=None):
    """Mengambil data customer berdasarkan email."""
    email_bersih = (email or "").strip().lower()
    if not email_bersih:
        return None
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT id_customer, nama_lengkap, email, nomor_hp, password_hash, waktu_daftar "
            "FROM customer WHERE LOWER(email) = ?",
            (email_bersih,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def ambil_customer_by_id(id_customer, db_path=None):
    """Mengambil data customer berdasarkan id_customer."""
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT id_customer, nama_lengkap, email, nomor_hp, password_hash, waktu_daftar "
            "FROM customer WHERE id_customer = ?",
            (id_customer,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def ubah_profil_customer_db(id_customer, nama_lengkap, nomor_hp, db_path=None):
    """Memperbarui nama lengkap dan nomor HP customer di SQLite."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "UPDATE customer SET nama_lengkap = ?, nomor_hp = ? WHERE id_customer = ?",
            (nama_lengkap, nomor_hp, id_customer),
        )
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ubah_password_customer_db(id_customer, password_hash, db_path=None):
    """Memperbarui password hash customer di SQLite."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "UPDATE customer SET password_hash = ? WHERE id_customer = ?",
            (password_hash, id_customer),
        )
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ambil_semua_customer(db_path=None):
    """Mengambil seluruh data customer beserta jumlah transaksi (tanpa password_hash)."""
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT c.id_customer, c.nama_lengkap, c.email, c.nomor_hp, c.waktu_daftar, "
            "COUNT(p.id_pemesanan) AS jumlah_transaksi "
            "FROM customer c "
            "LEFT JOIN pemesanan p ON c.id_customer = p.id_customer "
            "GROUP BY c.id_customer "
            "ORDER BY c.id_customer DESC"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


# ==================== OPERASI DATABASE FILM ====================

def simpan_film_db(judul, genre, durasi, rating_usia, sinopsis, db_path=None):
    """Menyimpan film baru ke SQLite dan mengembalikan id_film."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "INSERT INTO film (judul, genre, durasi, rating_usia, sinopsis) VALUES (?, ?, ?, ?, ?)",
            (judul, genre, durasi, rating_usia, sinopsis),
        )
        conn.commit()
        return cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ubah_film_db(id_film, judul, genre, durasi, rating_usia, sinopsis, db_path=None):
    """Memperbarui data film di SQLite."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "UPDATE film SET judul = ?, genre = ?, durasi = ?, rating_usia = ?, sinopsis = ? "
            "WHERE id_film = ?",
            (judul, genre, durasi, rating_usia, sinopsis, id_film),
        )
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cek_film_punya_pemesanan(id_film, db_path=None):
    """Mengecek apakah film memiliki riwayat pemesanan."""
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS jumlah FROM pemesanan p "
            "JOIN jadwal j ON p.id_jadwal = j.id_jadwal "
            "WHERE j.id_film = ?",
            (id_film,),
        ).fetchone()
        return row["jumlah"] > 0
    finally:
        conn.close()


def hapus_film_db(id_film, db_path=None):
    """Menghapus film beserta jadwalnya dari SQLite (hanya jika tidak ada riwayat pemesanan)."""
    conn = buat_koneksi(db_path)
    try:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM jadwal WHERE id_film = ?", (id_film,))
        cursor = conn.execute("DELETE FROM film WHERE id_film = ?", (id_film,))
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ==================== OPERASI DATABASE JADWAL ====================

def simpan_jadwal_db(id_film, id_studio, tanggal, jam_tayang, harga, db_path=None):
    """Menyimpan jadwal baru ke SQLite dan mengembalikan id_jadwal."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "INSERT INTO jadwal (id_film, id_studio, tanggal, jam_tayang, harga) VALUES (?, ?, ?, ?, ?)",
            (id_film, id_studio, tanggal, jam_tayang, harga),
        )
        conn.commit()
        return cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ubah_jadwal_db(id_jadwal, id_film, id_studio, tanggal, jam_tayang, harga, db_path=None):
    """Memperbarui data jadwal di SQLite."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute(
            "UPDATE jadwal SET id_film = ?, id_studio = ?, tanggal = ?, jam_tayang = ?, harga = ? "
            "WHERE id_jadwal = ?",
            (id_film, id_studio, tanggal, jam_tayang, harga, id_jadwal),
        )
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cek_jadwal_punya_pemesanan(id_jadwal, db_path=None):
    """Mengecek apakah jadwal memiliki riwayat pemesanan."""
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS jumlah FROM pemesanan WHERE id_jadwal = ?",
            (id_jadwal,),
        ).fetchone()
        return row["jumlah"] > 0
    finally:
        conn.close()


def hapus_jadwal_db(id_jadwal, db_path=None):
    """Menghapus jadwal dari SQLite."""
    conn = buat_koneksi(db_path)
    try:
        cursor = conn.execute("DELETE FROM jadwal WHERE id_jadwal = ?", (id_jadwal,))
        conn.commit()
        return cursor.rowcount > 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
