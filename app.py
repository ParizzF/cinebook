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
from werkzeug.security import check_password_hash, generate_password_hash

from database import (
    DEFAULT_DB_PATH,
    TIPE_STUDIO_VALID,
    ambil_admin_by_username,
    ambil_biaya_layanan_per_tiket,
    ambil_customer_by_email,
    ambil_customer_by_id,
    ambil_semua_customer,
    ambil_semua_hari_libur,
    ambil_semua_studio,
    ambil_semua_tarif,
    ambil_tarif_untuk_jadwal,
    cek_film_punya_pemesanan,
    cek_jadwal_punya_pemesanan,
    hapus_film_db,
    hapus_hari_libur_db,
    hapus_jadwal_db,
    inisialisasi_database,
    muat_multilist_dari_db,
    simpan_customer_db,
    simpan_film_db,
    simpan_jadwal_db,
    tambah_hari_libur_db,
    ubah_biaya_layanan_per_tiket,
    ubah_film_db,
    ubah_jadwal_db,
    ubah_password_customer_db,
    ubah_profil_customer_db,
    ubah_tarif_db,
    ubah_tipe_studio_db,
)
from multilist import MultilistBioskop
from pemesanan import (
    METODE_PEMBAYARAN_VALID,
    STATUS_PEMESANAN_VALID,
    ambil_denah_kursi,
    ambil_kursi_terpesan,
    ambil_pemesanan_by_customer,
    ambil_pemesanan_by_id,
    ambil_pemesanan_by_kode,
    ambil_pemesanan_paginasi,
    ambil_ringkasan_penjualan_per_film,
    ambil_semua_pemesanan,
    apakah_jadwal_sudah_lewat,
    batalkan_pemesanan_by_id,
    batalkan_pemesanan_by_kode,
    buat_pemesanan,
    cek_jadwal_bentrok,
    hitung_rincian_harga,
    hitung_statistik_penjualan,
    proses_pembayaran_simulasi,
    validasi_daftar_kursi,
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
    """Mengembalikan dictionary id_studio -> nama_studio (dengan tipe) dan daftar studio."""
    daftar = ambil_semua_studio(db_path=db_path)
    peta = {s["id_studio"]: f"{s['nama_studio']} ({s['tipe_studio']})" for s in daftar}
    return peta, daftar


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
        "customer_login": (
            {
                "id_customer": session.get("customer_id"),
                "nama_lengkap": session.get("customer_nama"),
                "email": session.get("customer_email"),
            }
            if session.get("customer_id")
            else None
        ),
    }


def url_aman_lokal(target):
    """Memastikan redirect next hanya menuju path internal aplikasi."""
    if not target:
        return None
    if target.startswith("/") and not target.startswith("//"):
        return target
    return None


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
        if "admin_id" not in session or session.get("role") != "admin":
            flash("Silakan login sebagai administrator terlebih dahulu.")
            return redirect(url_for("admin_login"))
        return fungsi(*args, **kwargs)

    return pembungkus


def wajib_login_customer(fungsi):
    @wraps(fungsi)
    def pembungkus(*args, **kwargs):
        if "customer_id" not in session or session.get("role") != "customer":
            flash("Silakan login sebagai pelanggan terlebih dahulu.")
            return redirect(url_for("customer_login", next=request.full_path.rstrip("?")))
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


# ==================== ROUTE AUTENTIKASI & PROFIL CUSTOMER ====================

@app.route("/registrasi", methods=["GET", "POST"])
def customer_registrasi():
    if "customer_id" in session and session.get("role") == "customer":
        return redirect(url_for("index"))

    if request.method == "POST":
        if not validasi_csrf():
            abort(400, description="Token CSRF tidak valid atau kedaluwarsa.")

        nama_lengkap = request.form.get("nama_lengkap", "").strip()
        email = request.form.get("email", "").strip().lower()
        nomor_hp = request.form.get("nomor_hp", "").strip()
        password = request.form.get("password", "")
        konfirmasi = request.form.get("konfirmasi_password", "")

        if not nama_lengkap or not email or not nomor_hp or not password or not konfirmasi:
            flash("Seluruh field registrasi wajib diisi.")
            return render_template("registrasi.html")

        if "@" not in email or "." not in email:
            flash("Format email tidak valid.")
            return render_template("registrasi.html")

        if len(password) < 6:
            flash("Password minimal 6 karakter.")
            return render_template("registrasi.html")

        if password != konfirmasi:
            flash("Password dan konfirmasi password tidak cocok.")
            return render_template("registrasi.html")

        if ambil_customer_by_email(email, db_path=app.config["DB_PATH"]) is not None:
            flash("Email sudah terdaftar. Silakan gunakan email lain atau login.")
            return render_template("registrasi.html")

        password_hash = generate_password_hash(password)
        waktu_daftar = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            simpan_customer_db(
                nama_lengkap,
                email,
                nomor_hp,
                password_hash,
                waktu_daftar,
                db_path=app.config["DB_PATH"],
            )
            flash("Registrasi berhasil! Silakan login dengan akun Anda.")
            return redirect(url_for("customer_login"))
        except Exception as exc:
            flash(f"Registrasi gagal: {exc}")

    return render_template("registrasi.html")


