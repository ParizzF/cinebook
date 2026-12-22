import secrets
from datetime import datetime, timedelta

from database import buat_koneksi

BARIS_KURSI = ["A", "B", "C", "D", "E", "F"]
KOLOM_KURSI = [1, 2, 3, 4, 5, 6, 7, 8]
SEMUA_KURSI = [f"{baris}{kolom}" for baris in BARIS_KURSI for kolom in KOLOM_KURSI]
SET_KURSI_VALID = set(SEMUA_KURSI)


def buat_kode_booking():
    """Menghasilkan kode booking unik dengan awalan CB-."""
    return "CB-" + secrets.token_hex(4).upper()


def validasi_daftar_kursi(daftar_kursi):
    """Memvalidasi pilihan kursi: tidak kosong, valid A1-F8, dan tidak duplikat."""
    if not daftar_kursi:
        return False, "Pilih minimal satu kursi.", []

    kursi_bersih = [k.strip().upper() for k in daftar_kursi if k and k.strip()]
    if not kursi_bersih:
        return False, "Pilih minimal satu kursi.", []

    sudah_dilihat = set()
    for kursi in kursi_bersih:
        if kursi not in SET_KURSI_VALID:
            return False, f"Nomor kursi tidak valid: {kursi}.", []
        if kursi in sudah_dilihat:
            return False, f"Kursi {kursi} dipilih lebih dari satu kali.", []
        sudah_dilihat.add(kursi)

    return True, "", sorted(kursi_bersih, key=lambda k: (k[0], int(k[1:])))


def apakah_jadwal_sudah_lewat(tanggal, jam_tayang, sekarang=None):
    """Mengecek apakah waktu tayang jadwal sudah lewat dibanding waktu sekarang."""
    waktu_sekarang = sekarang or datetime.now()
    waktu_tayang = datetime.strptime(f"{tanggal} {jam_tayang}", "%Y-%m-%d %H:%M")
    return waktu_tayang <= waktu_sekarang


def cek_jadwal_bentrok(id_studio, tanggal, jam_tayang, durasi_menit, id_jadwal_kecuali=None, db_path=None):
    """Mengecek apakah jadwal baru bertabrakan dengan jadwal lain pada studio yang sama."""
    mulai_baru = datetime.strptime(f"{tanggal} {jam_tayang}", "%Y-%m-%d %H:%M")
    selesai_baru = mulai_baru + timedelta(minutes=int(durasi_menit))

    conn = buat_koneksi(db_path)
    try:
        query = (
            "SELECT j.id_jadwal, j.tanggal, j.jam_tayang, f.judul, f.durasi "
            "FROM jadwal j "
            "JOIN film f ON j.id_film = f.id_film "
            "WHERE j.id_studio = ? AND j.tanggal = ?"
        )
        params = [id_studio, tanggal]
        if id_jadwal_kecuali is not None:
            query += " AND j.id_jadwal != ?"
            params.append(id_jadwal_kecuali)

        baris = conn.execute(query, params).fetchall()
        for row in baris:
            mulai_ada = datetime.strptime(f"{row['tanggal']} {row['jam_tayang']}", "%Y-%m-%d %H:%M")
            selesai_ada = mulai_ada + timedelta(minutes=int(row["durasi"]))
            if mulai_baru < selesai_ada and selesai_baru > mulai_ada:
                return True, (
                    f"Jadwal bertabrakan dengan film '{row['judul']}' "
                    f"({row['jam_tayang']} - {selesai_ada.strftime('%H:%M')}) di studio yang sama."
                )
        return False, ""
    finally:
        conn.close()


def ambil_kursi_terpesan(id_jadwal, db_path=None):
    """Mengembalikan set nomor kursi yang sudah terpesan (status BERHASIL) pada suatu jadwal."""
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT dp.nomor_kursi FROM detail_pemesanan dp "
            "JOIN pemesanan p ON dp.id_pemesanan = p.id_pemesanan "
            "WHERE p.id_jadwal = ? AND p.status = 'BERHASIL'",
            (id_jadwal,),
        ).fetchall()
        return {row["nomor_kursi"] for row in rows}
    finally:
        conn.close()


def ambil_denah_kursi(id_jadwal, db_path=None):
    """Menyusun data denah kursi 6x8 beserta status ketersediaannya."""
    terpesan = ambil_kursi_terpesan(id_jadwal, db_path=db_path)
    denah = []
    for baris in BARIS_KURSI:
        deret = []
        for kolom in KOLOM_KURSI:
            nomor = f"{baris}{kolom}"
            deret.append({
                "nomor": nomor,
                "terpesan": nomor in terpesan,
            })
        denah.append({"baris": baris, "kursi": deret})
    return denah


