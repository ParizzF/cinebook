# PRODUCT REQUIREMENTS DOCUMENT (PRD)

# SISTEM PEMESANAN TIKET BIOSKOP — CINEBOOK

## 1. Latar Belakang dan Tujuan

Aplikasi CineBook dibuat untuk memenuhi Tugas Besar Mata Kuliah Struktur Data dengan menerapkan konsep Multilist Parent–Child pada sistem pemesanan tiket bioskop berbasis web.

Fokus pengembangan adalah fungsionalitas backend, pengelolaan data, algoritma, dan implementasi struktur data Multilist sesuai materi perkuliahan.

Desain frontend akan dikerjakan oleh anggota kelompok lain.

## 2. Teknologi yang Digunakan

- Bahasa pemrograman: Python.
- Framework backend: Flask.
- Database: SQLite menggunakan sqlite3.
- Template engine: Jinja2.
- Frontend sementara: HTML standar.
- Pengujian: Python unittest.
- Struktur data: Multilist Parent–Child.

Jangan menggunakan React, Node.js, Bootstrap, Tailwind, SQLAlchemy, MySQL, Docker atau teknologi tambahan yang tidak diperlukan.

### Ketentuan Versi dan Instalasi

- PRD tidak menetapkan versi Python, Flask, atau library lainnya. Antigravity menentukan versi yang kompatibel berdasarkan lingkungan pengembangan yang tersedia.
- Gunakan Python dan library yang sudah terpasang. Periksa ketersediaan dependensi satu kali sebelum mulai.
- Jangan melakukan instalasi, upgrade, downgrade, atau perubahan versi otomatis. Pengguna akan menginstal dependensi yang diperlukan secara manual.
- Jika dependensi belum tersedia atau tidak kompatibel, berikan perintah instalasi yang diperlukan secara singkat dan tunggu pengguna menyelesaikannya sebelum melanjutkan pekerjaan yang bergantung padanya.
- File requirements.txt cukup mencantumkan nama dependensi yang dibutuhkan, tanpa menetapkan nomor versi tertentu.

## 3. Ketentuan Penulisan Program

- Gunakan penamaan fungsi, class, dan variabel dalam bahasa Indonesia yang mudah dipahami.
- Gunakan komentar bahasa Indonesia pada bagian algoritma yang penting.
- Gunakan kode program sederhana yang sesuai dengan tingkat mahasiswa.
- Hindari teknik pemrograman yang terlalu kompleks.
- Jangan membuat abstraksi atau lapisan program yang tidak diperlukan.
- Pisahkan logika backend, struktur data, database, dan tampilan HTML.
- Pertahankan istilah first, next, parent, child, dan None agar sesuai dengan materi struktur data dari dosen.

## 4. Fungsionalitas Aplikasi

### A. Pengelolaan Film

- Menambah film.
- Mengubah film.
- Menghapus film.
- Mencari film.
- Menampilkan seluruh film.

### B. Pengelolaan Jadwal

- Menambahkan jadwal pada film tertentu.
- Mengubah jadwal.
- Menghapus jadwal.
- Mencari jadwal.
- Menampilkan seluruh jadwal berdasarkan film.

### C. Pemesanan Tiket

- Memilih film.
- Memilih jadwal tayang.
- Menampilkan kursi yang tersedia.
- Memilih satu atau beberapa kursi.
- Mengisi nama pelanggan.
- Menghitung total harga tiket.
- Melakukan pemesanan.
- Menghasilkan kode booking.
- Mencari data pemesanan.
- Membatalkan pemesanan.
- Menampilkan informasi tiket.

### D. Administrator

- Login dan logout.
- Mengelola data film.
- Mengelola jadwal tayang.
- Melihat data pemesanan.
- Membatalkan pemesanan.
- Melihat jumlah tiket terjual.
- Melihat total pendapatan dari pemesanan aktif.
- Melihat struktur Multilist.

Tidak diperlukan fitur registrasi pelanggan.

## 5. Implementasi Struktur Data Multilist

Multilist merupakan komponen utama aplikasi dan wajib digunakan dalam proses pengelolaan film dan jadwal tayang.

Gunakan hubungan one-to-many:

- Parent: Film.
- Child: Jadwal tayang.
- Satu film dapat memiliki banyak jadwal tayang.
- First menunjuk film pertama.
- Next menunjuk node berikutnya.
- First_child menunjuk jadwal pertama pada suatu film.

### Deklarasi Class NodeFilm

    class NodeFilm:
        id_film
        judul
        genre
        durasi
        rating_usia
        sinopsis
        first_child
        next

### Deklarasi Class NodeJadwal

    class NodeJadwal:
        id_jadwal
        id_studio
        tanggal
        jam_tayang
        harga
        next

### Deklarasi Class MultilistBioskop

    class MultilistBioskop:
        first