@app.route("/login", methods=["GET", "POST"])
def customer_login():
    if "customer_id" in session and session.get("role") == "customer":
        return redirect(url_for("index"))

    next_url = url_aman_lokal(request.args.get("next") or request.form.get("next"))

    if request.method == "POST":
        if not validasi_csrf():
            abort(400, description="Token CSRF tidak valid atau kedaluwarsa.")

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not email or not password:
            flash("Email dan password wajib diisi.")
            return render_template("login.html", next_url=next_url)

        customer = ambil_customer_by_email(email, db_path=app.config["DB_PATH"])
        if customer and check_password_hash(customer["password_hash"], password):
            # Pisahkan role customer dari session admin jika ada
            session.pop("admin_id", None)
            session.pop("admin_username", None)
            session["role"] = "customer"
            session["customer_id"] = customer["id_customer"]
            session["customer_nama"] = customer["nama_lengkap"]
            session["customer_email"] = customer["email"]
            flash(f"Selamat datang, {customer['nama_lengkap']}!")
            return redirect(next_url or url_for("index"))

        flash("Email atau password salah.")

    return render_template("login.html", next_url=next_url)


@app.route("/logout", methods=["POST"])
@wajib_login_customer
@wajib_csrf
def customer_logout():
    session.pop("customer_id", None)
    session.pop("customer_nama", None)
    session.pop("customer_email", None)
    if session.get("role") == "customer":
        session.pop("role", None)
    flash("Anda telah logout.")
    return redirect(url_for("index"))


@app.route("/profil")
@wajib_login_customer
def customer_profil():
    customer = ambil_customer_by_id(session["customer_id"], db_path=app.config["DB_PATH"])
    if customer is None:
        session.clear()
        flash("Akun tidak ditemukan. Silakan login kembali.")
        return redirect(url_for("customer_login"))
    return render_template("profil.html", customer=customer)


@app.route("/profil/ubah", methods=["POST"])
@wajib_login_customer
@wajib_csrf
def customer_ubah_profil():
    nama_lengkap = request.form.get("nama_lengkap", "").strip()
    nomor_hp = request.form.get("nomor_hp", "").strip()
    if not nama_lengkap or not nomor_hp:
        flash("Nama lengkap dan nomor HP wajib diisi.")
        return redirect(url_for("customer_profil"))

    ubah_profil_customer_db(
        session["customer_id"],
        nama_lengkap,
        nomor_hp,
        db_path=app.config["DB_PATH"],
    )
    session["customer_nama"] = nama_lengkap
    flash("Profil berhasil diperbarui.")
    return redirect(url_for("customer_profil"))


@app.route("/profil/password", methods=["POST"])
@wajib_login_customer
@wajib_csrf
def customer_ubah_password():
    password_lama = request.form.get("password_lama", "")
    password_baru = request.form.get("password_baru", "")
    konfirmasi = request.form.get("konfirmasi_password", "")

    if not password_lama or not password_baru or not konfirmasi:
        flash("Seluruh field ubah password wajib diisi.")
        return redirect(url_for("customer_profil"))

    if len(password_baru) < 6:
        flash("Password baru minimal 6 karakter.")
        return redirect(url_for("customer_profil"))

    if password_baru != konfirmasi:
        flash("Password baru dan konfirmasi tidak cocok.")
        return redirect(url_for("customer_profil"))

    customer = ambil_customer_by_id(session["customer_id"], db_path=app.config["DB_PATH"])
    if customer is None or not check_password_hash(customer["password_hash"], password_lama):
        flash("Password lama tidak sesuai.")
        return redirect(url_for("customer_profil"))

    ubah_password_customer_db(
        session["customer_id"],
        generate_password_hash(password_baru),
        db_path=app.config["DB_PATH"],
    )
    flash("Password berhasil diperbarui.")
    return redirect(url_for("customer_profil"))


