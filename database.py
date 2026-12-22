import os
import sqlite3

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
                kapasitas INTEGER
            );

            CREATE TABLE IF NOT EXISTS jadwal (
                id_jadwal INTEGER PRIMARY KEY,
                id_film INTEGER REFERENCES film(id_film),
                id_studio INTEGER REFERENCES studio(id_studio),
                tanggal TEXT,
                jam_tayang TEXT,
                harga INTEGER
            );

            CREATE TABLE IF NOT EXISTS pemesanan (
                id_pemesanan INTEGER PRIMARY KEY,
                kode_booking TEXT UNIQUE,
                id_jadwal INTEGER REFERENCES jadwal(id_jadwal),
                nama_pelanggan TEXT,
                total_harga INTEGER,
                status TEXT,
                waktu_pemesanan TEXT
            );

            CREATE TABLE IF NOT EXISTS detail_pemesanan (
                id_detail INTEGER PRIMARY KEY,
                id_pemesanan INTEGER REFERENCES pemesanan(id_pemesanan),
                nomor_kursi TEXT
            );

            CREATE TABLE IF NOT EXISTS admin (
                id_admin INTEGER PRIMARY KEY,
                username TEXT UNIQUE,
                password_hash TEXT
            );
            """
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
    """Mengembalikan daftar studio yang tersedia."""
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT id_studio, nama_studio, kapasitas FROM studio ORDER BY id_studio ASC"
        ).fetchall()
        return [dict(row) for row in rows]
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
