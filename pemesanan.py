import secrets
import sqlite3
from datetime import datetime, timedelta

from database import ambil_biaya_layanan_per_tiket, buat_koneksi

BARIS_KURSI = ["A", "B", "C", "D", "E", "F"]
KOLOM_KURSI = [1, 2, 3, 4, 5, 6, 7, 8]
SEMUA_KURSI = [f"{baris}{kolom}" for baris in BARIS_KURSI for kolom in KOLOM_KURSI]
SET_KURSI_VALID = set(SEMUA_KURSI)

DURASI_KUNCI_MENIT = 10
METODE_PEMBAYARAN_VALID = ["QRIS", "E-Wallet", "Transfer Bank"]
STATUS_PEMESANAN_VALID = [
    "MENUNGGU_PEMBAYARAN",
    "BERHASIL",
    "KEDALUWARSA",
    "DIBATALKAN",
]


def hitung_rincian_harga(jumlah_tiket, harga_tiket, biaya_layanan_per_tiket=None, db_path=None):
    """Menghitung subtotal, biaya layanan, dan total pembayaran di backend."""
    jumlah = int(jumlah_tiket)
    harga = int(harga_tiket)
    layanan_per_tiket = (
        int(biaya_layanan_per_tiket)
        if biaya_layanan_per_tiket is not None
        else ambil_biaya_layanan_per_tiket(db_path=db_path)
    )
    subtotal = jumlah * harga
    biaya_layanan = jumlah * layanan_per_tiket
    total_harga = subtotal + biaya_layanan
    return {
        "jumlah_tiket": jumlah,
        "harga_tiket": harga,
        "biaya_layanan_per_tiket": layanan_per_tiket,
        "subtotal": subtotal,
        "biaya_layanan": biaya_layanan,
        "total_harga": total_harga,
    }


def _kedaluwarsakan_dalam_koneksi(conn, sekarang_str, id_jadwal=None, id_pemesanan=None):
    """Mengubah pesanan MENUNGGU_PEMBAYARAN yang lewat batas waktu menjadi KEDALUWARSA dan melepas kursinya."""
    query = (
        "SELECT id_pemesanan FROM pemesanan "
        "WHERE status = 'MENUNGGU_PEMBAYARAN' "
        "AND batas_waktu_pembayaran IS NOT NULL "
        "AND batas_waktu_pembayaran <= ?"
    )
    params = [sekarang_str]
    if id_jadwal is not None:
        query += " AND id_jadwal = ?"
        params.append(id_jadwal)
    if id_pemesanan is not None:
        query += " AND id_pemesanan = ?"
        params.append(id_pemesanan)

    rows = conn.execute(query, params).fetchall()
    if not rows:
        return 0

    for row in rows:
        conn.execute(
            "UPDATE pemesanan SET status = 'KEDALUWARSA' WHERE id_pemesanan = ?",
            (row["id_pemesanan"],),
        )
        conn.execute(
            "UPDATE detail_pemesanan SET aktif = 0 WHERE id_pemesanan = ?",
            (row["id_pemesanan"],),
        )
    return len(rows)