@app.route("/riwayat-pemesanan")
@wajib_login_customer
def riwayat_pemesanan():
    kata_kunci = request.args.get("q", "").strip().lower()
    status_filter = request.args.get("status", "").strip()
    daftar = ambil_pemesanan_by_customer(session["customer_id"], db_path=app.config["DB_PATH"])
    if kata_kunci:
        daftar = [
            p for p in daftar
            if kata_kunci in p["kode_booking"].lower() or kata_kunci in p["judul_film"].lower()
        ]
    if status_filter in STATUS_PEMESANAN_VALID:
        daftar = [p for p in daftar if p["status"] == status_filter]
    return render_template(
        "riwayat_pemesanan.html",
        daftar_pemesanan=daftar,
        kata_kunci=request.args.get("q", "").strip(),
        status_filter=status_filter,
        status_list=STATUS_PEMESANAN_VALID,
    )


# ==================== ROUTE PELANGGAN (FILM & PEMESANAN) ====================

def _ambil_daftar_genre(semua_film):
    genres = sorted({(f["genre"] or "").strip() for f in semua_film if (f["genre"] or "").strip()})
    return genres


def _hitung_harga_mulai_film(film):
    harga_mendatang = [
        j["harga"]
        for j in film["jadwal"]
        if not apakah_jadwal_sudah_lewat(j["tanggal"], j["jam_tayang"])
    ]
    return min(harga_mendatang) if harga_mendatang else None


@app.route("/")
def index():
    kata_kunci = request.args.get("q", "").strip()
    genre_filter = request.args.get("genre", "").strip()
    semua_film = bioskop.tampilkan_semua()
    daftar_genre = _ambil_daftar_genre(semua_film)

    for film in semua_film:
        film["harga_mulai"] = _hitung_harga_mulai_film(film)

    film_unggulan = next((f for f in semua_film if f["harga_mulai"] is not None), semua_film[0] if semua_film else None)

    if kata_kunci:
        daftar_film = bioskop.cari_film_berdasarkan_judul(kata_kunci)
        for film in daftar_film:
            film["harga_mulai"] = _hitung_harga_mulai_film(film)
    else:
        daftar_film = semua_film

    if genre_filter:
        daftar_film = [f for f in daftar_film if (f["genre"] or "").lower() == genre_filter.lower()]

    return render_template(
        "index.html",
        daftar_film=daftar_film,
        kata_kunci=kata_kunci,
        genre_filter=genre_filter,
        daftar_genre=daftar_genre,
        film_unggulan=film_unggulan,
    )


@app.route("/film/<int:id_film>")
def detail_film(id_film):
    node_film = bioskop.cari_film(id_film)
    if node_film is None:
        abort(404, description="Film tidak ditemukan.")

    peta_studio, _ = ambil_peta_studio(app.config["DB_PATH"])
    daftar_jadwal = bioskop.tampilkan_jadwal(id_film)
    daftar_tanggal = []
    for jadwal in daftar_jadwal:
        jadwal["nama_studio"] = peta_studio.get(jadwal["id_studio"], f"Studio {jadwal['id_studio']}")
        jadwal["sudah_lewat"] = apakah_jadwal_sudah_lewat(jadwal["tanggal"], jadwal["jam_tayang"])
        if jadwal["tanggal"] not in daftar_tanggal:
            daftar_tanggal.append(jadwal["tanggal"])

    daftar_tanggal.sort()
    tanggal_dipilih = request.args.get("tanggal", "").strip()
    if tanggal_dipilih and tanggal_dipilih in daftar_tanggal:
        jadwal_tampil = [j for j in daftar_jadwal if j["tanggal"] == tanggal_dipilih]
    else:
        tanggal_dipilih = ""
        jadwal_tampil = daftar_jadwal

    film = {
        "id_film": node_film.id_film,
        "judul": node_film.judul,
        "genre": node_film.genre,
        "durasi": node_film.durasi,
        "rating_usia": node_film.rating_usia,
        "sinopsis": node_film.sinopsis,
    }
    return render_template(
        "detail_film.html",
        film=film,
        daftar_jadwal=jadwal_tampil,
        daftar_tanggal=daftar_tanggal,
        tanggal_dipilih=tanggal_dipilih,
    )


@app.route("/jadwal/<int:id_jadwal>/kursi")
def pilih_kursi(id_jadwal):
    hasil = bioskop.cari_jadwal(id_jadwal)
    if hasil is None:
        abort(404, description="Jadwal tidak ditemukan.")

    parent_film, child_jadwal = hasil
    peta_studio, _ = ambil_peta_studio(app.config["DB_PATH"])
    sudah_lewat = apakah_jadwal_sudah_lewat(child_jadwal.tanggal, child_jadwal.jam_tayang)
    denah = ambil_denah_kursi(id_jadwal, db_path=app.config["DB_PATH"])

    customer = None
    if session.get("role") == "customer" and session.get("customer_id"):
        customer = ambil_customer_by_id(session["customer_id"], db_path=app.config["DB_PATH"])

    biaya_layanan_per_tiket = ambil_biaya_layanan_per_tiket(db_path=app.config["DB_PATH"])

    return render_template(
        "pilih_kursi.html",
        film=parent_film,
        jadwal=child_jadwal,
        nama_studio=peta_studio.get(child_jadwal.id_studio, f"Studio {child_jadwal.id_studio}"),
        sudah_lewat=sudah_lewat,
        denah=denah,
        customer=customer,
        biaya_layanan_per_tiket=biaya_layanan_per_tiket,
    )


