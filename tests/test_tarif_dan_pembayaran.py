import os
import tempfile
import unittest
from datetime import datetime, timedelta

import app as cinebook_app
from database import (
    ambil_semua_tarif,
    ambil_tarif_untuk_jadwal,
    buat_koneksi,
    tambah_hari_libur_db,
    ubah_biaya_layanan_per_tiket,
    ubah_tarif_db,
)
from pemesanan import (
    ambil_denah_kursi,
    ambil_kursi_terpesan,
    ambil_pemesanan_by_kode,
    ambil_status_kursi_jadwal,
    buat_pemesanan,
    hitung_statistik_penjualan,
    proses_pembayaran_simulasi,
)
from seed import jalankan_seed


class TestTarifKunciKursiPembayaran(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        jalankan_seed(self.db_path)

        cinebook_app.app.config["TESTING"] = True
        cinebook_app.app.config["DB_PATH"] = self.db_path
        cinebook_app.sinkronisasi_awal(self.db_path)
        self.client = cinebook_app.app.test_client()

        # Registrasi dua pelanggan untuk pengujian
        for nama, email in [("Pelanggan Satu", "p1@mail.com"), ("Pelanggan Dua", "p2@mail.com")]:
            self.client.post(
                "/registrasi",
                data={
                    "nama_lengkap": nama,
                    "email": email,
                    "nomor_hp": "08123456789",
                    "password": "password123",
                    "konfirmasi_password": "password123",
                },
            )
        conn = buat_koneksi(self.db_path)
        try:
            self.id_p1 = conn.execute(
                "SELECT id_customer FROM customer WHERE email = 'p1@mail.com'"
            ).fetchone()["id_customer"]
            self.id_p2 = conn.execute(
                "SELECT id_customer FROM customer WHERE email = 'p2@mail.com'"
            ).fetchone()["id_customer"]
        finally:
            conn.close()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_tarif_sesuai_tipe_studio_dan_kategori_hari(self):
        # 2027-01-04 Senin, 2027-01-08 Jumat, 2027-01-09 Sabtu
        harga_reg_senin, tipe1, kat1 = ambil_tarif_untuk_jadwal(1, "2027-01-04", db_path=self.db_path)
        self.assertEqual((harga_reg_senin, tipe1, kat1), (35000, "Regular", "SENIN_KAMIS"))

        harga_reg_jumat, _, kat2 = ambil_tarif_untuk_jadwal(1, "2027-01-08", db_path=self.db_path)
        self.assertEqual((harga_reg_jumat, kat2), (40000, "JUMAT"))

        harga_reg_sabtu, _, kat3 = ambil_tarif_untuk_jadwal(1, "2027-01-09", db_path=self.db_path)
        self.assertEqual((harga_reg_sabtu, kat3), (50000, "AKHIR_PEKAN_LIBUR"))

        # Premiere (studio 2)
        self.assertEqual(ambil_tarif_untuk_jadwal(2, "2027-01-04", db_path=self.db_path)[0], 75000)
        self.assertEqual(ambil_tarif_untuk_jadwal(2, "2027-01-08", db_path=self.db_path)[0], 100000)
        self.assertEqual(ambil_tarif_untuk_jadwal(2, "2027-01-09", db_path=self.db_path)[0], 125000)

        # Hari libur manual pada hari Senin mengubah tarif menjadi akhir pekan/libur
        tambah_hari_libur_db("2027-01-04", "Libur Nasional Uji", db_path=self.db_path)
        self.assertEqual(ambil_tarif_untuk_jadwal(1, "2027-01-04", db_path=self.db_path)[0], 50000)
        self.assertEqual(ambil_tarif_untuk_jadwal(2, "2027-01-04", db_path=self.db_path)[0], 125000)

    def test_harga_otomatis_tambah_jadwal_dan_tarif_tidak_ubah_riwayat(self):
        # Buat pesanan pada jadwal 1 (harga awal)
        ok, _, hasil = buat_pemesanan(1, self.id_p1, ["A1"], db_path=self.db_path)
        self.assertTrue(ok)
        ok_bayar, _, _ = proses_pembayaran_simulasi(
            hasil["kode_booking"], self.id_p1, "QRIS", db_path=self.db_path
        )
        self.assertTrue(ok_bayar)
        total_lama = hasil["total_harga"]

        # Admin ubah tarif & biaya layanan
        daftar_tarif = ambil_semua_tarif(db_path=self.db_path)
        for t in daftar_tarif:
            if t["tipe_studio"] == "Regular" and t["kategori_hari"] == "SENIN_KAMIS":
                ubah_tarif_db(t["id_tarif"], 45000, db_path=self.db_path)
        ubah_biaya_layanan_per_tiket(5000, db_path=self.db_path)

        # Riwayat transaksi lama tidak berubah
        lama = ambil_pemesanan_by_kode(hasil["kode_booking"], db_path=self.db_path)
        self.assertEqual(lama["total_harga"], total_lama)
        self.assertEqual(lama["biaya_layanan"], 3000)

        # Login admin & tambah jadwal baru di Senin 2027-01-11 -> otomatis Rp 45.000
        self.client.post("/admin/login", data={"username": "admin", "password": "admin123"})
        self.client.post(
            "/admin/jadwal/tambah",
            data={"id_film": "1", "id_studio": "1", "tanggal": "2027-01-11", "jam_tayang": "19:00"},
            follow_redirects=True,
        )
        conn = buat_koneksi(self.db_path)
        try:
            jadwal_baru = conn.execute(
                "SELECT id_jadwal, harga FROM jadwal WHERE tanggal = '2027-01-11' AND jam_tayang = '19:00'"
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(jadwal_baru)
        self.assertEqual(jadwal_baru["harga"], 45000)
        # Multilist tetap sinkron dengan harga baru
        _, node_jadwal = cinebook_app.bioskop.cari_jadwal(jadwal_baru["id_jadwal"])
        self.assertEqual(node_jadwal.harga, 45000)

    def test_kunci_kursi_kedaluwarsa_dan_tolak_pembayaran_kedaluwarsa(self):
        t0 = datetime.now()
        ok, _, hasil = buat_pemesanan(1, self.id_p1, ["C1", "C2"], db_path=self.db_path, sekarang=t0)
        self.assertTrue(ok)
        self.assertEqual(hasil["status"], "MENUNGGU_PEMBAYARAN")

        # Sebelum 10 menit: kursi berstatus DIKUNCI & pelanggan lain ditolak
        status_peta = ambil_status_kursi_jadwal(1, db_path=self.db_path, sekarang=t0 + timedelta(minutes=5))
        self.assertEqual(status_peta.get("C1"), "DIKUNCI")
        ok_bentrok, _, _ = buat_pemesanan(
            1, self.id_p2, ["C1"], db_path=self.db_path, sekarang=t0 + timedelta(minutes=5)
        )
        self.assertFalse(ok_bentrok)

        # Setelah 10 menit: pembayaran ditolak, status KEDALUWARSA, kursi dilepas
        t_lewat = t0 + timedelta(minutes=11)
        ok_bayar, pesan_bayar, _ = proses_pembayaran_simulasi(
            hasil["kode_booking"], self.id_p1, "E-Wallet", db_path=self.db_path, sekarang=t_lewat
        )
        self.assertFalse(ok_bayar)
        self.assertIn("KEDALUWARSA", pesan_bayar)

        data = ambil_pemesanan_by_kode(hasil["kode_booking"], db_path=self.db_path, sekarang=t_lewat)
        self.assertEqual(data["status"], "KEDALUWARSA")
        self.assertEqual(ambil_kursi_terpesan(1, db_path=self.db_path, sekarang=t_lewat), set())

        # Pelanggan lain kini dapat memesan kursi C1
        ok_p2, _, _ = buat_pemesanan(1, self.id_p2, ["C1"], db_path=self.db_path, sekarang=t_lewat)
        self.assertTrue(ok_p2)

    def test_pembayaran_berhasil_idempotent_eticket_dan_statistik(self):
        ok, _, hasil = buat_pemesanan(1, self.id_p1, ["D1", "D2"], db_path=self.db_path)
        self.assertTrue(ok)
        kode = hasil["kode_booking"]

        # Belum bayar -> halaman menampilkan Menunggu Pembayaran (bukan E-Ticket)
        self.client.post("/login", data={"email": "p1@mail.com", "password": "password123"})
        r_pending = self.client.get(f"/pemesanan/{kode}")
        self.assertIn(b"MENUNGGU_PEMBAYARAN", r_pending.data)
        self.assertIn(b"Bayar Sekarang", r_pending.data)

        # Statistik belum menghitung pesanan MENUNGGU_PEMBAYARAN
        stat0 = hitung_statistik_penjualan(db_path=self.db_path)
        self.assertEqual(stat0["tiket_terjual"], 0)
        self.assertEqual(stat0["total_pendapatan"], 0)
        self.assertEqual(stat0["total_biaya_layanan"], 0)

        # Pembayaran simulasi pertama -> BERHASIL
        ok1, _, res1 = proses_pembayaran_simulasi(kode, self.id_p1, "Transfer Bank", db_path=self.db_path)
        self.assertTrue(ok1)
        self.assertFalse(res1["sudah_dibayar"])

        # Pembayaran ulang (klik ganda) -> idempotent, tidak membuat tiket/transaksi ganda
        ok2, _, res2 = proses_pembayaran_simulasi(kode, self.id_p1, "QRIS", db_path=self.db_path)
        self.assertTrue(ok2)
        self.assertTrue(res2["sudah_dibayar"])

        # Status kursi sekarang TERPESAN
        denah = ambil_denah_kursi(1, db_path=self.db_path)
        kursi_d1 = [k for b in denah if b["baris"] == "D" for k in b["kursi"] if k["nomor"] == "D1"][0]
        self.assertEqual(kursi_d1["status"], "TERPESAN")

        # E-ticket diterbitkan untuk status BERHASIL
        r_tiket = self.client.get(f"/pemesanan/{kode}")
        self.assertIn(b"E-Ticket", r_tiket.data)
        self.assertIn(b"BERHASIL", r_tiket.data)

        # Statistik hanya menghitung 1 transaksi BERHASIL (2 tiket)
        stat1 = hitung_statistik_penjualan(db_path=self.db_path)
        self.assertEqual(stat1["tiket_terjual"], 2)
        self.assertEqual(stat1["total_biaya_layanan"], 6000)
        self.assertEqual(stat1["total_pendapatan"], hasil["total_harga"])


if __name__ == "__main__":
    unittest.main()