def periksa_dan_kedaluwarsakan_pesanan(id_jadwal=None, id_pemesanan=None, db_path=None, sekarang=None):
    """Memeriksa pesanan kedaluwarsa saat request diterima tanpa background service."""
    sekarang_str = (sekarang or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    conn = buat_koneksi(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        jumlah = _kedaluwarsakan_dalam_koneksi(
            conn, sekarang_str, id_jadwal=id_jadwal, id_pemesanan=id_pemesanan
        )
        conn.commit()
        return jumlah
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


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


def ambil_status_kursi_jadwal(id_jadwal, db_path=None, sekarang=None):
    """Mengembalikan dict nomor_kursi -> status ('DIKUNCI' atau 'TERPESAN') setelah cek kedaluwarsa."""
    periksa_dan_kedaluwarsakan_pesanan(id_jadwal=id_jadwal, db_path=db_path, sekarang=sekarang)
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT dp.nomor_kursi, p.status FROM detail_pemesanan dp "
            "JOIN pemesanan p ON dp.id_pemesanan = p.id_pemesanan "
            "WHERE p.id_jadwal = ? AND dp.aktif = 1 "
            "AND p.status IN ('MENUNGGU_PEMBAYARAN', 'BERHASIL')",
            (id_jadwal,),
        ).fetchall()
        status_kursi = {}
        for row in rows:
            status_kursi[row["nomor_kursi"]] = (
                "TERPESAN" if row["status"] == "BERHASIL" else "DIKUNCI"
            )
        return status_kursi
    finally:
        conn.close()


def ambil_kursi_terpesan(id_jadwal, db_path=None, sekarang=None):
    """Mengembalikan set nomor kursi yang sedang dikunci atau sudah terpesan pada suatu jadwal."""
    return set(ambil_status_kursi_jadwal(id_jadwal, db_path=db_path, sekarang=sekarang).keys())


def ambil_denah_kursi(id_jadwal, db_path=None, sekarang=None):
    """Menyusun data denah kursi 6x8 beserta 3 kondisi: TERSEDIA, DIKUNCI, TERPESAN."""
    peta_status = ambil_status_kursi_jadwal(id_jadwal, db_path=db_path, sekarang=sekarang)
    denah = []
    for baris in BARIS_KURSI:
        deret = []
        for kolom in KOLOM_KURSI:
            nomor = f"{baris}{kolom}"
            status = peta_status.get(nomor, "TERSEDIA")
            deret.append({
                "nomor": nomor,
                "status": status,
                "terpesan": status != "TERSEDIA",
            })
        denah.append({"baris": baris, "kursi": deret})
    return denah


def buat_pemesanan(
    id_jadwal,
    id_customer,
    daftar_kursi,
    db_path=None,
    metode_pembayaran=None,
    sekarang=None,
):
    """Membuat pesanan baru (MENUNGGU_PEMBAYARAN) dan mengunci kursi selama 10 menit dalam satu transaksi."""
    if not id_customer:
        return False, "Customer harus login terlebih dahulu.", None

    valid, pesan, kursi_valid = validasi_daftar_kursi(daftar_kursi)
    if not valid:
        return False, pesan, None

    metode_bersih = (metode_pembayaran or "").strip() or None
    if metode_bersih and metode_bersih not in METODE_PEMBAYARAN_VALID:
        return False, "Metode pembayaran tidak valid.", None

    waktu_sekarang = sekarang or datetime.now()
    sekarang_str = waktu_sekarang.strftime("%Y-%m-%d %H:%M:%S")
    batas_waktu_str = (waktu_sekarang + timedelta(minutes=DURASI_KUNCI_MENIT)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    conn = buat_koneksi(db_path)
    try:
        # BEGIN IMMEDIATE mencegah dua transaksi mengunci kursi yang sama secara bersamaan
        conn.execute("BEGIN IMMEDIATE")

        # Lepaskan lebih dulu pesanan kedaluwarsa pada jadwal ini
        _kedaluwarsakan_dalam_koneksi(conn, sekarang_str, id_jadwal=id_jadwal)

        customer = conn.execute(
            "SELECT id_customer, nama_lengkap, email, nomor_hp FROM customer WHERE id_customer = ?",
            (id_customer,),
        ).fetchone()
        if customer is None:
            conn.rollback()
            return False, "Akun customer tidak ditemukan.", None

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

        if apakah_jadwal_sudah_lewat(jadwal["tanggal"], jadwal["jam_tayang"], sekarang=waktu_sekarang):
            conn.rollback()
            return False, "Jadwal sudah lewat dan tidak dapat dipesan.", None

        # Periksa ketersediaan kursi (aktif=1 berarti sedang dikunci atau sudah terpesan)
        placeholder = ",".join("?" for _ in kursi_valid)
        terisi = conn.execute(
            f"SELECT dp.nomor_kursi, p.status FROM detail_pemesanan dp "
            f"JOIN pemesanan p ON dp.id_pemesanan = p.id_pemesanan "
            f"WHERE p.id_jadwal = ? AND dp.aktif = 1 "
            f"AND p.status IN ('MENUNGGU_PEMBAYARAN', 'BERHASIL') "
            f"AND dp.nomor_kursi IN ({placeholder})",
            [id_jadwal] + kursi_valid,
        ).fetchall()

        if terisi:
            kursi_bentrok = ", ".join(row["nomor_kursi"] for row in terisi)
            conn.rollback()
            return False, f"Kursi sedang dikunci atau sudah dipesan: {kursi_bentrok}.", None

        # Ambil biaya layanan per tiket dan hitung rincian harga murni di backend
        row_layanan = conn.execute(
            "SELECT nilai FROM pengaturan WHERE kunci = 'biaya_layanan_per_tiket'"
        ).fetchone()
        biaya_per_tiket = int(row_layanan["nilai"]) if row_layanan else 3000
        rincian = hitung_rincian_harga(len(kursi_valid), jadwal["harga"], biaya_per_tiket)

        kode_booking = buat_kode_booking()
        while conn.execute(
            "SELECT 1 FROM pemesanan WHERE kode_booking = ?", (kode_booking,)
        ).fetchone():
            kode_booking = buat_kode_booking()

        cursor = conn.execute(
            "INSERT INTO pemesanan ("
            "  kode_booking, id_jadwal, id_customer, nama_pelanggan, "
            "  harga_tiket, subtotal, biaya_layanan, total_harga, "
            "  metode_pembayaran, status, waktu_pemesanan, batas_waktu_pembayaran"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'MENUNGGU_PEMBAYARAN', ?, ?)",
            (
                kode_booking,
                id_jadwal,
                customer["id_customer"],
                customer["nama_lengkap"],
                rincian["harga_tiket"],
                rincian["subtotal"],
                rincian["biaya_layanan"],
                rincian["total_harga"],
                metode_bersih,
                sekarang_str,
                batas_waktu_str,
            ),
        )
        id_pemesanan = cursor.lastrowid

        for nomor_kursi in kursi_valid:
            conn.execute(
                "INSERT INTO detail_pemesanan (id_pemesanan, id_jadwal, nomor_kursi, aktif) "
                "VALUES (?, ?, ?, 1)",
                (id_pemesanan, id_jadwal, nomor_kursi),
            )

        conn.commit()
        return True, "Kursi berhasil dikunci selama 10 menit. Silakan selesaikan pembayaran simulasi.", {
            "id_pemesanan": id_pemesanan,
            "kode_booking": kode_booking,
            "harga_tiket": rincian["harga_tiket"],
            "subtotal": rincian["subtotal"],
            "biaya_layanan": rincian["biaya_layanan"],
            "total_harga": rincian["total_harga"],
            "kursi": kursi_valid,
            "status": "MENUNGGU_PEMBAYARAN",
            "batas_waktu_pembayaran": batas_waktu_str,
            "metode_pembayaran": metode_bersih,
        }
    except sqlite3.IntegrityError:
        conn.rollback()
        return False, "Salah satu kursi baru saja dikunci atau dipesan pelanggan lain.", None
    except Exception as exc:
        conn.rollback()
        return False, f"Gagal menyimpan pemesanan: {exc}", None
    finally:
        conn.close()


def proses_pembayaran_simulasi(kode_booking, id_customer, metode_pembayaran, db_path=None, sekarang=None):
    """Memproses pembayaran simulasi secara aman & idempotent."""
    kode = (kode_booking or "").strip().upper()
    metode = (metode_pembayaran or "").strip()
    if metode not in METODE_PEMBAYARAN_VALID:
        return False, "Pilih metode pembayaran simulasi yang valid (QRIS, E-Wallet, atau Transfer Bank).", None

    waktu_sekarang = sekarang or datetime.now()
    sekarang_str = waktu_sekarang.strftime("%Y-%m-%d %H:%M:%S")

    conn = buat_koneksi(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")

        row = conn.execute(
            "SELECT id_pemesanan, kode_booking, id_jadwal, id_customer, status, "
            "batas_waktu_pembayaran, waktu_pembayaran, total_harga, metode_pembayaran "
            "FROM pemesanan WHERE UPPER(kode_booking) = ?",
            (kode,),
        ).fetchone()

        if row is None:
            conn.rollback()
            return False, "Pesanan tidak ditemukan.", None

        if row["id_customer"] != id_customer:
            conn.rollback()
            return False, "Anda tidak memiliki izin membayar pesanan ini.", None

        # Idempotent: jika sudah BERHASIL, jangan buat transaksi/tiket ganda
        if row["status"] == "BERHASIL":
            conn.commit()
            return True, "Pembayaran sudah berhasil sebelumnya. E-ticket siap digunakan.", {
                "id_pemesanan": row["id_pemesanan"],
                "kode_booking": row["kode_booking"],
                "status": "BERHASIL",
                "sudah_dibayar": True,
            }

        if row["status"] == "DIBATALKAN":
            conn.rollback()
            return False, "Pesanan sudah dibatalkan dan tidak dapat dibayar.", None

        if row["status"] == "KEDALUWARSA":
            conn.rollback()
            return False, "Batas waktu pembayaran telah habis (KEDALUWARSA). Silakan buat pesanan baru.", None

        # Validasi batas waktu pembayaran
        if row["batas_waktu_pembayaran"] and row["batas_waktu_pembayaran"] <= sekarang_str:
            conn.execute(
                "UPDATE pemesanan SET status = 'KEDALUWARSA' WHERE id_pemesanan = ?",
                (row["id_pemesanan"],),
            )
            conn.execute(
                "UPDATE detail_pemesanan SET aktif = 0 WHERE id_pemesanan = ?",
                (row["id_pemesanan"],),
            )
            conn.commit()
            return False, "Batas waktu pembayaran telah habis (KEDALUWARSA). Kursi telah dilepas.", None

        # Validasi ulang bahwa seluruh kursi milik pesanan ini masih aktif dan tidak bentrok
        detail_rows = conn.execute(
            "SELECT nomor_kursi, aktif FROM detail_pemesanan WHERE id_pemesanan = ?",
            (row["id_pemesanan"],),
        ).fetchall()
        if not detail_rows or any(d["aktif"] != 1 for d in detail_rows):
            conn.rollback()
            return False, "Status kursi tidak lagi tersedia. Silakan buat pesanan baru.", None

        nomor_kursi_list = [d["nomor_kursi"] for d in detail_rows]
        placeholder = ",".join("?" for _ in nomor_kursi_list)
        bentrok = conn.execute(
            f"SELECT nomor_kursi FROM detail_pemesanan "
            f"WHERE id_jadwal = ? AND aktif = 1 AND id_pemesanan != ? "
            f"AND nomor_kursi IN ({placeholder})",
            [row["id_jadwal"], row["id_pemesanan"]] + nomor_kursi_list,
        ).fetchall()
        if bentrok:
            conn.rollback()
            return False, "Salah satu kursi sudah diambil pelanggan lain.", None

        conn.execute(
            "UPDATE pemesanan SET status = 'BERHASIL', metode_pembayaran = ?, waktu_pembayaran = ? "
            "WHERE id_pemesanan = ?",
            (metode, sekarang_str, row["id_pemesanan"]),
        )
        conn.commit()
        return True, "Pembayaran simulasi berhasil! E-ticket Anda telah diterbitkan.", {
            "id_pemesanan": row["id_pemesanan"],
            "kode_booking": row["kode_booking"],
            "status": "BERHASIL",
            "sudah_dibayar": False,
        }
    except Exception as exc:
        conn.rollback()
        return False, f"Gagal memproses pembayaran: {exc}", None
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


def ambil_pemesanan_by_kode(kode_booking, db_path=None, sekarang=None):
    """Mencari detail pemesanan berdasarkan kode booking."""
    kode = (kode_booking or "").strip().upper()
    if not kode:
        return None

    periksa_dan_kedaluwarsakan_pesanan(db_path=db_path, sekarang=sekarang)
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT p.id_pemesanan, p.kode_booking, p.id_jadwal, p.id_customer, p.nama_pelanggan, "
            "p.harga_tiket, p.subtotal, p.biaya_layanan, p.total_harga, p.metode_pembayaran, "
            "p.status, p.waktu_pemesanan, p.batas_waktu_pembayaran, p.waktu_pembayaran, "
            "c.email AS email_customer, c.nomor_hp AS nomor_hp_customer, "
            "j.tanggal, j.jam_tayang, j.harga, j.id_studio, "
            "s.nama_studio, s.tipe_studio, f.judul AS judul_film, f.id_film "
            "FROM pemesanan p "
            "LEFT JOIN customer c ON p.id_customer = c.id_customer "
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


def ambil_pemesanan_by_customer(id_customer, db_path=None, sekarang=None):
    """Mengambil daftar transaksi milik satu customer berdasarkan id_customer."""
    periksa_dan_kedaluwarsakan_pesanan(db_path=db_path, sekarang=sekarang)
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT p.id_pemesanan, p.kode_booking, p.id_jadwal, p.id_customer, p.nama_pelanggan, "
            "p.harga_tiket, p.subtotal, p.biaya_layanan, p.total_harga, p.metode_pembayaran, "
            "p.status, p.waktu_pemesanan, p.batas_waktu_pembayaran, p.waktu_pembayaran, "
            "c.email AS email_customer, c.nomor_hp AS nomor_hp_customer, "
            "j.tanggal, j.jam_tayang, j.harga, j.id_studio, "
            "s.nama_studio, s.tipe_studio, f.judul AS judul_film, f.id_film "
            "FROM pemesanan p "
            "LEFT JOIN customer c ON p.id_customer = c.id_customer "
            "JOIN jadwal j ON p.id_jadwal = j.id_jadwal "
            "JOIN film f ON j.id_film = f.id_film "
            "JOIN studio s ON j.id_studio = s.id_studio "
            "WHERE p.id_customer = ? "
            "ORDER BY p.id_pemesanan DESC",
            (id_customer,),
        ).fetchall()
        return [_lengkapi_detail_pemesanan(conn, row) for row in rows]
    finally:
        conn.close()


def ambil_pemesanan_by_id(id_pemesanan, db_path=None, sekarang=None):
    """Mengambil detail satu pemesanan berdasarkan id_pemesanan."""
    periksa_dan_kedaluwarsakan_pesanan(db_path=db_path, sekarang=sekarang)
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT p.id_pemesanan, p.kode_booking, p.id_jadwal, p.id_customer, p.nama_pelanggan, "
            "p.harga_tiket, p.subtotal, p.biaya_layanan, p.total_harga, p.metode_pembayaran, "
            "p.status, p.waktu_pemesanan, p.batas_waktu_pembayaran, p.waktu_pembayaran, "
            "c.email AS email_customer, c.nomor_hp AS nomor_hp_customer, "
            "j.tanggal, j.jam_tayang, j.harga, j.id_studio, "
            "s.nama_studio, s.tipe_studio, f.judul AS judul_film, f.id_film "
            "FROM pemesanan p "
            "LEFT JOIN customer c ON p.id_customer = c.id_customer "
            "JOIN jadwal j ON p.id_jadwal = j.id_jadwal "
            "JOIN film f ON j.id_film = f.id_film "
            "JOIN studio s ON j.id_studio = s.id_studio "
            "WHERE p.id_pemesanan = ?",
            (id_pemesanan,),
        ).fetchone()
        if row is None:
            return None
        return _lengkapi_detail_pemesanan(conn, row)
    finally:
        conn.close()


