class NodeFilm:
    """Node parent yang menyimpan data film dan pointer ke child jadwal."""

    def __init__(self, id_film, judul, genre, durasi, rating_usia, sinopsis):
        self.id_film = id_film
        self.judul = judul
        self.genre = genre
        self.durasi = durasi
        self.rating_usia = rating_usia
        self.sinopsis = sinopsis
        self.first_child = None
        self.next = None


class NodeJadwal:
    """Node child yang menyimpan data jadwal tayang untuk suatu film."""

    def __init__(self, id_jadwal, id_studio, tanggal, jam_tayang, harga):
        self.id_jadwal = id_jadwal
        self.id_studio = id_studio
        self.tanggal = tanggal
        self.jam_tayang = jam_tayang
        self.harga = harga
        self.next = None


class MultilistBioskop:
    """Implementasi struktur data Multilist Parent-Child (Film -> Jadwal)."""

    def __init__(self):
        self.first = None

    # ==================== OPERASI PARENT (FILM) ====================

    def tambah_film(self, id_film, judul, genre, durasi, rating_usia, sinopsis):
        """Menambahkan node film di akhir list parent."""
        if self.cari_film(id_film) is not None:
            return False

        node_baru = NodeFilm(id_film, judul, genre, durasi, rating_usia, sinopsis)
        if self.first is None:
            self.first = node_baru
            return True

        # Traversal sampai node film terakhir
        sekarang = self.first
        while sekarang.next is not None:
            sekarang = sekarang.next
        sekarang.next = node_baru
        return True

    def cari_film(self, id_film):
        """Mencari node film berdasarkan id_film dengan traversal while."""
        sekarang = self.first
        while sekarang is not None:
            if sekarang.id_film == id_film:
                return sekarang
            sekarang = sekarang.next
        return None

    def ubah_film(self, id_film, judul, genre, durasi, rating_usia, sinopsis):
        """Mengubah data pada node film yang ditemukan."""
        film = self.cari_film(id_film)
        if film is None:
            return False

        film.judul = judul
        film.genre = genre
        film.durasi = durasi
        film.rating_usia = rating_usia
        film.sinopsis = sinopsis
        return True

    def hapus_film(self, id_film):
        """Menghapus node film dengan menghubungkan kembali pointer next."""
        sekarang = self.first
        sebelumnya = None

        while sekarang is not None:
            if sekarang.id_film == id_film:
                if sebelumnya is None:
                    self.first = sekarang.next
                else:
                    sebelumnya.next = sekarang.next
                # Lepaskan referensi child dan next dari node yang dihapus
                sekarang.first_child = None
                sekarang.next = None
                return True
            sebelumnya = sekarang
            sekarang = sekarang.next
        return False

    # ==================== OPERASI CHILD (JADWAL) ====================

    def tambah_jadwal(self, id_film, id_jadwal, id_studio, tanggal, jam_tayang, harga):
        """Menambahkan node jadwal di akhir list child milik suatu film."""
        parent = self.cari_film(id_film)
        if parent is None:
            return False

        if self.cari_jadwal(id_jadwal) is not None:
            return False

        node_baru = NodeJadwal(id_jadwal, id_studio, tanggal, jam_tayang, harga)
        if parent.first_child is None:
            parent.first_child = node_baru
            return True

        # Traversal sampai node jadwal terakhir pada parent tersebut
        child = parent.first_child
        while child.next is not None:
            child = child.next
        child.next = node_baru
        return True

    def cari_jadwal(self, id_jadwal):
        """Mencari node jadwal di seluruh film. Mengembalikan (parent, child) atau None."""
        parent = self.first
        while parent is not None:
            child = parent.first_child
            while child is not None:
                if child.id_jadwal == id_jadwal:
                    return (parent, child)
                child = child.next
            parent = parent.next
        return None

    def ubah_jadwal(self, id_jadwal, id_studio, tanggal, jam_tayang, harga, id_film_baru=None):
        """Mengubah data jadwal. Jika id_film_baru berbeda, jadwal dipindahkan ke parent baru."""
        hasil = self.cari_jadwal(id_jadwal)
        if hasil is None:
            return False

        parent_lama, child = hasil

        # Jika film tidak berubah, cukup perbarui atribut node child
        if id_film_baru is None or id_film_baru == parent_lama.id_film:
            child.id_studio = id_studio
            child.tanggal = tanggal
            child.jam_tayang = jam_tayang
            child.harga = harga
            return True

        # Jika pindah parent, pastikan parent baru ada
        parent_baru = self.cari_film(id_film_baru)
        if parent_baru is None:
            return False

        self.hapus_jadwal(id_jadwal)
        return self.tambah_jadwal(id_film_baru, id_jadwal, id_studio, tanggal, jam_tayang, harga)

    def hapus_jadwal(self, id_jadwal):
        """Menghapus node jadwal dengan menghubungkan kembali pointer next child."""
        parent = self.first
        while parent is not None:
            child = parent.first_child
            sebelumnya = None
            while child is not None:
                if child.id_jadwal == id_jadwal:
                    if sebelumnya is None:
                        parent.first_child = child.next
                    else:
                        sebelumnya.next = child.next
                    child.next = None
                    return True
                sebelumnya = child
                child = child.next
            parent = parent.next
        return False

    # ==================== OPERASI TRAVERSAL ====================

    def tampilkan_semua(self):
        """Traversal seluruh film beserta jadwalnya untuk dikirim ke template HTML."""
        hasil = []
        parent = self.first
        while parent is not None:
            daftar_jadwal = self._konversi_jadwal(parent.first_child)
            hasil.append({
                "id_film": parent.id_film,
                "judul": parent.judul,
                "genre": parent.genre,
                "durasi": parent.durasi,
                "rating_usia": parent.rating_usia,
                "sinopsis": parent.sinopsis,
                "jumlah_jadwal": len(daftar_jadwal),
                "jadwal": daftar_jadwal,
                "next_id": parent.next.id_film if parent.next is not None else None,
                "first_child_id": parent.first_child.id_jadwal if parent.first_child is not None else None,
            })
            parent = parent.next
        return hasil

    def tampilkan_jadwal(self, id_film):
        """Traversal seluruh jadwal milik film tertentu."""
        parent = self.cari_film(id_film)
        if parent is None:
            return []
        return self._konversi_jadwal(parent.first_child)

    def _konversi_jadwal(self, first_child):
        """Membantu mengonversi linked list child menjadi list dictionary untuk tampilan."""
        daftar = []
        child = first_child
        while child is not None:
            daftar.append({
                "id_jadwal": child.id_jadwal,
                "id_studio": child.id_studio,
                "tanggal": child.tanggal,
                "jam_tayang": child.jam_tayang,
                "harga": child.harga,
                "next_id": child.next.id_jadwal if child.next is not None else None,
            })
            child = child.next
        return daftar

    def hitung_film(self):
        """Menghitung total node parent (film)."""
        jumlah = 0
        parent = self.first
        while parent is not None:
            jumlah += 1
            parent = parent.next
        return jumlah

    def hitung_jadwal(self):
        """Menghitung total node child (jadwal) di seluruh film."""
        jumlah = 0
        parent = self.first
        while parent is not None:
            child = parent.first_child
            while child is not None:
                jumlah += 1
                child = child.next
            parent = parent.next
        return jumlah

    def cari_film_berdasarkan_judul(self, kata_kunci):
        """Mencari film berdasarkan potongan judul dengan traversal while."""
        kata = (kata_kunci or "").strip().lower()
        hasil = []
        parent = self.first
        while parent is not None:
            if not kata or kata in parent.judul.lower() or kata in (parent.genre or "").lower():
                hasil.append({
                    "id_film": parent.id_film,
                    "judul": parent.judul,
                    "genre": parent.genre,
                    "durasi": parent.durasi,
                    "rating_usia": parent.rating_usia,
                    "sinopsis": parent.sinopsis,
                    "jadwal": self._konversi_jadwal(parent.first_child),
                })
            parent = parent.next
        return hasil

    def buat_diagram_teks(self):
        """Membuat representasi visual ASCII dari struktur Multilist aktual."""
        if self.first is None:
            return "First\n  |\nNone"

        kolom_parent = []
        kolom_child = []
        parent = self.first
        while parent is not None:
            kolom_parent.append(f"Film {parent.id_film}")
            anak = []
            child = parent.first_child
            while child is not None:
                anak.append(f"Jadwal {child.id_jadwal}")
                child = child.next
            anak.append("None")
            kolom_child.append(anak)
            parent = parent.next

        lebar = 13
        baris = ["First", "  |"]

        header_parent = " --> ".join(label.ljust(0) for label in kolom_parent) + " --> None"
        baris.append(header_parent)

        # Hitung posisi kolom tiap label parent agar garis vertikal lurus
        posisi = []
        pos = 0
        for label in kolom_parent:
            posisi.append(pos)
            pos += len(label) + len(" --> ")

        def susun_baris(pasangan_pos_teks):
            teks = ""
            for p, nilai in pasangan_pos_teks:
                if len(teks) < p:
                    teks += " " * (p - len(teks))
                teks += nilai
            return teks

        # Baris penghubung ke first_child
        baris.append(susun_baris([(p + 2, "|") for p in posisi]))

        maks_kedalaman = max(len(anak) for anak in kolom_child)
        for tingkat in range(maks_kedalaman):
            item_baris = []
            panah_bawah = []
            for idx, p in enumerate(posisi):
                if tingkat < len(kolom_child[idx]):
                    item_baris.append((p, kolom_child[idx][tingkat]))
                    if tingkat + 1 < len(kolom_child[idx]):
                        panah_bawah.append((p + 2, "|"))
            baris.append(susun_baris(item_baris))
            if panah_bawah:
                baris.append(susun_baris(panah_bawah))

        return "\n".join(baris)

    def kosongkan(self):
        """Menghapus referensi head agar multilist dapat dimuat ulang dari database."""
        self.first = None
