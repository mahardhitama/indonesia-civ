# indonesia-civ: Indonesia sebagai peta strategi, dari data nyata

Visualisasi (bukan gim) yang menggambar Indonesia **nyata** seperti peta strategi giliran. Medan heksagon berasal dari
data ketinggian dan tutupan lahan. Setiap kabupaten/kota punya spanduk hasil yang dihitung dari PDRB menurut lapangan
usaha. Sumber daya adalah pembangkit listrik nyata. Ada lensa, Tampilan Kota, laporan dengan peringkat, dan setiap angka
dapat ditelusuri ke sumber publiknya di **Almanak** dalam aplikasi.

Proyek ini adalah fork dari [usaciv](https://karpathy.ai/usaciv) karya Andrej Karpathy (MIT). Ini situs statis: modul
ES biasa dan Canvas 2D, tanpa framework, tanpa npm, tanpa langkah build. Datanya dibangun oleh pipeline Python kecil
yang hanya memakai pustaka standar.

## Isinya

- **Peta.** 514 kabupaten/kota dan 38 provinsi (kode BPS terkini, setelah pemekaran Papua 2022) di atas grid heksagon
  30 km pada proyeksi silinder sama-luas (CEA, meridian tengah 118°BT). Hutan, sawah, rawa, perbukitan, pegunungan,
  Puncak Jaya bersalju, sungai dan danau. Semua gambar dibuat dengan kode.
- **Hasil.** Bilah atas dan spanduk kab/kota menampilkan Pangan, Produksi, Emas, Sains dan Budaya. Semuanya porsi PDRB
  atas dasar harga berlaku (BPS): Pangan = A, Produksi = B+C+F, Emas = total PDRB, Sains = J+M+N, Budaya = R+S+T+U.
  Klik satu hasil untuk laporan dengan peringkat provinsi dan kab/kota.
- **Lensa.** Kepadatan, PDRB per kapita, pertumbuhan ekonomi, kemiskinan, pengangguran (TPT), upah minimum, IPM, rata-rata
  dan harapan lama sekolah, akses internet. Legendanya histogram yang bisa disorot, dan setiap lensa menyebut tahunnya.
- **Panel kab/kota dan provinsi.** Hasil dan peringkat, PDRB, pertumbuhan, TPT, IPM, kemiskinan, upah minimum (UMK, atau
  UMP provinsi bila tidak ada UMK), pendidikan (RLS, HLS, APS 16–18, melek huruf, internet) dan pekerja menurut lapangan
  usaha.
- **Tampilan Kota.** Klik kab/kota lalu *Buka Tampilan Kota*: penduduk, ekonomi dibandingkan dengan provinsinya, tenaga
  kerja, pembangkit listrik, dan perbandingan dengan kab/kota sejenis.
- **Sumber daya.** Pembangkit listrik dari WRI Global Power Plant Database di atas ambang ukuran (tekan `R`).
- **Berbagi dan navigasi.** Setiap tampilan punya tautan (di hash URL), gambar bagikan 1600×900, pencarian dengan `/`,
  bantuan dengan `?`. Berfungsi di ponsel.

## Mulai cepat

Perlu [uv](https://docs.astral.sh/uv/), yang mengambil Python yang cocok (3.11+). Tidak ada yang lain untuk dipasang.

```bash
uv run python -m pipeline serve        # http://127.0.0.1:8765
```

Data yang sudah dibangun (`web/data/`) ikut di repositori, jadi itu saja cukup. `web/` adalah situs statis mandiri
yang bisa diunggah ke hosting statis mana pun.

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
atau di berkas `.env` di akar repo (jangan pernah di-commit); tanpa kunci, pipeline memakai
`data/interim/bps_api.json` yang sudah di-commit. PDRB kab/kota diekstrak sekali dari buku BPS dengan
`tools/extract/` (grup dependensi `extract`) ke CSV di `data/manual/`.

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
manifest unduhan (URL, sha256, ukuran, tanggal); itulah daftar pustaka Almanak. `check` adalah gerbangnya: setiap
baris PASS, NOTE, WARN atau FAIL, dan FAIL apa pun keluar dengan kode 1.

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

Tampilannya terinspirasi gim strategi 4X giliran, tetapi setiap glif, ikon dan tekstur di sini orisinal dan dibuat
dengan kode. Proyek ini tidak berafiliasi dengan atau didukung oleh penerbit gim mana pun.
