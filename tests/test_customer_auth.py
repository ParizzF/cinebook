import os
import tempfile
import unittest

import app as cinebook_app
from database import ambil_customer_by_email, buat_koneksi
from pemesanan import ambil_pemesanan_by_kode
from seed import jalankan_seed


class TestCustomerAuthDanOtorisasi(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        jalankan_seed(self.db_path)

        cinebook_app.app.config["TESTING"] = True
        cinebook_app.app.config["DB_PATH"] = self.db_path
        cinebook_app.sinkronisasi_awal(self.db_path)
        self.client = cinebook_app.app.test_client()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def _registrasi(self, nama, email, hp, password, konfirmasi=None):
        return self.client.post(
            "/registrasi",
            data={
                "nama_lengkap": nama,
                "email": email,
                "nomor_hp": hp,
                "password": password,
                "konfirmasi_password": password if konfirmasi is None else konfirmasi,
            },
            follow_redirects=True,
        )

    def _login_customer(self, email, password):
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=True,
        )

    def _logout_customer(self):
        return self.client.post("/logout", follow_redirects=True)

    def _login_admin(self, username="admin", password="admin123"):
        return self.client.post(
            "/admin/login",
            data={"username": username, "password": password},
            follow_redirects=True,
        )

    def test_registrasi_login_logout_dan_validasi(self):
        # Password tidak cocok ditolak
        r_fail = self._registrasi("Andi", "andi@mail.com", "081111", "password1", "password2")
        self.assertIn(b"tidak cocok", r_fail.data)
        self.assertIsNone(ambil_customer_by_email("andi@mail.com", db_path=self.db_path))

        # Registrasi valid
        r_ok = self._registrasi("Andi Wijaya", "andi@mail.com", "081111222333", "password123")
        self.assertIn(b"Registrasi berhasil", r_ok.data)
        customer = ambil_customer_by_email("andi@mail.com", db_path=self.db_path)
        self.assertIsNotNone(customer)
        self.assertNotEqual(customer["password_hash"], "password123")

        # Email duplikat ditolak
        r_dup = self._registrasi("Andi 2", "andi@mail.com", "081111", "password123")
        self.assertIn(b"sudah terdaftar", r_dup.data)

        # Login salah ditolak
        r_wrong = self._login_customer("andi@mail.com", "salah123")
        self.assertIn(b"salah", r_wrong.data)

        # Login benar berhasil
        r_login = self._login_customer("andi@mail.com", "password123")
        self.assertIn(b"Selamat datang, Andi Wijaya", r_login.data)

        # Logout berhasil
        r_logout = self._logout_customer()
        self.assertIn(b"Anda telah logout", r_logout.data)

    def test_ubah_profil_dan_password(self):
        self._registrasi("Bela", "bela@mail.com", "082222", "rahasia123")
        self._login_customer("bela@mail.com", "rahasia123")

        r_prof = self.client.post(
            "/profil/ubah",
            data={"nama_lengkap": "Bela Putri", "nomor_hp": "089999888"},
            follow_redirects=True,
        )
        self.assertIn(b"Profil berhasil diperbarui", r_prof.data)
        self.assertIn(b"Bela Putri", r_prof.data)
        self.assertIn(b"089999888", r_prof.data)

        # Ubah password salah password lama
        r_pw_fail = self.client.post(
            "/profil/password",
            data={
                "password_lama": "salahhh",
                "password_baru": "baru1234",
                "konfirmasi_password": "baru1234",
            },
            follow_redirects=True,
        )
        self.assertIn(b"tidak sesuai", r_pw_fail.data)

        # Ubah password berhasil & bisa login dengan password baru
        r_pw_ok = self.client.post(
            "/profil/password",
            data={
                "password_lama": "rahasia123",
                "password_baru": "baru1234",
                "konfirmasi_password": "baru1234",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Password berhasil diperbarui", r_pw_ok.data)
        self._logout_customer()
        r_login_new = self._login_customer("bela@mail.com", "baru1234")
        self.assertIn(b"Selamat datang, Bela Putri", r_login_new.data)

    def test_pemesanan_wajib_login_dan_pakai_identitas_session(self):
        # Guest tidak bisa langsung memesan
        r_guest = self.client.post("/pemesanan", data={"id_jadwal": "1", "kursi": ["A1"]})
        self.assertEqual(r_guest.status_code, 302)
        self.assertIn("/login", r_guest.location)

        # Registrasi & login sebagai Citra
        self._registrasi("Citra Lestari", "citra@mail.com", "083333", "password123")
        self._login_customer("citra@mail.com", "password123")

        # Halaman konfirmasi menampilkan identitas akun, subtotal, biaya layanan, dan total
        # 2 x 40.000 = 80.000 + 2 x 3.000 = 6.000 => Rp 86.000
        r_konf = self.client.post(
            "/pemesanan/konfirmasi",
            data={"id_jadwal": "1", "kursi": ["A1", "A2"]},
        )
        self.assertEqual(r_konf.status_code, 200)
        self.assertIn(b"Citra Lestari", r_konf.data)
        self.assertIn(b"citra@mail.com", r_konf.data)
        self.assertIn(b"Rp 80.000", r_konf.data)
        self.assertIn(b"Rp 6.000", r_konf.data)
        self.assertIn(b"Rp 86.000", r_konf.data)

        # Coba kirim nama_pelanggan palsu -> harus tetap diabaikan dan memakai nama session
        r_book = self.client.post(
            "/pemesanan",
            data={
                "id_jadwal": "1",
                "kursi": ["A1", "A2"],
                "nama_pelanggan": "Nama Palsu",
                "id_customer": "999",
            },
            follow_redirects=True,
        )
        self.assertEqual(r_book.status_code, 200)
        self.assertIn(b"Citra Lestari", r_book.data)
        self.assertNotIn(b"Nama Palsu", r_book.data)

        # Ambil kode booking dari DB
        conn = buat_koneksi(self.db_path)
        try:
            kode = conn.execute("SELECT kode_booking FROM pemesanan ORDER BY id_pemesanan DESC LIMIT 1").fetchone()["kode_booking"]
        finally:
            conn.close()

        data = ambil_pemesanan_by_kode(kode, db_path=self.db_path)
        self.assertEqual(data["nama_pelanggan"], "Citra Lestari")
        self.assertEqual(data["email_customer"], "citra@mail.com")

        # Riwayat pemesanan menampilkan transaksi milik Citra
        r_riwayat = self.client.get("/riwayat-pemesanan")
        self.assertEqual(r_riwayat.status_code, 200)
        self.assertIn(kode.encode(), r_riwayat.data)

    def test_isolasi_customer_dan_admin(self):
        # Customer A memesan tiket
        self._registrasi("Customer A", "a@mail.com", "081000", "password123")
        self._login_customer("a@mail.com", "password123")
        self.client.post("/pemesanan", data={"id_jadwal": "1", "kursi": ["B1"]}, follow_redirects=True)

        conn = buat_koneksi(self.db_path)
        try:
            kode_a = conn.execute("SELECT kode_booking FROM pemesanan ORDER BY id_pemesanan DESC LIMIT 1").fetchone()["kode_booking"]
        finally:
            conn.close()

        # Customer A tidak boleh mengakses dashboard admin atau data pelanggan admin
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.assertEqual(self.client.get("/admin/pelanggan").status_code, 302)

        # Switch ke Customer B
        self._logout_customer()
        self._registrasi("Customer B", "b@mail.com", "082000", "password123")
        self._login_customer("b@mail.com", "password123")

        # Customer B tidak boleh melihat atau membatalkan tiket Customer A
        self.assertEqual(self.client.get(f"/pemesanan/{kode_a}").status_code, 403)
        self.assertEqual(self.client.post(f"/pemesanan/{kode_a}/batal").status_code, 403)

        # Riwayat Customer B tidak memuat tiket Customer A
        r_riwayat_b = self.client.get("/riwayat-pemesanan")
        self.assertNotIn(kode_a.encode(), r_riwayat_b.data)

        # Admin login tetap berfungsi dan dapat melihat seluruh pelanggan & transaksi
        self._logout_customer()
        r_admin = self._login_admin()
        self.assertIn(b"Dashboard Administrator", r_admin.data)

        r_pelanggan = self.client.get("/admin/pelanggan")
        self.assertEqual(r_pelanggan.status_code, 200)
        self.assertIn(b"a@mail.com", r_pelanggan.data)
        self.assertIn(b"b@mail.com", r_pelanggan.data)

        r_transaksi = self.client.get("/admin/pemesanan")
        self.assertEqual(r_transaksi.status_code, 200)
        self.assertIn(kode_a.encode(), r_transaksi.data)


if __name__ == "__main__":
    unittest.main()