def ambil_pemesanan_paginasi(
    q="",
    status="",
    tanggal="",
    halaman=1,
    per_halaman=10,
    db_path=None,
    sekarang=None,
):
    """Mengambil data pemesanan dengan pencarian, filter, dan pagination SQLite."""
    periksa_dan_kedaluwarsakan_pesanan(db_path=db_path, sekarang=sekarang)
    syarat = []
    params = []

    q_bersih = (q or "").strip()
    if q_bersih:
        syarat.append("(UPPER(p.kode_booking) LIKE ? OR LOWER(p.nama_pelanggan) LIKE ? OR LOWER(f.judul) LIKE ?)")
        pola_up = f"%{q_bersih.upper()}%"
        pola_low = f"%{q_bersih.lower()}%"
        params.extend([pola_up, pola_low, pola_low])

    if status in STATUS_PEMESANAN_VALID:
        syarat.append("p.status = ?")
        params.append(status)

    tanggal_bersih = (tanggal or "").strip()
    if tanggal_bersih:
        syarat.append("j.tanggal = ?")
        params.append(tanggal_bersih)

    where_sql = f"WHERE {' AND '.join(syarat)}" if syarat else ""
    offset = max(0, (int(halaman) - 1) * int(per_halaman))

    conn = buat_koneksi(db_path)
    try:
        total = conn.execute(
            f"SELECT COUNT(*) AS jumlah FROM pemesanan p "
            f"JOIN jadwal j ON p.id_jadwal = j.id_jadwal "
            f"JOIN film f ON j.id_film = f.id_film {where_sql}",
            params,
        ).fetchone()["jumlah"]

        rows = conn.execute(
            f"SELECT p.id_pemesanan, p.kode_booking, p.id_jadwal, p.id_customer, p.nama_pelanggan, "
            f"p.harga_tiket, p.subtotal, p.biaya_layanan, p.total_harga, p.metode_pembayaran, "
            f"p.status, p.waktu_pemesanan, p.batas_waktu_pembayaran, p.waktu_pembayaran, "
            f"c.email AS email_customer, c.nomor_hp AS nomor_hp_customer, "
            f"j.tanggal, j.jam_tayang, j.harga, j.id_studio, "
            f"s.nama_studio, s.tipe_studio, f.judul AS judul_film, f.id_film "
            f"FROM pemesanan p "
            f"LEFT JOIN customer c ON p.id_customer = c.id_customer "
            f"JOIN jadwal j ON p.id_jadwal = j.id_jadwal "
            f"JOIN film f ON j.id_film = f.id_film "
            f"JOIN studio s ON j.id_studio = s.id_studio "
            f"{where_sql} "
            f"ORDER BY p.id_pemesanan DESC "
            f"LIMIT ? OFFSET ?",
            params + [int(per_halaman), offset],
        ).fetchall()

        return [_lengkapi_detail_pemesanan(conn, row) for row in rows], total
    finally:
        conn.close()