Deklarasi di atas merupakan rancangan atribut. Implementasikan menggunakan constructor Python yang valid.

### Fungsi Multilist yang Wajib Dibuat

Parent:

- tambah_film()
- hapus_film()
- ubah_film()
- cari_film()

Child:

- tambah_jadwal()
- hapus_jadwal()
- ubah_jadwal()
- cari_jadwal()

Traversal:

- tampilkan_semua()
- tampilkan_jadwal()
- hitung_film()
- hitung_jadwal()

### Ketentuan Algoritma

- Gunakan class dan object reference Python sebagai representasi pointer.
- Penambahan node dilakukan dengan mengatur reference next.
- Penghapusan node dilakukan dengan menghubungkan kembali reference node yang berkaitan.
- Pencarian dilakukan melalui traversal linked list.
- Traversal menggunakan perulangan while sampai None.
- Jangan menggunakan Python List atau Dictionary sebagai pengganti struktur Multilist.
- List atau Dictionary hanya boleh digunakan untuk mengirim hasil traversal ke template HTML.
- Jangan menjadikan Multilist sebagai modul demonstrasi yang tidak digunakan aplikasi.
- Seluruh proses penambahan, perubahan, penghapusan, dan pencarian film serta jadwal harus menggunakan Multilist.

SQLite berfungsi sebagai penyimpanan permanen. Saat aplikasi dijalankan, data film dan jadwal dari SQLite dimuat ke dalam Multilist.

Setiap perubahan data harus disinkronkan dengan database. Jika operasi database gagal, pastikan Multilist tidak mengalami inkonsistensi.

Gunakan aplikasi single-process untuk tahap MVP.

## 6. Rancangan Database

### Tabel film

    id_film INTEGER PRIMARY KEY
    judul TEXT NOT NULL
    genre TEXT
    durasi INTEGER
    rating_usia TEXT
    sinopsis TEXT

### Tabel studio

    id_studio INTEGER PRIMARY KEY
    nama_studio TEXT NOT NULL
    kapasitas INTEGER

### Tabel jadwal

    id_jadwal INTEGER PRIMARY KEY
    id_film INTEGER REFERENCES film(id_film)
    id_studio INTEGER REFERENCES studio(id_studio)
    tanggal TEXT
    jam_tayang TEXT
    harga INTEGER

### Tabel pemesanan

    id_pemesanan INTEGER PRIMARY KEY
    kode_booking TEXT UNIQUE
    id_jadwal INTEGER REFERENCES jadwal(id_jadwal)
    nama_pelanggan TEXT
    total_harga INTEGER
    status TEXT
    waktu_pemesanan TEXT

### Tabel detail_pemesanan

    id_detail INTEGER PRIMARY KEY
    id_pemesanan INTEGER REFERENCES pemesanan(id_pemesanan)
    nomor_kursi TEXT

### Tabel admin

    id_admin INTEGER PRIMARY KEY
    username TEXT UNIQUE
    password_hash TEXT

Aktifkan foreign key pada SQLite.

## 7. Aturan Bisnis

- Aplikasi menggunakan satu bioskop dengan dua studio.
- Setiap studio memiliki 48 kursi.
- Kursi terdiri dari 6 baris dan 8 kolom.
- Nomor kursi dimulai dari A1 sampai F8.
- Ketersediaan kursi ditentukan berdasarkan jadwal tayang.
- Kursi yang telah dipesan pada jadwal tertentu tidak dapat dipesan kembali.
- Tolak nomor kursi yang tidak valid.
- Tolak kursi yang dipilih lebih dari satu kali dalam satu pemesanan.
- Validasi ketersediaan kursi dan penyimpanan pemesanan harus menggunakan satu transaksi database.
- Total harga dihitung oleh backend berdasarkan jumlah kursi dan harga tiket.
- Jangan menggunakan total harga yang dikirim pelanggan sebagai nilai final.
- Kode booking dibuat otomatis dan unik.
- Status pemesanan terdiri dari BERHASIL dan DIBATALKAN.
- Pembatalan pemesanan mengembalikan ketersediaan kursi.
- Pembayaran hanya berupa simulasi.
- Jadwal pada studio yang sama tidak boleh bertabrakan berdasarkan durasi film.
- Jadwal yang sudah lewat tidak dapat dipesan.
- Film dan jadwal yang memiliki riwayat pemesanan tidak dapat dihapus.
- Lakukan validasi seluruh input pengguna pada backend.

## 8. Alur Pemesanan

1. Pelanggan membuka halaman daftar film.
2. Sistem menampilkan film dari traversal Multilist.
3. Pelanggan memilih film.
4. Sistem menampilkan jadwal dari child node film tersebut.
5. Pelanggan memilih jadwal tayang.
6. Sistem memeriksa ketersediaan kursi.
7. Pelanggan memilih kursi.
8. Pelanggan mengisi nama.
9. Backend menghitung total harga.
10. Sistem memvalidasi dan menyimpan pemesanan.
11. Sistem menampilkan kode booking dan informasi tiket.

