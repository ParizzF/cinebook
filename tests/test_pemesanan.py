import os
import tempfile
import unittest
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from database import (
    buat_koneksi,
    hapus_film_db,
    hapus_jadwal_db,
    inisialisasi_database,
    muat_multilist_dari_db,
    simpan_customer_db,
    simpan_film_db,
    simpan_jadwal_db,
)
from multilist import MultilistBioskop
from pemesanan import (
    ambil_kursi_terpesan,
    ambil_pemesanan_by_kode,
    batalkan_pemesanan_by_id,
    buat_pemesanan,
    cek_jadwal_bentrok,
    hitung_statistik_penjualan,
)


class TestPemesananDanSinkronisasi(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        inisialisasi_database(self.db_path)

        conn = buat_koneksi(self.db_path)
        try:
            conn.execute("INSERT INTO studio (id_studio, nama_studio, kapasitas) VALUES (1, 'Studio 1', 48)")
            conn.execute("INSERT INTO studio (id_studio, nama_studio, kapasitas) VALUES (2, 'Studio 2', 48)")
            conn.commit()
        finally:
            conn.close()

        self.id_customer = simpan_customer_db(
            "Budi Santoso",
            "budi@example.com",
            "081234567890",
            generate_password_hash("rahasia123"),
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            db_path=self.db_path,
        )
        self.id_customer2 = simpan_customer_db(
            "Siti Rahma",
            "siti@example.com",
            "089876543210",
            generate_password_hash("rahasia123"),
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            db_path=self.db_path,
        )

        self.tanggal_besok = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        self.tanggal_kemarin = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

        self.id_film = simpan_film_db("Film Uji", "Drama", 120, "SU", "Sinopsis uji", db_path=self.db_path)
        self.id_jadwal = simpan_jadwal_db(
            self.id_film, 1, self.tanggal_besok, "14:00", 50000, db_path=self.db_path
        )
        self.id_jadwal_lewat = simpan_jadwal_db(
            self.id_film, 1, self.tanggal_kemarin, "10:00", 50000, db_path=self.db_path
        )

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_pemesanan_berhasil_dan_total_harga_benar(self):
        # 3 tiket x 50.000 = 150.000 subtotal + 3 x 3.000 = 9.000 biaya layanan = 159.000 total
        berhasil, pesan, hasil = buat_pemesanan(
            self.id_jadwal, self.id_customer, ["A1", "A2", "B3"], db_path=self.db_path
        )
        self.assertTrue(berhasil, pesan)
        self.assertEqual(hasil["subtotal"], 150000)
        self.assertEqual(hasil["biaya_layanan"], 9000)
        self.assertEqual(hasil["total_harga"], 159000)
        self.assertTrue(hasil["kode_booking"].startswith("CB-"))

        data = ambil_pemesanan_by_kode(hasil["kode_booking"], db_path=self.db_path)
        self.assertIsNotNone(data)
        self.assertEqual(data["id_customer"], self.id_customer)
        self.assertEqual(data["nama_pelanggan"], "Budi Santoso")
        self.assertEqual(data["email_customer"], "budi@example.com")
        self.assertEqual(data["kursi"], ["A1", "A2", "B3"])
        self.assertEqual(data["status"], "MENUNGGU_PEMBAYARAN")

    def test_kursi_sudah_terisi_ditolak(self):
        ok1, _, _ = buat_pemesanan(self.id_jadwal, self.id_customer, ["C1", "C2"], db_path=self.db_path)
        self.assertTrue(ok1)

        ok2, pesan, _ = buat_pemesanan(self.id_jadwal, self.id_customer2, ["C2", "C3"], db_path=self.db_path)
        self.assertFalse(ok2)
        self.assertIn("C2", pesan)

    def test_kursi_tidak_valid_dan_duplikat_ditolak(self):
        ok1, pesan1, _ = buat_pemesanan(self.id_jadwal, self.id_customer, ["Z9"], db_path=self.db_path)
        self.assertFalse(ok1)
        self.assertIn("tidak valid", pesan1)

        ok2, pesan2, _ = buat_pemesanan(self.id_jadwal, self.id_customer, ["A1", "A1"], db_path=self.db_path)
        self.assertFalse(ok2)
        self.assertIn("lebih dari satu kali", pesan2)

        ok3, _, _ = buat_pemesanan(self.id_jadwal, self.id_customer, [], db_path=self.db_path)
        self.assertFalse(ok3)

    def test_jadwal_lewat_ditolak(self):
        ok, pesan, _ = buat_pemesanan(self.id_jadwal_lewat, self.id_customer, ["A1"], db_path=self.db_path)
        self.assertFalse(ok)
        self.assertIn("lewat", pesan)

    def test_pembatalan_mengembalikan_kursi(self):
        ok1, _, hasil = buat_pemesanan(self.id_jadwal, self.id_customer, ["D1", "D2"], db_path=self.db_path)
        self.assertTrue(ok1)
        self.assertEqual(ambil_kursi_terpesan(self.id_jadwal, db_path=self.db_path), {"D1", "D2"})

        ok_batal, _ = batalkan_pemesanan_by_id(hasil["id_pemesanan"], db_path=self.db_path)
        self.assertTrue(ok_batal)
        self.assertEqual(ambil_kursi_terpesan(self.id_jadwal, db_path=self.db_path), set())

        # Statistik tidak menghitung pemesanan dibatalkan
        statistik = hitung_statistik_penjualan(db_path=self.db_path)
        self.assertEqual(statistik["tiket_terjual"], 0)
        self.assertEqual(statistik["total_pendapatan"], 0)

        # Kursi dapat dipesan ulang setelah dibatalkan
        ok2, _, _ = buat_pemesanan(self.id_jadwal, self.id_customer2, ["D1"], db_path=self.db_path)
        self.assertTrue(ok2)

    def test_jadwal_bentrok(self):
        # Jadwal yang ada: studio 1, besok 14:00 durasi 120 menit (selesai 16:00)
        bentrok1, _ = cek_jadwal_bentrok(1, self.tanggal_besok, "15:00", 90, db_path=self.db_path)
        self.assertTrue(bentrok1)

        # Studio berbeda tidak bentrok
        bentrok2, _ = cek_jadwal_bentrok(2, self.tanggal_besok, "14:00", 120, db_path=self.db_path)
        self.assertFalse(bentrok2)

        # Jam tepat setelah selesai tidak bentrok
        bentrok3, _ = cek_jadwal_bentrok(1, self.tanggal_besok, "16:00", 90, db_path=self.db_path)
        self.assertFalse(bentrok3)

    def test_persistensi_dan_konsistensi_multilist_database(self):
        id_film2 = simpan_film_db("Film Kedua", "Aksi", 100, "13+", "Aksi", db_path=self.db_path)
        id_jadwal2 = simpan_jadwal_db(
            id_film2, 2, self.tanggal_besok, "18:00", 60000, db_path=self.db_path
        )

        # Simulasi aplikasi dimulai ulang dan memuat ulang dari SQLite
        ml_baru = MultilistBioskop()
        muat_multilist_dari_db(ml_baru, db_path=self.db_path)
        self.assertEqual(ml_baru.hitung_film(), 2)
        self.assertEqual(ml_baru.hitung_jadwal(), 3)
        self.assertIsNotNone(ml_baru.cari_film(id_film2))
        self.assertIsNotNone(ml_baru.cari_jadwal(id_jadwal2))

        # Hapus dari DB lalu muat ulang untuk memastikan konsistensi
        hapus_jadwal_db(id_jadwal2, db_path=self.db_path)
        hapus_film_db(id_film2, db_path=self.db_path)
        muat_multilist_dari_db(ml_baru, db_path=self.db_path)
        self.assertEqual(ml_baru.hitung_film(), 1)
        self.assertEqual(ml_baru.hitung_jadwal(), 2)
        self.assertIsNone(ml_baru.cari_film(id_film2))


if __name__ == "__main__":
    unittest.main()