def ambil_ringkasan_penjualan_per_film(db_path=None, sekarang=None):
    """Mengambil data aktual pendapatan dan tiket terjual per film (status BERHASIL)."""
    periksa_dan_kedaluwarsakan_pesanan(db_path=db_path, sekarang=sekarang)
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT f.judul, "
            "COUNT(dp.id_detail) AS tiket_terjual, "
            "COALESCE(SUM(p.total_harga), 0) AS pendapatan "
            "FROM film f "
            "LEFT JOIN jadwal j ON f.id_film = j.id_film "
            "LEFT JOIN pemesanan p ON j.id_jadwal = p.id_jadwal AND p.status = 'BERHASIL' "
            "LEFT JOIN detail_pemesanan dp ON p.id_pemesanan = dp.id_pemesanan "
            "GROUP BY f.id_film "
            "ORDER BY tiket_terjual DESC, f.id_film ASC "
            "LIMIT 8"
        ).fetchall()
        # Hitung pendapatan unik per pesanan per film dengan benar
        hasil = []
        for row in rows:
            pendapatan_row = conn.execute(
                "SELECT COALESCE(SUM(p.total_harga), 0) AS total "
                "FROM pemesanan p "
                "JOIN jadwal j ON p.id_jadwal = j.id_jadwal "
                "JOIN film f ON j.id_film = f.id_film "
                "WHERE f.judul = ? AND p.status = 'BERHASIL'",
                (row["judul"],),
            ).fetchone()["total"]
            hasil.append({
                "judul": row["judul"],
                "tiket_terjual": row["tiket_terjual"],
                "pendapatan": pendapatan_row,
            })
        return hasil
    finally:
        conn.close()


