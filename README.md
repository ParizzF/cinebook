# CineBook — Sistem Pemesanan Tiket Bioskop (Multilist Parent-Child)

Aplikasi backend berbasis Python Flask dengan SQLite (`sqlite3`) dan struktur data **Multilist Parent-Child** (`Film -> Jadwal`) untuk Tugas Besar Mata Kuliah Struktur Data.

## Persyaratan & Instalasi

Dependensi tercantum di `requirements.txt` (cukup `Flask`). Gunakan virtual environment yang sudah tersedia atau instal Flask secara manual jika belum terpasang:

```bash
pip install -r requirements.txt
```

## Cara Menjalankan

1. Isi data awal (5 film, 2 studio x 48 kursi, 10 jadwal tayang mendatang, 1 akun admin):
   ```bash
   python seed.py
   ```
   Akun admin default:
   - Username: `admin`
   - Password: `admin123`

2. Jalankan server Flask:
   ```bash
   python app.py
   ```
   Akses aplikasi di `http://127.0.0.1:5000`.

3. Jalankan unit test:
   ```bash
   python -m unittest discover -s tests
   ```

## Daftar Route & Field Form

### Pelanggan
| Method | Route | Fungsi | Query / Form Field |
| --- | --- | --- | --- |
| GET | `/` | Daftar film (traversal Multilist) | `?q=` (opsional, cari judul/genre) |
| GET | `/film/<id_film>` | Detail film & jadwal | - |
| GET | `/jadwal/<id_jadwal>/kursi` | Denah kursi A1-F8 | - |
| POST | `/pemesanan` | Buat pemesanan | `csrf_token`, `id_jadwal`, `kursi` (checkbox multi), `nama_pelanggan` |
| GET | `/pemesanan/<kode_booking>` | Detail tiket | - |
| POST | `/pemesanan/<kode_booking>/batal` | Batalkan pemesanan | `csrf_token` |
| GET | `/cari-pemesanan` | Cari pemesanan | `?kode=` |

### Administrator
| Method | Route | Fungsi | Form Field |
| --- | --- | --- | --- |
| GET/POST | `/admin/login` | Login admin | `csrf_token`, `username`, `password` |
| POST | `/admin/logout` | Logout admin | `csrf_token` |
| GET | `/admin` | Dashboard & statistik | - |
| GET | `/admin/film` | Kelola film & jadwal | - |
| POST | `/admin/film/tambah` | Tambah film | `csrf_token`, `judul`, `genre`, `durasi`, `rating_usia`, `sinopsis` |
| POST | `/admin/film/<id>/ubah` | Ubah film | `csrf_token`, `judul`, `genre`, `durasi`, `rating_usia`, `sinopsis` |
| POST | `/admin/film/<id>/hapus` | Hapus film | `csrf_token` |
| POST | `/admin/jadwal/tambah` | Tambah jadwal | `csrf_token`, `id_film`, `id_studio`, `tanggal`, `jam_tayang`, `harga` |
| POST | `/admin/jadwal/<id>/ubah` | Ubah jadwal | `csrf_token`, `id_film`, `id_studio`, `tanggal`, `jam_tayang`, `harga` |
| POST | `/admin/jadwal/<id>/hapus` | Hapus jadwal | `csrf_token` |
| GET | `/admin/pemesanan` | Daftar semua pemesanan | - |
| POST | `/admin/pemesanan/<id>/batal` | Batalkan pemesanan | `csrf_token` |
| GET | `/admin/multilist` | Visualisasi struktur Multilist | - |

## Integrasi Frontend

- Semua template di `templates/` mewarisi `templates/base.html` dan menggunakan HTML standar tanpa CSS/JS.
- Untuk mengganti tampilan, cukup edit file HTML di `templates/` dengan mempertahankan `action`, `method`, `name` field form, serta `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">` pada setiap form POST.
- Logika struktur data berada di `multilist.py`, database di `database.py`, logika pemesanan di `pemesanan.py`, dan routing di `app.py`.
