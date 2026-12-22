import unittest

from multilist import MultilistBioskop


class TestMultilistBioskop(unittest.TestCase):
    def setUp(self):
        self.ml = MultilistBioskop()

    def test_tambah_dan_hitung_parent(self):
        self.assertTrue(self.ml.tambah_film(1, "Film A", "Drama", 100, "SU", "Sinopsis A"))
        self.assertTrue(self.ml.tambah_film(2, "Film B", "Aksi", 120, "13+", "Sinopsis B"))
        # Duplikat id_film harus ditolak
        self.assertFalse(self.ml.tambah_film(1, "Film Duplikat", "Drama", 90, "SU", ""))
        self.assertEqual(self.ml.hitung_film(), 2)
        self.assertEqual(self.ml.first.id_film, 1)
        self.assertEqual(self.ml.first.next.id_film, 2)
        self.assertIsNone(self.ml.first.next.next)

    def test_hapus_parent(self):
        self.ml.tambah_film(1, "Film A", "Drama", 100, "SU", "")
        self.ml.tambah_film(2, "Film B", "Aksi", 120, "13+", "")
        self.ml.tambah_film(3, "Film C", "Komedi", 95, "SU", "")

        # Hapus node tengah
        self.assertTrue(self.ml.hapus_film(2))
        self.assertEqual(self.ml.hitung_film(), 2)
        self.assertEqual(self.ml.first.next.id_film, 3)

        # Hapus node pertama (head)
        self.assertTrue(self.ml.hapus_film(1))
        self.assertEqual(self.ml.first.id_film, 3)

        # Hapus node tidak ada
        self.assertFalse(self.ml.hapus_film(99))

        # Hapus node terakhir
        self.assertTrue(self.ml.hapus_film(3))
        self.assertIsNone(self.ml.first)

    def test_tambah_dan_hitung_child(self):
        self.ml.tambah_film(1, "Film A", "Drama", 100, "SU", "")
        self.assertTrue(self.ml.tambah_jadwal(1, 101, 1, "2027-01-01", "10:00", 40000))
        self.assertTrue(self.ml.tambah_jadwal(1, 102, 2, "2027-01-01", "13:00", 45000))
        # Film tidak ada
        self.assertFalse(self.ml.tambah_jadwal(99, 103, 1, "2027-01-01", "15:00", 40000))
        # Jadwal duplikat
        self.assertFalse(self.ml.tambah_jadwal(1, 101, 1, "2027-01-01", "15:00", 40000))

        self.assertEqual(self.ml.hitung_jadwal(), 2)
        parent = self.ml.cari_film(1)
        self.assertEqual(parent.first_child.id_jadwal, 101)
        self.assertEqual(parent.first_child.next.id_jadwal, 102)
        self.assertIsNone(parent.first_child.next.next)

    def test_hapus_child(self):
        self.ml.tambah_film(1, "Film A", "Drama", 100, "SU", "")
        self.ml.tambah_jadwal(1, 101, 1, "2027-01-01", "10:00", 40000)
        self.ml.tambah_jadwal(1, 102, 1, "2027-01-01", "13:00", 40000)
        self.ml.tambah_jadwal(1, 103, 1, "2027-01-01", "16:00", 40000)

        # Hapus child pertama
        self.assertTrue(self.ml.hapus_jadwal(101))
        self.assertEqual(self.ml.cari_film(1).first_child.id_jadwal, 102)

        # Hapus child terakhir
        self.assertTrue(self.ml.hapus_jadwal(103))
        self.assertIsNone(self.ml.cari_film(1).first_child.next)

        # Hapus child tidak ada
        self.assertFalse(self.ml.hapus_jadwal(999))
        self.assertEqual(self.ml.hitung_jadwal(), 1)

    def test_pencarian_film_dan_jadwal(self):
        self.ml.tambah_film(1, "Film A", "Drama", 100, "SU", "")
        self.ml.tambah_film(2, "Film B", "Aksi", 120, "13+", "")
        self.ml.tambah_jadwal(2, 201, 1, "2027-01-02", "19:00", 50000)

        film = self.ml.cari_film(2)
        self.assertIsNotNone(film)
        self.assertEqual(film.judul, "Film B")
        self.assertIsNone(self.ml.cari_film(99))

        hasil_jadwal = self.ml.cari_jadwal(201)
        self.assertIsNotNone(hasil_jadwal)
        parent, child = hasil_jadwal
        self.assertEqual(parent.id_film, 2)
        self.assertEqual(child.harga, 50000)
        self.assertIsNone(self.ml.cari_jadwal(999))

    def test_ubah_film_dan_jadwal(self):
        self.ml.tambah_film(1, "Film A", "Drama", 100, "SU", "")
        self.ml.tambah_film(2, "Film B", "Aksi", 120, "13+", "")
        self.ml.tambah_jadwal(1, 101, 1, "2027-01-01", "10:00", 40000)

        self.assertTrue(self.ml.ubah_film(1, "Film A Revisi", "Komedi", 110, "13+", "Baru"))
        self.assertEqual(self.ml.cari_film(1).judul, "Film A Revisi")

        # Pindahkan jadwal 101 dari film 1 ke film 2
        self.assertTrue(self.ml.ubah_jadwal(101, 2, "2027-01-05", "20:00", 60000, id_film_baru=2))
        self.assertEqual(len(self.ml.tampilkan_jadwal(1)), 0)
        jadwal_film2 = self.ml.tampilkan_jadwal(2)
        self.assertEqual(len(jadwal_film2), 1)
        self.assertEqual(jadwal_film2[0]["harga"], 60000)

    def test_traversal_multilist(self):
        self.ml.tambah_film(1, "Film A", "Drama", 100, "SU", "")
        self.ml.tambah_film(2, "Film B", "Aksi", 120, "13+", "")
        self.ml.tambah_jadwal(1, 101, 1, "2027-01-01", "10:00", 40000)
        self.ml.tambah_jadwal(1, 102, 2, "2027-01-01", "14:00", 45000)
        self.ml.tambah_jadwal(2, 201, 1, "2027-01-02", "18:00", 50000)

        semua = self.ml.tampilkan_semua()
        self.assertEqual(len(semua), 2)
        self.assertEqual(semua[0]["jumlah_jadwal"], 2)
        self.assertEqual(semua[0]["next_id"], 2)
        self.assertEqual(semua[0]["first_child_id"], 101)
        self.assertIsNone(semua[1]["next_id"])
        self.assertEqual(len(self.ml.tampilkan_jadwal(1)), 2)

        diagram = self.ml.buat_diagram_teks()
        self.assertIn("First", diagram)
        self.assertIn("Film 1", diagram)
        self.assertIn("Jadwal 101", diagram)
        self.assertIn("None", diagram)


if __name__ == "__main__":
    unittest.main()