def ambil_semua_pemesanan(db_path=None, sekarang=None):
    """Mengambil seluruh daftar pemesanan untuk halaman admin."""
    periksa_dan_kedaluwarsakan_pesanan(db_path=db_path, sekarang=sekarang)
    conn = buat_koneksi(db_path)
    try:
        rows = conn.execute(
            "SELECT p.id_pemesanan, p.kode_booking, p.id_jadwal, p.id_customer, p.nama_pelanggan, "
            "p.harga_tiket, p.subtotal, p.biaya_layanan, p.total_harga, p.metode_pembayaran, "
            "p.status, p.waktu_pemesanan, p.batas_waktu_pembayaran, p.waktu_pembayaran, "
            "c.email AS email_customer, c.nomor_hp AS nomor_hp_customer, "
            "j.tanggal, j.jam_tayang, j.harga, j.id_studio, "
            "s.nama_studio, s.tipe_studio, f.judul AS judul_film, f.id_film "
            "FROM pemesanan p "
            "LEFT JOIN customer c ON p.id_customer = c.id_customer "
            "JOIN jadwal j ON p.id_jadwal = j.id_jadwal "
            "JOIN film f ON j.id_film = f.id_film "
            "JOIN studio s ON j.id_studio = s.id_studio "
            "ORDER BY p.id_pemesanan DESC"
        ).fetchall()
        return [_lengkapi_detail_pemesanan(conn, row) for row in rows]
    finally:
        conn.close()