## 9. Routing Flask

### Pelanggan

| Method | Route | Fungsi |
| ------ | ----- | ------ |
| GET | / | Daftar film |
| GET | /film/<id> | Detail film dan jadwal |
| GET | /jadwal/<id>/kursi | Ketersediaan kursi |
| POST | /pemesanan | Membuat pemesanan |
| GET | /pemesanan/<kode> | Detail pemesanan |
| GET | /cari-pemesanan | Mencari pemesanan |

### Administrator

| Method | Route | Fungsi |
| ------ | ----- | ------ |
| GET/POST | /admin/login | Login admin |
| POST | /admin/logout | Logout admin |
| GET | /admin | Dashboard |
| GET | /admin/film | Daftar film |
| POST | /admin/film/tambah | Tambah film |
| POST | /admin/film/<id>/ubah | Ubah film |
| POST | /admin/film/<id>/hapus | Hapus film |
| POST | /admin/jadwal/tambah | Tambah jadwal |
| POST | /admin/jadwal/<id>/ubah | Ubah jadwal |
| POST | /admin/jadwal/<id>/hapus | Hapus jadwal |
| GET | /admin/pemesanan | Daftar pemesanan |
| POST | /admin/pemesanan/<id>/batal | Pembatalan |
| GET | /admin/multilist | Struktur Multilist |

Gunakan routing yang sederhana dan konsisten agar mudah diintegrasikan dengan frontend.

Tidak perlu membuat REST API terpisah.

## 10. Frontend Sementara

Frontend hanya dibuat untuk menguji fungsi backend.

Gunakan HTML standar:

- Heading.
- Tabel.
- Form.
- Input.
- Select.
- Checkbox.
- Button.
- Hyperlink.
- Pesan berhasil atau gagal.

Halaman yang diperlukan:

- Daftar film.
- Detail film dan jadwal.
- Pemilihan kursi.
- Form pemesanan.
- Detail pemesanan.
- Pencarian kode booking.
- Login admin.
- Dashboard admin.
- Pengelolaan film.
- Pengelolaan jadwal.
- Daftar pemesanan.
- Tampilan struktur Multilist.

Larangan:

- Tidak menggunakan CSS.
- Tidak menggunakan warna khusus.
- Tidak menggunakan gambar atau poster.
- Tidak menggunakan animasi.
- Tidak menggunakan Bootstrap.
- Tidak membuat desain responsif.
- Tidak membuat komponen visual yang kompleks.
- Tidak menggunakan JavaScript jika tidak diperlukan.

Gunakan template inheritance Jinja2 dengan base.html agar anggota kelompok lain mudah mengembangkan desain frontend tanpa mengubah backend.

## 11. Tampilan Struktur Multilist

Buat halaman sederhana untuk menunjukkan struktur Multilist yang sebenarnya.

Contoh keluaran:

    First
      |
    Film 1 --> Film 2 --> Film 3 --> None
      |          |          |
    Jadwal 1   Jadwal 4   Jadwal 6
      |          |          |
    Jadwal 2   Jadwal 5     None
      |          |
    Jadwal 3     None
      |
     None

Tampilkan juga:

- Jumlah parent.
- Jumlah child.
- Judul film.
- Informasi jadwal.
- Hubungan next.
- Hubungan first_child.

Data harus berasal dari hasil traversal Multilist aktual, bukan data statis.

Gunakan elemen HTML pre atau tabel sederhana.

## 12. Struktur Folder

    cinebook/
    ├── app.py
    ├── multilist.py
    ├── database.py
    ├── pemesanan.py
    ├── seed.py
    ├── requirements.txt
    ├── README.md
    ├── templates/
    │   ├── base.html
    │   ├── index.html
    │   ├── detail_film.html
    │   ├── pilih_kursi.html
    │   ├── pemesanan.html
    │   ├── cari_pemesanan.html
    │   └── admin/
    └── tests/
        ├── test_multilist.py
        └── test_pemesanan.py

### Tanggung Jawab File

- app.py: Routing Flask, autentikasi, dan request handling.
- multilist.py: Deklarasi node dan algoritma Multilist.
- database.py: Koneksi dan pengelolaan SQLite.
- pemesanan.py: Logika pemesanan dan ketersediaan kursi.
- seed.py: Membuat data awal.
- templates/: HTML sementara untuk pengujian.
- tests/: Pengujian backend.
- README.md: Panduan menjalankan aplikasi dan integrasi frontend.

Jangan membuat file atau folder tambahan yang tidak diperlukan.

## 13. Data Awal