def buat_pemesanan(id_jadwal, nama_pelanggan, daftar_kursi, db_path=None):
    """Memvalidasi kursi dan menyimpan pemesanan dalam satu transaksi database."""
    nama_bersih = (nama_pelanggan or "").strip()
    if not nama_bersih:
        return False, "Nama pelanggan wajib diisi.", None

    valid, pesan, kursi_valid = validasi_daftar_kursi(daftar_kursi)
    if not valid:
        return False, pesan, None

    conn = buat_koneksi(db_path)
    try:
        # BEGIN IMMEDIATE mencegah dua transaksi menulis kursi yang sama secara bersamaan
        conn.execute("BEGIN IMMEDIATE")

        jadwal = conn.execute(
            "SELECT j.id_jadwal, j.tanggal, j.jam_tayang, j.harga, f.judul "
            "FROM jadwal j "
            "JOIN film f ON j.id_film = f.id_film "
            "WHERE j.id_jadwal = ?",
            (id_jadwal,),
        ).fetchone()

        if jadwal is None:
            conn.rollback()
            return False, "Jadwal tidak ditemukan.", None

        if apakah_jadwal_sudah_lewat(jadwal["tanggal"], jadwal["jam_tayang"]):
            conn.rollback()
            return False, "Jadwal sudah lewat dan tidak dapat dipesan.", None

        # Periksa ketersediaan kursi di dalam transaksi yang sama
        placeholder = ",".join("?" for _ in kursi_valid)
        terisi = conn.execute(
            f"SELECT dp.nomor_kursi FROM detail_pemesanan dp "
            f"JOIN pemesanan p ON dp.id_pemesanan = p.id_pemesanan "
            f"WHERE p.id_jadwal = ? AND p.status = 'BERHASIL' "
            f"AND dp.nomor_kursi IN ({placeholder})",
            [id_jadwal] + kursi_valid,
        ).fetchall()

        if terisi:
            kursi_bentrok = ", ".join(row["nomor_kursi"] for row in terisi)
            conn.rollback()
            return False, f"Kursi sudah dipesan: {kursi_bentrok}.", None

        # Total harga dihitung murni oleh backend
        total_harga = len(kursi_valid) * int(jadwal["harga"])
        waktu_pemesanan = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        kode_booking = buat_kode_booking()
        while conn.execute(
            "SELECT 1 FROM pemesanan WHERE kode_booking = ?", (kode_booking,)
        ).fetchone():
            kode_booking = buat_kode_booking()

        cursor = conn.execute(
            "INSERT INTO pemesanan (kode_booking, id_jadwal, nama_pelanggan, total_harga, status, waktu_pemesanan) "
            "VALUES (?, ?, ?, ?, 'BERHASIL', ?)",
            (kode_booking, id_jadwal, nama_bersih, total_harga, waktu_pemesanan),
        )
        id_pemesanan = cursor.lastrowid

        for nomor_kursi in kursi_valid:
            conn.execute(
                "INSERT INTO detail_pemesanan (id_pemesanan, nomor_kursi) VALUES (?, ?)",
                (id_pemesanan, nomor_kursi),
            )

        conn.commit()
        return True, "Pemesanan berhasil dibuat.", {
            "id_pemesanan": id_pemesanan,
            "kode_booking": kode_booking,
            "total_harga": total_harga,
            "kursi": kursi_valid,
            "status": "BERHASIL",
        }
    except Exception as exc:
        conn.rollback()
        return False, f"Gagal menyimpan pemesanan: {exc}", None
    finally:
        conn.close()


def _lengkapi_detail_pemesanan(conn, row):
    """Menambahkan informasi daftar kursi ke satu record pemesanan."""
    data = dict(row)
    kursi_rows = conn.execute(
        "SELECT nomor_kursi FROM detail_pemesanan WHERE id_pemesanan = ? ORDER BY nomor_kursi ASC",
        (data["id_pemesanan"],),
    ).fetchall()
    data["kursi"] = [k["nomor_kursi"] for k in kursi_rows]
    data["jumlah_tiket"] = len(data["kursi"])
    return data