def batalkan_pemesanan_by_id(id_pemesanan, db_path=None):
    """Membatalkan pemesanan dan melepas kunci kursi agar kembali tersedia."""
    conn = buat_koneksi(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT id_pemesanan, status FROM pemesanan WHERE id_pemesanan = ?",
            (id_pemesanan,),
        ).fetchone()
        if row is None:
            conn.rollback()
            return False, "Data pemesanan tidak ditemukan."
        if row["status"] == "DIBATALKAN":
            conn.rollback()
            return False, "Pemesanan sudah dibatalkan sebelumnya."
        if row["status"] == "KEDALUWARSA":
            conn.rollback()
            return False, "Pemesanan sudah kedaluwarsa dan kursinya telah dilepas."

        conn.execute(
            "UPDATE pemesanan SET status = 'DIBATALKAN' WHERE id_pemesanan = ?",
            (id_pemesanan,),
        )
        conn.execute(
            "UPDATE detail_pemesanan SET aktif = 0 WHERE id_pemesanan = ?",
            (id_pemesanan,),
        )
        conn.commit()
        return True, "Pemesanan berhasil dibatalkan dan kursi kembali tersedia."
    except Exception as exc:
        conn.rollback()
        return False, f"Gagal membatalkan pemesanan: {exc}"
    finally:
        conn.close()