@app.route("/pemesanan/konfirmasi", methods=["POST"])
@wajib_login_customer
@wajib_csrf
def konfirmasi_pemesanan():
    id_jadwal = ambil_int_positif(request.form.get("id_jadwal"))
    hasil_jadwal = bioskop.cari_jadwal(id_jadwal) if id_jadwal else None
    if hasil_jadwal is None:
        flash("Jadwal tidak valid atau tidak ditemukan.")
        return redirect(url_for("index"))

    parent_film, child_jadwal = hasil_jadwal
    if apakah_jadwal_sudah_lewat(child_jadwal.tanggal, child_jadwal.jam_tayang):
        flash("Jadwal sudah lewat dan tidak dapat dipesan.")
        return redirect(url_for("pilih_kursi", id_jadwal=id_jadwal))

    daftar_kursi = request.form.getlist("kursi")
    valid, pesan, kursi_valid = validasi_daftar_kursi(daftar_kursi)
    if not valid:
        flash(pesan)
        return redirect(url_for("pilih_kursi", id_jadwal=id_jadwal))

    customer = ambil_customer_by_id(session["customer_id"], db_path=app.config["DB_PATH"])
    if customer is None:
        session.clear()
        flash("Akun tidak ditemukan. Silakan login kembali.")
        return redirect(url_for("customer_login"))

    peta_studio, _ = ambil_peta_studio(app.config["DB_PATH"])
    rincian = hitung_rincian_harga(
        len(kursi_valid), child_jadwal.harga, db_path=app.config["DB_PATH"]
    )

    return render_template(
        "konfirmasi_pemesanan.html",
        film=parent_film,
        jadwal=child_jadwal,
        nama_studio=peta_studio.get(child_jadwal.id_studio, f"Studio {child_jadwal.id_studio}"),
        customer=customer,
        kursi=kursi_valid,
        rincian=rincian,
        total_harga=rincian["total_harga"],
        metode_pembayaran_list=METODE_PEMBAYARAN_VALID,
    )


@app.route("/pemesanan", methods=["POST"])
@wajib_login_customer
@wajib_csrf
def simpan_pemesanan():
    id_jadwal = ambil_int_positif(request.form.get("id_jadwal"))
    if id_jadwal is None or bioskop.cari_jadwal(id_jadwal) is None:
        flash("Jadwal tidak valid atau tidak ditemukan.")
        return redirect(url_for("index"))

    # Identitas customer selalu diambil dari session terautentikasi, bukan input bebas
    id_customer = session["customer_id"]
    daftar_kursi = request.form.getlist("kursi")
    metode_pembayaran = request.form.get("metode_pembayaran", "").strip() or None

    berhasil, pesan, hasil = buat_pemesanan(
        id_jadwal,
        id_customer,
        daftar_kursi,
        db_path=app.config["DB_PATH"],
        metode_pembayaran=metode_pembayaran,
    )
    if not berhasil:
        flash(pesan)
        return redirect(url_for("pilih_kursi", id_jadwal=id_jadwal))

    flash(pesan)
    return redirect(url_for("detail_pemesanan", kode_booking=hasil["kode_booking"]))


@app.route("/pemesanan/<kode_booking>/bayar", methods=["POST"])
@wajib_login_customer
@wajib_csrf
def bayar_pemesanan(kode_booking):
    metode_pembayaran = request.form.get("metode_pembayaran", "").strip()
    berhasil, pesan, _ = proses_pembayaran_simulasi(
        kode_booking,
        session["customer_id"],
        metode_pembayaran,
        db_path=app.config["DB_PATH"],
    )
    flash(pesan)
    if not berhasil and "izin" in pesan:
        abort(403, description=pesan)
    return redirect(url_for("detail_pemesanan", kode_booking=kode_booking))


@app.route("/pemesanan/<kode_booking>")
def detail_pemesanan(kode_booking):
    adalah_admin = "admin_id" in session and session.get("role") == "admin"
    adalah_customer = "customer_id" in session and session.get("role") == "customer"
    if not adalah_admin and not adalah_customer:
        flash("Silakan login untuk melihat detail pemesanan.")
        return redirect(url_for("customer_login", next=request.path))

    data = ambil_pemesanan_by_kode(kode_booking, db_path=app.config["DB_PATH"])
    if data is None:
        abort(404, description="Data pemesanan tidak ditemukan.")

    if not adalah_admin and data.get("id_customer") != session.get("customer_id"):
        abort(403, description="Anda tidak memiliki akses ke pemesanan ini.")

    return render_template(
        "pemesanan.html",
        pemesanan=data,
        metode_pembayaran_list=METODE_PEMBAYARAN_VALID,
    )