def ambil_pemesanan_by_kode(kode_booking, db_path=None):
    """Mencari detail pemesanan berdasarkan kode booking."""
    kode = (kode_booking or "").strip().upper()
    if not kode:
        return None

    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT p.id_pemesanan, p.kode_booking, p.id_jadwal, p.nama_pelanggan, "
            "p.total_harga, p.status, p.waktu_pemesanan, "
            "j.tanggal, j.jam_tayang, j.harga, j.id_studio, "
            "s.nama_studio, f.judul AS judul_film, f.id_film "
            "FROM pemesanan p "
            "JOIN jadwal j ON p.id_jadwal = j.id_jadwal "
            "JOIN film f ON j.id_film = f.id_film "
            "JOIN studio s ON j.id_studio = s.id_studio "
            "WHERE UPPER(p.kode_booking) = ?",
            (kode,),
        ).fetchone()
        if row is None:
            return None
        return _lengkapi_detail_pemesanan(conn, row)
    finally:
        conn.close()


def ambil_semua_pemesanan(db_path=None):
    """Mengambil seluruh daftar pemesanan untuk halaman admin."""
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT p.id_pemesanan, p.kode_booking, p.id_jadwal, p.nama_pelanggan, "
            "p.total_harga, p.status, p.waktu_pemesanan, "
            "j.tanggal, j.jam_tayang, j.harga, j.id_studio, "
            "s.nama_studio, f.judul AS judul_film, f.id_film "
            "FROM pemesanan p "
            "JOIN jadwal j ON p.id_jadwal = j.id_jadwal "
            "JOIN film f ON j.id_film = f.id_film "
            "JOIN studio s ON j.id_studio = s.id_studio "
            "ORDER BY p.id_pemesanan DESC"
        ).fetchall()
        return [_lengkapi_detail_pemesanan(conn, row) for row in rows]
    finally:
        conn.close()


def batalkan_pemesanan_by_id(id_pemesanan, db_path=None):
    """Membatalkan pemesanan berdasarkan id_pemesanan agar kursi kembali tersedia."""
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT id_pemesanan, status FROM pemesanan WHERE id_pemesanan = ?",
            (id_pemesanan,),
        ).fetchone()
        if row is None:
            return False, "Data pemesanan tidak ditemukan."
        if row["status"] == "DIBATALKAN":
            return False, "Pemesanan sudah dibatalkan sebelumnya."

        conn.execute(
            "UPDATE pemesanan SET status = 'DIBATALKAN' WHERE id_pemesanan = ?",
            (id_pemesanan,),
        )
        conn.commit()
        return True, "Pemesanan berhasil dibatalkan."
    except Exception as exc:
        conn.rollback()
        return False, f"Gagal membatalkan pemesanan: {exc}"
    finally:
        conn.close()


def batalkan_pemesanan_by_kode(kode_booking, db_path=None):
    """Membatalkan pemesanan berdasarkan kode booking."""
    kode = (kode_booking or "").strip().upper()
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT id_pemesanan FROM pemesanan WHERE UPPER(kode_booking) = ?",
            (kode,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return False, "Kode booking tidak ditemukan."
    return batalkan_pemesanan_by_id(row["id_pemesanan"], db_path=db_path)


def hitung_statistik_penjualan(db_path=None):
    """Menghitung jumlah tiket terjual dan total pendapatan dari pemesanan aktif."""
    conn = buat_koneksi(db_path)
    try:
        tiket = conn.execute(
            "SELECT COUNT(*) AS jumlah FROM detail_pemesanan dp "
            "JOIN pemesanan p ON dp.id_pemesanan = p.id_pemesanan "
            "WHERE p.status = 'BERHASIL'"
        ).fetchone()["jumlah"]

        pendapatan = conn.execute(
            "SELECT COALESCE(SUM(total_harga), 0) AS total FROM pemesanan "
            "WHERE status = 'BERHASIL'"
        ).fetchone()["total"]

        aktif = conn.execute(
            "SELECT COUNT(*) AS jumlah FROM pemesanan WHERE status = 'BERHASIL'"
        ).fetchone()["jumlah"]

        batal = conn.execute(
            "SELECT COUNT(*) AS jumlah FROM pemesanan WHERE status = 'DIBATALKAN'"
        ).fetchone()["jumlah"]

        return {
            "tiket_terjual": tiket,
            "total_pendapatan": pendapatan,
            "pemesanan_aktif": aktif,
            "pemesanan_batal": batal,
        }
    finally:
        conn.close()