def batalkan_pemesanan_by_kode(kode_booking, id_customer=None, db_path=None):
    """Membatalkan pemesanan berdasarkan kode booking (dengan validasi kepemilikan bila id_customer diisi)."""
    kode = (kode_booking or "").strip().upper()
    conn = buat_koneksi(db_path)
    try:
        row = conn.execute(
            "SELECT id_pemesanan, id_customer FROM pemesanan WHERE UPPER(kode_booking) = ?",
            (kode,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return False, "Kode booking tidak ditemukan."
    if id_customer is not None and row["id_customer"] != id_customer:
        return False, "Anda tidak memiliki izin membatalkan pemesanan ini."
    return batalkan_pemesanan_by_id(row["id_pemesanan"], db_path=db_path)


def hitung_statistik_penjualan(db_path=None, sekarang=None):
    """Menghitung tiket terjual, pendapatan, dan biaya layanan hanya dari transaksi BERHASIL."""
    periksa_dan_kedaluwarsakan_pesanan(db_path=db_path, sekarang=sekarang)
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

        biaya_layanan = conn.execute(
            "SELECT COALESCE(SUM(biaya_layanan), 0) AS total FROM pemesanan "
            "WHERE status = 'BERHASIL'"
        ).fetchone()["total"]

        menunggu = conn.execute(
            "SELECT COUNT(*) AS jumlah FROM pemesanan WHERE status = 'MENUNGGU_PEMBAYARAN'"
        ).fetchone()["jumlah"]

        aktif = conn.execute(
            "SELECT COUNT(*) AS jumlah FROM pemesanan WHERE status = 'BERHASIL'"
        ).fetchone()["jumlah"]

        kedaluwarsa = conn.execute(
            "SELECT COUNT(*) AS jumlah FROM pemesanan WHERE status = 'KEDALUWARSA'"
        ).fetchone()["jumlah"]

        batal = conn.execute(
            "SELECT COUNT(*) AS jumlah FROM pemesanan WHERE status = 'DIBATALKAN'"
        ).fetchone()["jumlah"]

        return {
            "tiket_terjual": tiket,
            "total_pendapatan": pendapatan,
            "total_biaya_layanan": biaya_layanan,
            "pemesanan_menunggu": menunggu,
            "pemesanan_aktif": aktif,
            "pemesanan_kedaluwarsa": kedaluwarsa,
            "pemesanan_batal": batal,
        }
    finally:
        conn.close()