Sediakan data awal berupa:

- 5 film fiktif.
- 2 studio.
- 10 jadwal tayang.
- 48 kursi per studio.
- 1 akun admin lokal.

Tanggal jadwal dibuat relatif terhadap tanggal eksekusi seeder agar selalu tersedia jadwal mendatang.

Seeder tidak boleh menggandakan data apabila dijalankan kembali.

## 14. Keamanan Dasar

- Gunakan parameterized query pada SQLite.
- Gunakan password hashing untuk admin.
- Gunakan session untuk autentikasi admin.
- Lindungi seluruh halaman admin.
- Gunakan perlindungan CSRF pada form yang mengubah data.
- Validasi seluruh input di backend.
- Jangan menyimpan informasi kartu kredit atau data pembayaran sebenarnya.

## 15. Pengujian Program

Lakukan pengujian terhadap:

1. Penambahan parent.
2. Penghapusan parent.
3. Penambahan child.
4. Penghapusan child.
5. Pencarian film.
6. Pencarian jadwal.
7. Traversal Multilist.
8. Pemesanan tiket berhasil.
9. Pemesanan kursi yang sudah terisi ditolak.
10. Pemilihan kursi tidak valid ditolak.
11. Perhitungan total harga benar.
12. Pembatalan mengembalikan ketersediaan kursi.
13. Data tetap tersedia setelah aplikasi dimulai ulang.
14. Konsistensi Multilist dan database.

Jalankan pengujian dengan perintah:

    python -m unittest discover -s tests

Jika terjadi kegagalan pengujian, perbaiki bagian yang bermasalah dan jalankan pengujian terkait saja.

Jalankan seluruh pengujian sekali lagi pada tahap akhir.

## 16. Kriteria Penyelesaian

Aplikasi dinyatakan selesai apabila:

- Flask berjalan tanpa error.
- Struktur Multilist benar-benar diimplementasikan.
- Semua operasi Multilist berfungsi.
- CRUD film dan jadwal berfungsi.
- Pemesanan tiket berfungsi.
- Tidak terjadi double booking.
- Pembatalan tiket berfungsi.
- Database menyimpan data secara permanen.
- HTML sederhana dapat digunakan untuk menguji fungsi backend.
- Seluruh pengujian utama berhasil.
- Backend siap diintegrasikan dengan frontend anggota kelompok lain.

## 17. Instruksi Efisiensi Token

Patuhi seluruh instruksi berikut:

1. Jadikan PRD ini sebagai satu-satunya acuan pengembangan.
2. Langsung implementasikan program tanpa membuat ulang PRD.
3. Jangan membuat implementation plan yang panjang.
4. Jangan mengulang penjelasan requirement.
5. Fokus hanya pada backend dan fungsionalitas.
6. Jangan menghabiskan token untuk desain frontend.
7. Periksa file proyek yang sudah ada sebelum membuat perubahan.
8. Jangan membaca ulang seluruh proyek setiap kali melakukan perubahan.
9. Baca hanya file yang berkaitan dengan pekerjaan.
10. Gunakan perubahan kode terarah, bukan menulis ulang seluruh file.
11. Jangan melakukan refactoring pada kode yang sudah berfungsi tanpa alasan.
12. Jangan menggunakan multi-agent jika tidak diperlukan.
13. Jangan melakukan pengujian browser atau screenshot secara berulang.
14. Utamakan pengujian backend secara otomatis.
15. Jangan mengulang perintah yang sudah berhasil tanpa alasan.
16. Jangan menampilkan seluruh kode program ke chat.
17. Tulis kode langsung ke file proyek.
18. Jangan menambahkan fitur di luar PRD.
19. Jangan membuat dokumentasi tambahan yang tidak diperlukan.
20. Berikan laporan progres secara singkat.
21. Jika terjadi error, identifikasi penyebab aktual dan perbaiki bagian terkait.
22. Jangan meminta konfirmasi untuk keputusan teknis kecil.
23. Akhiri pengerjaan ketika seluruh kriteria penyelesaian terpenuhi.

## 18. Hasil Akhir

- Source code Python Flask.
- Implementasi Multilist.
- Database SQLite.
- HTML sederhana.
- Data awal.
- Unit test.
- README singkat yang menjelaskan cara instalasi, routing, nama field form, serta integrasi frontend.

Cara menjalankan:

Pastikan Python dan semua dependensi yang diperlukan sudah terinstal secara manual. Jika ada dependensi yang belum tersedia, Antigravity memberi petunjuk instalasinya tanpa menentukan versi yang wajib digunakan.

    python seed.py
    python app.py

Akses aplikasi:

    http://127.0.0.1:5000

Mulai implementasi sekarang. Utamakan kode yang sederhana, mudah dipahami mahasiswa, benar secara algoritma, fungsional, dan hemat token.
