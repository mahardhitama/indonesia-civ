# indonesia-civ

**Indonesia sebagai peta strategi, dari data nyata.**
*Real Indonesia drawn like a turn-based strategy map: 514 regencies and cities, every number traceable to a public source.*

**Situs langsung: <https://indonesia-civ.netlify.app/>**

![Peta heksagon Indonesia dengan panji kabupaten/kota, bilah hasil nasional, dan peta mini](docs/screenshots/home.webp)

Ini visualisasi, bukan gim. Medan heksagon dibangun dari data ketinggian dan tutupan lahan satelit. Setiap kabupaten/kota
punya spanduk yang menunjukkan hasil terbesarnya, dihitung dari PDRB menurut lapangan usaha. Pembangkit listrik nyata
muncul sebagai sumber daya. Semua yang tampak di layar adalah angka resmi, dan setiap angka bisa ditelusuri ke sumber
publiknya di **Almanak** dalam aplikasi.

Proyek ini adalah fork dari [usaciv](https://karpathy.ai/usaciv) karya Andrej Karpathy (MIT). Ini situs statis: modul ES
biasa dan Canvas 2D, tanpa framework, tanpa npm, tanpa langkah build. Datanya dibangun oleh pipeline Python kecil yang
hanya memakai pustaka standar. Semua gambar, dari medan sampai ikon dan siluet kota, dibuat dengan kode.

## Yang bisa dilakukan

### Membaca ekonomi lewat lensa

Setiap lensa mewarnai ulang peta menurut satu ukuran kabupaten/kota. Legendanya histogram yang bisa disorot: arahkan atau
seret di atasnya untuk hanya menampilkan rentang nilai itu di peta, dan sebutkan tahun datanya.

| PDRB per kapita | IPM |
|---|---|
| ![Lensa PDRB per kapita dengan legenda histogram di sudut kanan bawah](docs/screenshots/lens-pdrb.webp) | ![Lensa IPM: Jawa dan Sumatera tinggi, pedalaman Papua rendah](docs/screenshots/lens-ipm.webp) |

Sepuluh lensa: kepadatan, PDRB per kapita, pertumbuhan ekonomi, kemiskinan, pengangguran (TPT), upah minimum, IPM,
rata-rata dan harapan lama sekolah, dan akses internet. Tekan `L` untuk berganti lensa dengan papan ketik.

### Kabupaten/kota dan provinsi

Klik kabupaten/kota atau provinsi untuk panel rincian: hasil dan peringkat, PDRB, pertumbuhan, pengangguran, IPM,
kemiskinan, upah minimum, pendidikan, dan pekerja menurut lapangan usaha, masing-masing dibandingkan dengan angka nasional.

| Kota Surabaya | Provinsi Jawa Timur |
|---|---|
| ![Panel Kota Surabaya: penduduk, lima hasil PDRB, kesejahteraan dan pendidikan](docs/screenshots/city-panel.webp) | ![Panel Jawa Timur: peringkat antarprovinsi dan kab/kota terbesar](docs/screenshots/province-panel.webp) |

Lima **hasil** adalah porsi PDRB atas dasar harga berlaku (BPS): Pangan (A), Produksi (B+C+F), Emas (total PDRB),
Sains (J+M+N) dan Budaya (R+S+T+U).

### Tampilan Kota

Dari panel mana pun, *Buka Tampilan Kota* mendekatkan peta ke satu kabupaten/kota: heksagon yang menjadi wilayahnya,
penduduk, ekonomi dibandingkan dengan provinsinya, tenaga kerja, pembangkit listrik, dan perbandingan dengan kab/kota
sejenis.

![Tampilan Kota untuk Jakarta Pusat: heksagon kota dan panel penduduk](docs/screenshots/city-view.webp)

### Laporan nasional dengan peringkat

Klik salah satu hasil di bilah atas untuk laporannya: total nasional, rinciannya menurut lapangan usaha, dan peringkat
provinsi atau kab/kota, dengan pilihan *Terbesar* atau *Per orang*.

![Laporan nasional Emas (PDRB): lapangan usaha dan peringkat provinsi](docs/screenshots/national-report.webp)

### Almanak: setiap angka ada sumbernya

Tombol *Almanak* menjelaskan arti setiap hasil dan lensa, cara membaca peta dengan jujur, dan daftar pustaka lengkap
(URL, checksum, ukuran dan tanggal setiap unduhan).

![Almanak, halaman Lensa](docs/screenshots/almanak.webp)

### Navigasi dan berbagi

- Seret atau tombol panah/WASD untuk menggeser; gulir, `+`/`−` atau klik ganda untuk memperbesar.
- `/` atau `Ctrl K` untuk mencari kab/kota dan provinsi; `R` untuk menampilkan sumber daya; `?` untuk semua pintasan.
- Setiap tampilan (lensa, pilihan, posisi) ada di hash URL, jadi tautannya bisa dibagikan. *Bagikan* juga mengunduh
  gambar 1600×900.
- Berfungsi di ponsel: panel menjadi lembar yang naik dari bawah.

## Mulai cepat

Perlu [uv](https://docs.astral.sh/uv/), yang mengambil Python yang cocok (3.11+). Tidak ada yang lain untuk dipasang.

```bash
uv run python -m pipeline serve        # http://127.0.0.1:8765
```

Data yang sudah dibangun (`web/data/`) ikut di repositori, jadi itu saja cukup. `web/` adalah situs statis mandiri yang
bisa diunggah ke hosting statis mana pun.

Paket untuk diunggah:

```bash
uv run python -m pipeline package      # → indonesia-civ.zip: situs, ditambah indonesia-civ-source.zip (kode sumber)
```

Sebelum menerbitkan, ganti alamat placeholder di `web/index.html` (tag kartu sosial) dan `SITE_URL` di
`web/js/app/share.js`.

## Membangun ulang data

```bash
uv run python -m pipeline all          # unduh (di-cache) → proses → build web/data/*.json → check
```

Unduhan disimpan di `data/raw/` (tidak ikut repositori). Indikator BPS WebAPI memerlukan `BPS_API_KEY` di lingkungan
atau di berkas `.env` di akar repo (jangan pernah di-commit); tanpa kunci, pipeline memakai `data/interim/bps_api.json`
yang sudah di-commit. PDRB kab/kota diekstrak sekali dari buku BPS dengan `tools/extract/` (grup dependensi `extract`)
ke CSV di `data/manual/`.

## Cara kerja

```
pipeline/
  core/       unduhan ber-cache dengan manifest asal-usul, kelas Source, proyeksi, grid heksagon, IO JSON atomik
  sources/    satu modul per sumber data: fetch() berkas mentah, process() → data/interim/<id>.json
  build/      builder yang menaruh sumber ke peta heksagon → web/data/*.json
  check.py    memvalidasi web/data terhadap docs/DATA_CONTRACTS.md dan mencetak laporan mutu data
tests/        unittest (pustaka standar saja)
web/
  js/         main.js, kamera, grid heksagon, render/ (lapisan peta, spanduk), ui/ (panel, lensa, Almanak, peta mini),
              app/ (API aplikasi, pencarian, berbagi, status URL), ext/ (ekstensi: Tampilan Kota)
  data/       JSON hasil build yang dimuat peramban
docs/         DATA_CONTRACTS.md: bentuk setiap berkas web/data, dipakai bersama pipeline dan peramban
```

Alurnya selalu **sumber → interim → builder → web/data**. `catalog` menulis `sources.json` dari registri sumber dan
manifest unduhan; itulah daftar pustaka Almanak. `check` adalah gerbangnya: setiap baris PASS, NOTE, WARN atau FAIL, dan
FAIL apa pun keluar dengan kode 1.

Peta memakai proyeksi silinder sama-luas (CEA, meridian tengah 118°BT) yang dipotong menjadi 214×103 heksagon, masing-masing
30 km dari sudut ke sudut (sekitar 585 km²). Kode wilayah mengikuti BPS terkini, setelah pemekaran Papua 2022: 514
kabupaten/kota dan 38 provinsi.

### Perintah

```bash
uv run python -m pipeline list                        # sumber dan builder (urutan build)
uv run python -m pipeline fetch [sumber …]            # unduh berkas mentah (di-cache; --force mengunduh ulang)
uv run python -m pipeline process [sumber …]          # mentah → data/interim/<sumber>.json
uv run python -m pipeline build [builder …]           # interim → web/data; builder yang mutakhir dilewati
uv run python -m pipeline check                       # validasi web/data + laporan mutu data
uv run python -m pipeline all [--offline]             # fetch + process + build + check
uv run python -m pipeline serve [--port 8765]         # sajikan web/
uv run python -m unittest discover -s tests           # tes
```

## Sumber data

Daftar lengkap berkas, URL, checksum dan catatan ada di Almanak (tombol di bilah atas), bagian *Sumber*.

| Sumber | Penerbit | Lisensi | Dipakai untuk |
|---|---|---|---|
| Indikator BPS WebAPI per kab/kota | Badan Pusat Statistik (BPS) | Data terbuka BPS, wajib menyebut sumber | Penduduk, TPT, pekerja, IPM, kemiskinan, RLS, HLS |
| PDRB menurut lapangan usaha (kab/kota dan provinsi) | BPS | Data terbuka BPS | Hasil, PDRB, pertumbuhan |
| Kode provinsi dan kab/kota | BPS | Data terbuka BPS | Kode dan nama wilayah |
| Indikator pendidikan (Susenas) | BPS provinsi | Data terbuka BPS | Internet, APS 16–18, melek huruf |
| Upah minimum 2026 | Keputusan gubernur, Kemnaker, BPS | Keputusan publik / data terbuka BPS | Upah minimum (UMK/UMP) |
| geoBoundaries IDN ADM2 | geoBoundaries (William & Mary) | CC BY 3.0 IGO | Batas dan luas kab/kota |
| Global Power Plant Database v1.3 | World Resources Institute (WRI) | CC BY 4.0 | Pembangkit listrik |
| Natural Earth 1:50m | Natural Earth | Domain publik | Negara tetangga, danau, sungai |
| ETOPO1 | NOAA NCEI | Domain publik | Relief, bayangan bukit, kedalaman laut |
| MODIS MCD12Q1 tutupan lahan, lewat NASA GIBS | NASA | Kebijakan data terbuka EOSDIS | Tutupan lahan heksagon |
| Padanan nama geoBoundaries → kode BPS | proyek ini | CC BY 3.0 IGO (nama), data terbuka BPS (kode) | Menghubungkan batas ke data BPS |

### Membaca peta dengan jujur

Peta ini digambar agar menyenangkan, tetapi angkanya nyata, jadi perlu tahu di mana metafora permainan berhenti:

- **Hasil adalah porsi PDRB.** Pangan, Produksi, Emas, Sains dan Budaya adalah PDRB lapangan usaha tertentu, dalam
  rupiah, dihitung di tempat produksi. Bukan jumlah pekerja.
- **Posisi bersifat skematis.** Satu heksagon sekitar 585 km² dan mewakili wilayah yang ditutupinya.
- **Spanduk kota kecil dipindahkan.** Setiap kab/kota butuh heksagon sendiri; kab/kota besar memilih lebih dulu, dan kota
  kecil yang heksagonnya sudah terpakai pindah ke heksagon bebas terdekat.
- **Data yang hilang tetap hilang:** kosong, tidak pernah 0. BPS tidak menerbitkan total nasional pada tabel PDRB
  kab/kota, jadi PDRB dan pertumbuhan nasional tertulis "tidak ada total resmi" dan tidak dijumlahkan sendiri.
- **Tahunnya campuran.** Setiap indikator memakai tahun terbaru yang tersedia (PDRB 2025, penduduk 2026, upah minimum
  2026, dan sebagainya). PDRB 2024 angka sementara dan 2025 angka sangat sementara. Almanak mencantumkan tahun setiap
  indikator.
- **Upah minimum bukan upah rata-rata.** Nilainya UMK 2026 untuk pekerja baru; kab/kota tanpa UMK memakai UMP provinsi,
  berlabel "UMP".
- **APS 16–18 dan melek huruf** hanya tampil di panel kab/kota, bukan sebagai lensa, karena cakupannya di bawah 90%.

### Pekerjaan berikutnya

- Tambang (batubara, nikel, emas, tembaga) serta ladang minyak dan gas.
- Pembangkit yang lebih lengkap: GPPD hanya memuat pembangkit di atas ambang ukuran, tidak memuat surya atau angin di
  Indonesia, dan satu baris bisa berarti satu kompleks (PLTU Paiton tercatat satu baris 5.355 MW).

## Kredit dan ketentuan

Kode berlisensi MIT (lihat [LICENSE](LICENSE)); pemberitahuan MIT asli Andrej Karpathy untuk usaciv tetap di atas
pemberitahuan kami. Lisensi itu hanya mencakup kode, bukan data. Kredit data:

- **Badan Pusat Statistik (BPS)**: PDRB, penduduk, ketenagakerjaan, IPM, kemiskinan, pendidikan, kode wilayah.
- **geoBoundaries** (CC BY 3.0 IGO): batas kabupaten/kota.
- **WRI Global Power Plant Database** (CC BY 4.0): pembangkit listrik.
- **Natural Earth** (domain publik): negara tetangga, danau, sungai.
- **NOAA ETOPO1** (domain publik): ketinggian dan kedalaman laut.
- **NASA GIBS, MODIS MCD12Q1** tutupan lahan.

Tampilannya terinspirasi gim strategi 4X berbasis giliran, tetapi setiap glif, ikon dan tekstur di sini orisinal dan dibuat
dengan kode. Proyek ini tidak berafiliasi dengan atau didukung oleh penerbit gim mana pun.
