import os
import secrets
from datetime import datetime
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from database import (
    DEFAULT_DB_PATH,
    ambil_admin_by_username,
    ambil_semua_studio,
    cek_film_punya_pemesanan,
    cek_jadwal_punya_pemesanan,
    hapus_film_db,
    hapus_jadwal_db,
    inisialisasi_database,
    muat_multilist_dari_db,
    simpan_film_db,
    simpan_jadwal_db,
    ubah_film_db,
    ubah_jadwal_db,
)
from multilist import MultilistBioskop
from pemesanan import (
    ambil_denah_kursi,
    ambil_pemesanan_by_kode,
    ambil_semua_pemesanan,
    apakah_jadwal_sudah_lewat,
    batalkan_pemesanan_by_id,
    batalkan_pemesanan_by_kode,
    buat_pemesanan,
    cek_jadwal_bentrok,
    hitung_statistik_penjualan,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "cinebook-dev-secret-key")
app.config["DB_PATH"] = os.environ.get("CINEBOOK_DB_PATH", DEFAULT_DB_PATH)

# Struktur data Multilist utama yang hidup selama aplikasi single-process berjalan
bioskop = MultilistBioskop()


def sinkronisasi_awal(db_path=None):
    """Menyiapkan database dan memuat seluruh film serta jadwal ke Multilist."""
    path = db_path or app.config["DB_PATH"]
    inisialisasi_database(path)
    muat_multilist_dari_db(bioskop, db_path=path)


def ambil_peta_studio(db_path=None):
    """Mengembalikan dictionary id_studio -> nama_studio untuk keperluan tampilan."""
    daftar = ambil_semua_studio(db_path=db_path)
    return {s["id_studio"]: s["nama_studio"] for s in daftar}, daftar


def ambil_csrf_token():
    """Membuat atau mengambil token CSRF dari session."""
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(16)
    return session["_csrf_token"]


@app.context_processor
def sisipkan_helper_template():
    return {
        "csrf_token": ambil_csrf_token,
        "admin_login": session.get("admin_username"),
    }


def validasi_csrf():
    """Memvalidasi token CSRF pada request POST yang mengubah data."""
    if app.config.get("TESTING") and not app.config.get("CHECK_CSRF_IN_TEST", False):
        return True
    token_session = session.get("_csrf_token")
    token_form = request.form.get("csrf_token")
    return bool(token_session and token_form and secrets.compare_digest(token_session, token_form))


def wajib_csrf(fungsi):
    @wraps(fungsi)
    def pembungkus(*args, **kwargs):
        if not validasi_csrf():
            abort(400, description="Token CSRF tidak valid atau kedaluwarsa.")
        return fungsi(*args, **kwargs)

    return pembungkus


def wajib_login_admin(fungsi):
    @wraps(fungsi)
    def pembungkus(*args, **kwargs):
        if "admin_id" not in session:
            flash("Silakan login sebagai administrator terlebih dahulu.")
            return redirect(url_for("admin_login"))
        return fungsi(*args, **kwargs)

    return pembungkus


def validasi_format_tanggal_jam(tanggal, jam_tayang):
    """Memastikan tanggal berformat YYYY-MM-DD dan jam berformat HH:MM."""
    try:
        datetime.strptime(f"{tanggal} {jam_tayang}", "%Y-%m-%d %H:%M")
        return True
    except ValueError:
        return False


def ambil_int_positif(nilai):
    """Mengonversi string menjadi integer positif, atau None jika tidak valid."""
    try:
        angka = int(nilai)
        if angka <= 0:
            return None
        return angka
    except (TypeError, ValueError):
        return None


# ==================== ROUTE PELANGGAN ====================

@app.route("/")
def index():
    kata_kunci = request.args.get("q", "").strip()
    if kata_kunci:
        daftar_film = bioskop.cari_film_berdasarkan_judul(kata_kunci)
    else:
        daftar_film = bioskop.tampilkan_semua()
    return render_template("index.html", daftar_film=daftar_film, kata_kunci=kata_kunci)


@app.route("/film/<int:id_film>")
def detail_film(id_film):
    node_film = bioskop.cari_film(id_film)
    if node_film is None:
        abort(404, description="Film tidak ditemukan.")

    peta_studio, _ = ambil_peta_studio(app.config["DB_PATH"])
    daftar_jadwal = bioskop.tampilkan_jadwal(id_film)
    for jadwal in daftar_jadwal:
        jadwal["nama_studio"] = peta_studio.get(jadwal["id_studio"], f"Studio {jadwal['id_studio']}")
        jadwal["sudah_lewat"] = apakah_jadwal_sudah_lewat(jadwal["tanggal"], jadwal["jam_tayang"])

    film = {
        "id_film": node_film.id_film,
        "judul": node_film.judul,
        "genre": node_film.genre,
        "durasi": node_film.durasi,
        "rating_usia": node_film.rating_usia,
        "sinopsis": node_film.sinopsis,
    }
    return render_template("detail_film.html", film=film, daftar_jadwal=daftar_jadwal)