@app.route("/pemesanan/<kode_booking>/batal", methods=["POST"])
@wajib_csrf
def batalkan_pemesanan_pelanggan(kode_booking):
    adalah_admin = "admin_id" in session and session.get("role") == "admin"
    adalah_customer = "customer_id" in session and session.get("role") == "customer"
    if not adalah_admin and not adalah_customer:
        flash("Silakan login untuk membatalkan pemesanan.")
        return redirect(url_for("customer_login"))

    id_customer = None if adalah_admin else session.get("customer_id")
    berhasil, pesan = batalkan_pemesanan_by_kode(
        kode_booking,
        id_customer=id_customer,
        db_path=app.config["DB_PATH"],
    )
    flash(pesan)
    if not berhasil and "izin" in pesan:
        abort(403, description=pesan)
    return redirect(url_for("detail_pemesanan", kode_booking=kode_booking))


@app.route("/cari-pemesanan")
def cari_pemesanan():
    adalah_admin = "admin_id" in session and session.get("role") == "admin"
    adalah_customer = "customer_id" in session and session.get("role") == "customer"
    if not adalah_admin and not adalah_customer:
        flash("Silakan login untuk mencari data pemesanan Anda.")
        return redirect(url_for("customer_login", next=request.full_path.rstrip("?")))

    kode = request.args.get("kode", "").strip()
    hasil = None
    dicari = False
    if kode:
        dicari = True
        data = ambil_pemesanan_by_kode(kode, db_path=app.config["DB_PATH"])
        if data is not None and (adalah_admin or data.get("id_customer") == session.get("customer_id")):
            hasil = data
    return render_template("cari_pemesanan.html", kode=kode, hasil=hasil, dicari=dicari)


# ==================== ROUTE ADMINISTRATOR ====================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if "admin_id" in session and session.get("role") == "admin":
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
            # Pisahkan role admin dari session customer jika ada
            session.pop("customer_id", None)
            session.pop("customer_nama", None)
            session.pop("customer_email", None)
            session["role"] = "admin"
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
    if session.get("role") == "admin":
        session.pop("role", None)
    flash("Anda telah logout.")
    return redirect(url_for("admin_login"))


def _ambil_param_pagination():
    try:
        halaman = max(1, int(request.args.get("page", 1)))
    except ValueError:
        halaman = 1
    try:
        per_halaman = int(request.args.get("per_page", 10))
    except ValueError:
        per_halaman = 10
    if per_halaman not in (10, 25, 50):
        per_halaman = 10
    return halaman, per_halaman