@app.route("/jadwal/<int:id_jadwal>/kursi")
def pilih_kursi(id_jadwal):
    hasil = bioskop.cari_jadwal(id_jadwal)
    if hasil is None:
        abort(404, description="Jadwal tidak ditemukan.")

    parent_film, child_jadwal = hasil
    peta_studio, _ = ambil_peta_studio(app.config["DB_PATH"])
    sudah_lewat = apakah_jadwal_sudah_lewat(child_jadwal.tanggal, child_jadwal.jam_tayang)
    denah = ambil_denah_kursi(id_jadwal, db_path=app.config["DB_PATH"])

    return render_template(
        "pilih_kursi.html",
        film=parent_film,
        jadwal=child_jadwal,
        nama_studio=peta_studio.get(child_jadwal.id_studio, f"Studio {child_jadwal.id_studio}"),
        sudah_lewat=sudah_lewat,
        denah=denah,
    )


@app.route("/pemesanan", methods=["POST"])
@wajib_csrf
def simpan_pemesanan():
    id_jadwal = ambil_int_positif(request.form.get("id_jadwal"))
    if id_jadwal is None or bioskop.cari_jadwal(id_jadwal) is None:
        flash("Jadwal tidak valid atau tidak ditemukan.")
        return redirect(url_for("index"))

    nama_pelanggan = request.form.get("nama_pelanggan", "")
    daftar_kursi = request.form.getlist("kursi")

    berhasil, pesan, hasil = buat_pemesanan(
        id_jadwal,
        nama_pelanggan,
        daftar_kursi,
        db_path=app.config["DB_PATH"],
    )
    if not berhasil:
        flash(pesan)
        return redirect(url_for("pilih_kursi", id_jadwal=id_jadwal))

    flash("Pemesanan berhasil! Simpan kode booking Anda.")
    return redirect(url_for("detail_pemesanan", kode_booking=hasil["kode_booking"]))


@app.route("/pemesanan/<kode_booking>")
def detail_pemesanan(kode_booking):
    data = ambil_pemesanan_by_kode(kode_booking, db_path=app.config["DB_PATH"])
    if data is None:
        abort(404, description="Data pemesanan tidak ditemukan.")
    return render_template("pemesanan.html", pemesanan=data)


@app.route("/pemesanan/<kode_booking>/batal", methods=["POST"])
@wajib_csrf
def batalkan_pemesanan_pelanggan(kode_booking):
    berhasil, pesan = batalkan_pemesanan_by_kode(kode_booking, db_path=app.config["DB_PATH"])
    flash(pesan)
    return redirect(url_for("detail_pemesanan", kode_booking=kode_booking))


@app.route("/cari-pemesanan")
def cari_pemesanan():
    kode = request.args.get("kode", "").strip()
    hasil = None
    dicari = False
    if kode:
        dicari = True
        hasil = ambil_pemesanan_by_kode(kode, db_path=app.config["DB_PATH"])
    return render_template("cari_pemesanan.html", kode=kode, hasil=hasil, dicari=dicari)


# ==================== ROUTE ADMINISTRATOR ====================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if "admin_id" in session:
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        if not validasi_csrf():
            abort(400, description="Token CSRF tidak valid atau kedaluwarsa.")

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            flash("Username dan password wajib diisi.")
            return render_template("admin/login.html")

        admin = ambil_admin_by_username(username, db_path=app.config["DB_PATH"])
        if admin and check_password_hash(admin["password_hash"], password):
            session["admin_id"] = admin["id_admin"]
            session["admin_username"] = admin["username"]
            flash("Login berhasil.")
            return redirect(url_for("admin_dashboard"))

        flash("Username atau password salah.")

    return render_template("admin/login.html")