def _potong_pagination(items, halaman, per_halaman):
    total = len(items)
    total_halaman = max(1, (total + per_halaman - 1) // per_halaman)
    if halaman > total_halaman:
        halaman = total_halaman
    mulai = (halaman - 1) * per_halaman
    return items[mulai : mulai + per_halaman], total, halaman, total_halaman


@app.route("/admin")
@wajib_login_admin
def admin_dashboard():
    statistik = hitung_statistik_penjualan(db_path=app.config["DB_PATH"])
    jumlah_customer = len(ambil_semua_customer(db_path=app.config["DB_PATH"]))
    semua_film = bioskop.tampilkan_semua()
    film_tayang = sum(
        1 for f in semua_film
        if any(not apakah_jadwal_sudah_lewat(j["tanggal"], j["jam_tayang"]) for j in f["jadwal"])
    )
    jadwal_aktif = sum(
        1 for f in semua_film
        for j in f["jadwal"]
        if not apakah_jadwal_sudah_lewat(j["tanggal"], j["jam_tayang"])
    )
    transaksi_terbaru, _ = ambil_pemesanan_paginasi(
        halaman=1, per_halaman=5, db_path=app.config["DB_PATH"]
    )
    grafik_film = ambil_ringkasan_penjualan_per_film(db_path=app.config["DB_PATH"])
    maks_pendapatan = max((g["pendapatan"] for g in grafik_film), default=0)
    return render_template(
        "admin/dashboard.html",
        jumlah_film=bioskop.hitung_film(),
        film_tayang=film_tayang,
        jumlah_jadwal=bioskop.hitung_jadwal(),
        jadwal_aktif=jadwal_aktif,
        jumlah_customer=jumlah_customer,
        statistik=statistik,
        transaksi_terbaru=transaksi_terbaru,
        grafik_film=grafik_film,
        maks_pendapatan=maks_pendapatan,
    )


@app.route("/admin/studio")
@wajib_login_admin
def admin_studio():
    daftar_studio = ambil_semua_studio(db_path=app.config["DB_PATH"])
    return render_template(
        "admin/studio.html",
        daftar_studio=daftar_studio,
        tipe_studio_valid=TIPE_STUDIO_VALID,
    )


@app.route("/admin/hari-libur")
@wajib_login_admin
def admin_hari_libur():
    daftar_libur = ambil_semua_hari_libur(db_path=app.config["DB_PATH"])
    return render_template("admin/hari_libur.html", daftar_libur=daftar_libur)


@app.route("/admin/pelanggan")
@wajib_login_admin
def admin_pelanggan():
    daftar_customer = ambil_semua_customer(db_path=app.config["DB_PATH"])
    return render_template("admin/pelanggan.html", daftar_customer=daftar_customer)


@app.route("/admin/tarif")
@wajib_login_admin
def admin_tarif():
    daftar_tarif = ambil_semua_tarif(db_path=app.config["DB_PATH"])
    daftar_studio = ambil_semua_studio(db_path=app.config["DB_PATH"])
    daftar_libur = ambil_semua_hari_libur(db_path=app.config["DB_PATH"])
    biaya_layanan = ambil_biaya_layanan_per_tiket(db_path=app.config["DB_PATH"])
    return render_template(
        "admin/tarif.html",
        daftar_tarif=daftar_tarif,
        daftar_studio=daftar_studio,
        daftar_libur=daftar_libur,
        biaya_layanan=biaya_layanan,
        tipe_studio_valid=TIPE_STUDIO_VALID,
    )


@app.route("/admin/tarif/<int:id_tarif>/ubah", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_ubah_tarif(id_tarif):
    harga = ambil_int_positif(request.form.get("harga"))
    if harga is None:
        flash("Harga tarif harus berupa angka positif.")
        return redirect(url_for("admin_tarif"))

    if ubah_tarif_db(id_tarif, harga, db_path=app.config["DB_PATH"]):
        flash("Tarif tiket berhasil diperbarui. Perubahan berlaku untuk jadwal baru.")
    else:
        flash("Aturan tarif tidak ditemukan.")
    return redirect(url_for("admin_tarif"))


@app.route("/admin/studio/<int:id_studio>/tipe", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_ubah_tipe_studio(id_studio):
    tipe_studio = request.form.get("tipe_studio", "").strip()
    if tipe_studio not in TIPE_STUDIO_VALID:
        flash("Tipe studio tidak valid.")
        return redirect(url_for("admin_tarif"))

    if ubah_tipe_studio_db(id_studio, tipe_studio, db_path=app.config["DB_PATH"]):
        flash("Tipe studio berhasil diperbarui.")
    else:
        flash("Studio tidak ditemukan.")
    return redirect(url_for("admin_studio"))


@app.route("/admin/hari-libur/tambah", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_tambah_hari_libur():
    tanggal = request.form.get("tanggal", "").strip()
    keterangan = request.form.get("keterangan", "").strip()
    if not keterangan or not validasi_format_tanggal_jam(tanggal, "00:00"):
        flash("Tanggal (YYYY-MM-DD) dan keterangan hari libur wajib diisi.")
        return redirect(url_for("admin_hari_libur"))

    try:
        tambah_hari_libur_db(tanggal, keterangan, db_path=app.config["DB_PATH"])
        flash(f"Hari libur '{keterangan}' ({tanggal}) berhasil ditambahkan.")
    except Exception:
        flash(f"Tanggal {tanggal} sudah terdaftar sebagai hari libur.")
    return redirect(url_for("admin_hari_libur"))


@app.route("/admin/hari-libur/<int:id_libur>/hapus", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_hapus_hari_libur(id_libur):
    if hapus_hari_libur_db(id_libur, db_path=app.config["DB_PATH"]):
        flash("Hari libur berhasil dihapus.")
    else:
        flash("Data hari libur tidak ditemukan.")
    return redirect(url_for("admin_hari_libur"))


@app.route("/admin/biaya-layanan/ubah", methods=["POST"])
@wajib_login_admin
@wajib_csrf
def admin_ubah_biaya_layanan():
    try:
        nominal = int(request.form.get("biaya_layanan_per_tiket", ""))
        if nominal < 0:
            raise ValueError
    except ValueError:
        flash("Biaya layanan harus berupa angka 0 atau lebih.")
        return redirect(url_for("admin_tarif"))

    ubah_biaya_layanan_per_tiket(nominal, db_path=app.config["DB_PATH"])
    flash(f"Biaya layanan per tiket berhasil diubah menjadi Rp {nominal}.")
    return redirect(url_for("admin_tarif"))


@app.route("/admin/film")
@wajib_login_admin
def admin_film():
    q = request.args.get("q", "").strip()
    genre = request.args.get("genre", "").strip()
    sort = request.args.get("sort", "terbaru").strip()
    halaman, per_halaman = _ambil_param_pagination()

    semua_film = bioskop.tampilkan_semua()
    daftar_genre = _ambil_daftar_genre(semua_film)

    data = semua_film
    if q:
        q_low = q.lower()
        data = [f for f in data if q_low in f["judul"].lower() or q_low in (f["genre"] or "").lower()]
    if genre:
        data = [f for f in data if (f["genre"] or "").lower() == genre.lower()]

    if sort == "judul_asc":
        data = sorted(data, key=lambda f: f["judul"].lower())
    elif sort == "judul_desc":
        data = sorted(data, key=lambda f: f["judul"].lower(), reverse=True)
    elif sort == "durasi_desc":
        data = sorted(data, key=lambda f: f["durasi"] or 0, reverse=True)
    elif sort == "jadwal_desc":
        data = sorted(data, key=lambda f: f["jumlah_jadwal"], reverse=True)
    else:
        data = sorted(data, key=lambda f: f["id_film"], reverse=True)

    film_halaman, total, halaman, total_halaman = _potong_pagination(data, halaman, per_halaman)

    return render_template(
        "admin/film/daftar.html",
        daftar_film=film_halaman,
        daftar_genre=daftar_genre,
        q=q,
        genre=genre,
        sort=sort,
        page=halaman,
        per_page=per_halaman,
        total=total,
        total_pages=total_halaman,
    )


@app.route("/admin/film/tambah", methods=["GET"])
@wajib_login_admin
def admin_form_tambah_film():
    return render_template("admin/film/tambah.html")


@app.route("/admin/film/<int:id_film>", methods=["GET"])
@wajib_login_admin
def admin_detail_film(id_film):
    node_film = bioskop.cari_film(id_film)
    if node_film is None:
        abort(404, description="Film tidak ditemukan.")
    peta_studio, _ = ambil_peta_studio(app.config["DB_PATH"])
    daftar_jadwal = bioskop.tampilkan_jadwal(id_film)
    for j in daftar_jadwal:
        j["nama_studio"] = peta_studio.get(j["id_studio"], f"Studio {j['id_studio']}")
        j["terisi"] = len(ambil_kursi_terpesan(j["id_jadwal"], db_path=app.config["DB_PATH"]))
    return render_template("admin/film/detail.html", film=node_film, daftar_jadwal=daftar_jadwal)


@app.route("/admin/film/<int:id_film>/ubah", methods=["GET"])
@wajib_login_admin
def admin_form_ubah_film(id_film):
    node_film = bioskop.cari_film(id_film)
    if node_film is None:
        abort(404, description="Film tidak ditemukan.")
    return render_template("admin/film/ubah.html", film=node_film)


@app.route("/admin/jadwal")
@wajib_login_admin
def admin_jadwal():
    q = request.args.get("q", "").strip()
    id_film_filter = ambil_int_positif(request.args.get("id_film"))
    id_studio_filter = ambil_int_positif(request.args.get("id_studio"))
    tanggal_filter = request.args.get("tanggal", "").strip()
    halaman, per_halaman = _ambil_param_pagination()

    peta_studio, daftar_studio = ambil_peta_studio(app.config["DB_PATH"])
    semua_film = bioskop.tampilkan_semua()

    semua_jadwal = []
    for film in semua_film:
        for j in film["jadwal"]:
            semua_jadwal.append({
                "id_jadwal": j["id_jadwal"],
                "id_film": film["id_film"],
                "judul_film": film["judul"],
                "id_studio": j["id_studio"],
                "nama_studio": peta_studio.get(j["id_studio"], f"Studio {j['id_studio']}"),
                "tanggal": j["tanggal"],
                "jam_tayang": j["jam_tayang"],
                "harga": j["harga"],
                "sudah_lewat": apakah_jadwal_sudah_lewat(j["tanggal"], j["jam_tayang"]),
            })

    data = semua_jadwal
    if q:
        q_low = q.lower()
        data = [j for j in data if q_low in j["judul_film"].lower()]
    if id_film_filter:
        data = [j for j in data if j["id_film"] == id_film_filter]
    if id_studio_filter:
        data = [j for j in data if j["id_studio"] == id_studio_filter]
    if tanggal_filter:
        data = [j for j in data if j["tanggal"] == tanggal_filter]

    data = sorted(data, key=lambda j: (j["tanggal"], j["jam_tayang"], j["id_jadwal"]), reverse=True)
    jadwal_halaman, total, halaman, total_halaman = _potong_pagination(data, halaman, per_halaman)

    # Hitung ketersediaan kursi hanya untuk jadwal di halaman aktif
    for j in jadwal_halaman:
        terisi = len(ambil_kursi_terpesan(j["id_jadwal"], db_path=app.config["DB_PATH"]))
        j["kursi_terisi"] = terisi
        j["kursi_tersedia"] = max(0, 48 - terisi)

    return render_template(
        "admin/jadwal/daftar.html",
        daftar_jadwal=jadwal_halaman,
        daftar_film=semua_film,
        daftar_studio=daftar_studio,
        q=q,
        id_film_filter=id_film_filter,
        id_studio_filter=id_studio_filter,
        tanggal_filter=tanggal_filter,
        page=halaman,
        per_page=per_halaman,
        total=total,
        total_pages=total_halaman,
    )


@app.route("/admin/jadwal/tambah", methods=["GET"])
@wajib_login_admin
def admin_form_tambah_jadwal():
    _, daftar_studio = ambil_peta_studio(app.config["DB_PATH"])
    daftar_film = bioskop.tampilkan_semua()
    return render_template(
        "admin/jadwal/tambah.html",
        daftar_film=daftar_film,
        daftar_studio=daftar_studio,
    )


@app.route("/admin/jadwal/<int:id_jadwal>/ubah", methods=["GET"])
@wajib_login_admin
def admin_form_ubah_jadwal(id_jadwal):
    hasil = bioskop.cari_jadwal(id_jadwal)
    if hasil is None:
        abort(404, description="Jadwal tidak ditemukan.")
    parent_film, child_jadwal = hasil
    _, daftar_studio = ambil_peta_studio(app.config["DB_PATH"])
    daftar_film = bioskop.tampilkan_semua()
    return render_template(
        "admin/jadwal/ubah.html",
        film_lama=parent_film,
        jadwal=child_jadwal,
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

    if None in (id_film, id_studio) or not validasi_format_tanggal_jam(tanggal, jam_tayang):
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

    # Harga tiket ditentukan otomatis berdasarkan tipe studio dan kategori hari/hari libur
    harga, tipe_studio, _ = ambil_tarif_untuk_jadwal(
        id_studio, tanggal, db_path=app.config["DB_PATH"]
    )
    if harga is None:
        flash(f"Tarif untuk tipe studio '{tipe_studio}' belum diatur.")
        return redirect(url_for("admin_tarif"))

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
        flash(f"Jadwal berhasil ditambahkan dengan tarif otomatis Rp {harga}.")
    except Exception as exc:
        muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash(f"Gagal menambahkan jadwal: {exc}")

    return redirect(url_for("admin_jadwal"))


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

    if id_studio is None or not validasi_format_tanggal_jam(tanggal, jam_tayang):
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

    harga, tipe_studio, _ = ambil_tarif_untuk_jadwal(
        id_studio, tanggal, db_path=app.config["DB_PATH"]
    )
    if harga is None:
        flash(f"Tarif untuk tipe studio '{tipe_studio}' belum diatur.")
        return redirect(url_for("admin_tarif"))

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
        flash(f"Jadwal berhasil diperbarui dengan tarif otomatis Rp {harga}.")
    except Exception as exc:
        muat_multilist_dari_db(bioskop, db_path=app.config["DB_PATH"])
        flash(f"Gagal memperbarui jadwal: {exc}")

    return redirect(url_for("admin_jadwal"))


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

    return redirect(url_for("admin_jadwal"))


@app.route("/admin/pemesanan")
@wajib_login_admin
def admin_pemesanan():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    tanggal = request.args.get("tanggal", "").strip()
    halaman, per_halaman = _ambil_param_pagination()

    daftar_pemesanan, total = ambil_pemesanan_paginasi(
        q=q,
        status=status,
        tanggal=tanggal,
        halaman=halaman,
        per_halaman=per_halaman,
        db_path=app.config["DB_PATH"],
    )
    total_halaman = max(1, (total + per_halaman - 1) // per_halaman)
    if halaman > total_halaman:
        halaman = total_halaman

    return render_template(
        "admin/pemesanan/daftar.html",
        daftar_pemesanan=daftar_pemesanan,
        q=q,
        status=status,
        tanggal=tanggal,
        status_list=STATUS_PEMESANAN_VALID,
        page=halaman,
        per_page=per_halaman,
        total=total,
        total_pages=total_halaman,
    )


@app.route("/admin/pemesanan/<int:id_pemesanan>")
@wajib_login_admin
def admin_detail_pemesanan(id_pemesanan):
    data = ambil_pemesanan_by_id(id_pemesanan, db_path=app.config["DB_PATH"])
    if data is None:
        abort(404, description="Data pemesanan tidak ditemukan.")
    return render_template("admin/pemesanan/detail.html", pemesanan=data)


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