@app.route("/admin/logout", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_logout():
    session.pop("admin_id", None)
    session.pop("admin_username", None)
    flash("Anda telah logout.")
    return redirect(url_for("admin_login"))


@app.route("/admin")
@wajib_login_admin
def admin_dashboard():
    statistik = hitung_statistik_penjualan(db_path=app.config["DB_PATH"])
    return render_template(
        "admin/dashboard.html",
        jumlah_film=bioskop.hitung_film(),
        jumlah_jadwal=bioskop.hitung_jadwal(),
        statistik=statistik,
    )


@app.route("/admin/film")
@wajib_login_admin
def admin_film():
    peta_studio, daftar_studio = ambil_peta_studio(app.config["DB_PATH"])
    daftar_film = bioskop.tampilkan_semua()
    for film in daftar_film:
        for jadwal in film["jadwal"]:
            jadwal["nama_studio"] = peta_studio.get(
                jadwal["id_studio"], f"Studio {jadwal['id_studio']}"
            )
    return render_template(
        "admin/film.html",
        daftar_film=daftar_film,
        daftar_studio=daftar_studio,
    )


@app.route("/admin/film/tambah", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_tambah_film():
    judul = request.form.get("judul", "").strip()
    genre = request.form.get("genre", "").strip()
    durasi = ambil_int_positif(request.form.get("durasi"))
    rating_usia = request.form.get("rating_usia", "").strip()
    sinopsis = request.form.get("sinopsis", "").strip()

    if not judul or durasi is None:
        flash("Judul wajib diisi dan durasi harus berupa angka positif.")
        return redirect(url_for("admin_film"))

    try:
        id_film = simpan_film_db(
            judul, genre, durasi, rating_usia, sinopsis, db_path=app.config["DB_PATH"]
        )
        ok = bioskop.tambah_film(id_film, judul, genre, durasi, rating_usia, sinopsis)
        if not ok:
            muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash(f"Film '{judul}' berhasil ditambahkan.")
    except Exception as exc:
        muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash(f"Gagal menambahkan film: {exc}")

    return redirect(url_for("admin_film"))


@app.route("/admin/film/<int:id_film>/ubah", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_ubah_film(id_film):
    if bioskop.cari_film(id_film) is None:
        flash("Film tidak ditemukan.")
        return redirect(url_for("admin_film"))

    judul = request.form.get("judul", "").strip()
    genre = request.form.get("genre", "").strip()
    durasi = ambil_int_positif(request.form.get("durasi"))
    rating_usia = request.form.get("rating_usia", "").strip()
    sinopsis = request.form.get("sinopsis", "").strip()

    if not judul or durasi is None:
        flash("Judul wajib diisi dan durasi harus berupa angka positif.")
        return redirect(url_for("admin_film"))

    try:
        ubah_film_db(
            id_film, judul, genre, durasi, rating_usia, sinopsis, db_path=app.config["DB_PATH"]
        )
        bioskop.ubah_film(id_film, judul, genre, durasi, rating_usia, sinopsis)
        flash(f"Film '{judul}' berhasil diperbarui.")
    except Exception as exc:
        muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash(f"Gagal memperbarui film: {exc}")

    return redirect(url_for("admin_film"))


@app.route("/admin/film/<int:id_film>/hapus", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_hapus_film(id_film):
    if bioskop.cari_film(id_film) is None:
        flash("Film tidak ditemukan.")
        return redirect(url_for("admin_film"))

    if cek_film_punya_pemesanan(id_film, db_path=app.config["DB_PATH"]):
        flash("Film tidak dapat dihapus karena sudah memiliki riwayat pemesanan.")
        return redirect(url_for("admin_film"))

    try:
        hapus_film_db(id_film, db_path=app.config["DB_PATH"])
        bioskop.hapus_film(id_film)
        flash("Film berhasil dihapus.")
    except Exception as exc:
        muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash(f"Gagal menghapus film: {exc}")

    return redirect(url_for("admin_film"))


@app.route("/admin/jadwal/tambah", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_tambah_jadwal():
    id_film = ambil_int_positif(request.form.get("id_film"))
    id_studio = ambil_int_positif(request.form.get("id_studio"))
    tanggal = request.form.get("tanggal", "").strip()
    jam_tayang = request.form.get("jam_tayang", "").strip()
    harga = ambil_int_positif(request.form.get("harga"))

    if None in (id_film, id_studio, harga) or not validasi_format_tanggal_jam(tanggal, jam_tayang):
        flash("Input jadwal tidak valid. Pastikan semua field terisi benar.")
        return redirect(url_for("admin_film"))

    film = bioskop.cari_film(id_film)
    if film is None:
        flash("Film tidak ditemukan.")
        return redirect(url_for("admin_film"))

    peta_studio, _ = ambil_peta_studio(app.config["DB_PATH"])
    if id_studio not in peta_studio:
        flash("Studio tidak valid.")
        return redirect(url_for("admin_film"))

    bentrok, pesan_bentrok = cek_jadwal_bentrok(
        id_studio, tanggal, jam_tayang, film.durasi, db_path=app.config["DB_PATH"]
    )
    if bentrok:
        flash(pesan_bentrok)
        return redirect(url_for("admin_film"))

    try:
        id_jadwal = simpan_jadwal_db(
            id_film, id_studio, tanggal, jam_tayang, harga, db_path=app.config["DB_PATH"]
        )
        ok = bioskop.tambah_jadwal(id_film, id_jadwal, id_studio, tanggal, jam_tayang, harga)
        if not ok:
            muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash("Jadwal berhasil ditambahkan.")
    except Exception as exc:
        muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash(f"Gagal menambahkan jadwal: {exc}")

    return redirect(url_for("admin_film"))


@app.route("/admin/jadwal/<int:id_jadwal>/ubah", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_ubah_jadwal(id_jadwal):
    hasil = bioskop.cari_jadwal(id_jadwal)
    if hasil is None:
        flash("Jadwal tidak ditemukan.")
        return redirect(url_for("admin_film"))

    parent_lama, _ = hasil
    id_film_baru = ambil_int_positif(request.form.get("id_film")) or parent_lama.id_film
    id_studio = ambil_int_positif(request.form.get("id_studio"))
    tanggal = request.form.get("tanggal", "").strip()
    jam_tayang = request.form.get("jam_tayang", "").strip()
    harga = ambil_int_positif(request.form.get("harga"))

    if None in (id_studio, harga) or not validasi_format_tanggal_jam(tanggal, jam_tayang):
        flash("Input perubahan jadwal tidak valid.")
        return redirect(url_for("admin_film"))

    film_tujuan = bioskop.cari_film(id_film_baru)
    if film_tujuan is None:
        flash("Film tujuan tidak ditemukan.")
        return redirect(url_for("admin_film"))

    peta_studio, _ = ambil_peta_studio(app.config["DB_PATH"])
    if id_studio not in peta_studio:
        flash("Studio tidak valid.")
        return redirect(url_for("admin_film"))

    bentrok, pesan_bentrok = cek_jadwal_bentrok(
        id_studio,
        tanggal,
        jam_tayang,
        film_tujuan.durasi,
        id_jadwal_kecuali=id_jadwal,
        db_path=app.config["DB_PATH"],
    )
    if bentrok:
        flash(pesan_bentrok)
        return redirect(url_for("admin_film"))

    try:
        ubah_jadwal_db(
            id_jadwal,
            id_film_baru,
            id_studio,
            tanggal,
            jam_tayang,
            harga,
            db_path=app.config["DB_PATH"],
        )
        bioskop.ubah_jadwal(
            id_jadwal,
            id_studio,
            tanggal,
            jam_tayang,
            harga,
            id_film_baru=id_film_baru,
        )
        flash("Jadwal berhasil diperbarui.")
    except Exception as exc:
        muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash(f"Gagal memperbarui jadwal: {exc}")

    return redirect(url_for("admin_film"))


@app.route("/admin/jadwal/<int:id_jadwal>/hapus", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_hapus_jadwal(id_jadwal):
    if bioskop.cari_jadwal(id_jadwal) is None:
        flash("Jadwal tidak ditemukan.")
        return redirect(url_for("admin_film"))

    if cek_jadwal_punya_pemesanan(id_jadwal, db_path=app.config["DB_PATH"]):
        flash("Jadwal tidak dapat dihapus karena sudah memiliki riwayat pemesanan.")
        return redirect(url_for("admin_film"))

    try:
        hapus_jadwal_db(id_jadwal, db_path=app.config["DB_PATH"])
        bioskop.hapus_jadwal(id_jadwal)
        flash("Jadwal berhasil dihapus.")
    except Exception as exc:
        muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash(f"Gagal menghapus jadwal: {exc}")

    return redirect(url_for("admin_film"))


@app.route("/admin/pemesanan")
@wajib_login_admin
def admin_pemesanan():
    daftar_pemesanan = ambil_semua_pemesanan(db_path=app.config["DB_PATH"])
    return render_template("admin/pemesanan.html", daftar_pemesanan=daftar_pemesanan)


@app.route("/admin/pemesanan/<int:id_pemesanan>/batal", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_batal_pemesanan(id_pemesanan):
    berhasil, pesan = batalkan_pemesanan_by_id(id_pemesanan, db_path=app.config["DB_PATH"])
    flash(pesan)
    return redirect(url_for("admin_pemesanan"))


@app.route("/admin/multilist")
@wajib_login_admin
def admin_multilist():
    diagram = bioskop.buat_diagram_teks()
    daftar_film = bioskop.tampilkan_semua()
    return render_template(
        "admin/multilist.html",
        diagram=diagram,
        daftar_film=daftar_film,
        jumlah_film=bioskop.hitung_film(),
        jumlah_jadwal=bioskop.hitung_jadwal(),
    )


sinkronisasi_awal()

if __name__ == "__main__":
    app.run(debug=True)
