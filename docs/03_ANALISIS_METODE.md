# 3. Analisis metode

## Data yang dipakai
Sesi 19 Desember 2026: skenario S1–S5, masing-masing sensor 35 percobaan.

| | RPLIDAR (2D, AMCL) | Unitree L1 (4D, ICP) |
|---|---|---|
| Berhasil | 35/35 | 35/35 |
| Galat posisi, median | **0,080 m** | 0,106 m |
| Galat posisi, rata-rata | 0,145 m | **0,137 m** |
| Galat posisi, terbesar | 1,227 m | **0,434 m** |
| Galat arah, median | **6,6°** | 9,0° |
| Jerk odometri, rata-rata | 2,45 m/s³ | **2,27 m/s³** |

> **Batas data ini:** galat dihitung dari posisi menurut robot sendiri, bukan meteran. Jadi angka ini menunjukkan seberapa dekat robot *merasa* sampai, bukan ketepatan sebenarnya. Dengan 5 percobaan per skenario, selisih kecil tidak boleh disebut signifikan tanpa uji statistik.

## A. Penentu posisi

| Pilihan | Kelebihan | Kekurangan |
|---|---|---|
| AMCL (2D) | Median terbaik; punya ukuran keyakinan | Satu kesalahan besar (1,23 m); hanya melihat satu ketinggian |
| **ICP 3D (4D)** | Kesalahan terbesar lebih kecil; melihat dari atas kerumunan | Tidak memberi tanda saat gagal; perlu titik awal yang baik |
| Gabungan keduanya | Bisa saling memeriksa | Peta belum sejajar (P2); CPU bertambah |

**Pilihan: ICP 3D sebagai utama**, ditambah pengawas yang menghentikan robot bila posisi baru tidak datang. L1 terpasang pada 1,44 m di atas rangka, sehingga lebih jarang terhalang kaki orang.
**Tahap lanjut:** buat peta 2D dari peta 3D (`pcd_to_nav2_map.py` sudah ada), supaya sejajar sejak awal, lalu pakai AMCL sebagai pembanding.

## B. Deteksi rintangan

| Sensor | Kuat di | Buta di |
|---|---|---|
| Unitree L1 | Tinggi 0,24–1,65 m (setelan sekarang) | Benda rendah; dekat badan robot |
| RPLIDAR | Benda rendah, 360° | Meja dan benda menggantung |
| D435 | Depan; mengenali manusia | Samping dan belakang; bagian bawah di jarak dekat |

**Pilihan: gabungkan ketiganya di lapisan jarak**, bukan di tingkat data mentah. Setiap sensor bisa menghentikan robot sendiri, sehingga satu sensor rusak tidak membutakan yang lain. Kaki tempat tidur, roda infus, dan meja dorong adalah alasan utama memakai LiDAR rendah dan tinggi sekaligus.

## C. Perencana jalur dan kendali

| Pilihan | Penilaian |
|---|---|
| **Smac 2D + DWB** (sekarang) | 70/70 berhasil pada data di atas. Dipertahankan |
| MPPI | Gerak bisa lebih halus di dekat orang, tetapi berat di CPU yang sudah penuh |
| Regulated Pure Pursuit | Ringan, tetapi kurang lincah menghindar |

**Pilihan: pertahankan.** Mengganti kendali sekaligus dengan menggabungkan mode membuat hasil uji sulit dijelaskan. Ketiganya sudah terpasang, jadi perbandingan bisa menjadi percobaan tersendiri.

## D. Mengikuti orang

| Pilihan | Kelebihan | Kekurangan |
|---|---|---|
| **Kendali langsung dari kamera** (Mode 3) | Sudah ada; respons 30 Hz | Tidak tahu peta |
| Nav2 mengejar titik yang bergerak | Bisa memutari rintangan | Respons lebih lambat; belum pernah dicoba |

**Pilihan: kendali langsung dulu**, tetapi lewat lapis pengaman baru. Nav2 mengejar titik menjadi percobaan pembanding.

Catatan data: pada Uji 3, rata-rata galat jarak mutlak adalah 0,16–0,25 m pada hampir semua percobaan (satu percobaan 0,52 m). Tidak tampak keunggulan jelas satu gain, dan setiap gain baru punya sedikit data yang sah.

## E. Pengatur misi

| Pilihan | Penilaian |
|---|---|
| **Mesin status sederhana** | Sedikit status, mudah diuji satu per satu, mudah dijelaskan saat sidang |
| Behavior Tree untuk semuanya | Lebih lentur, tetapi berlebihan untuk tiga tugas |

**Pilihan: mesin status untuk misi.** Nav2 tetap memakai Behavior Tree miliknya di dalam.

## F. Pengaman tabrakan
**Pilihan: `nav2_collision_monitor` sebagai program terakhir sebelum roda**, berlaku untuk semua tugas.

Dua batas yang harus ditutup:
1. Pada versi 1.1.20, sumber data yang basi **diabaikan**, bukan menghentikan robot. Karena itu perlu pengawas sensor terpisah.
2. Programnya sendiri bisa mati. Firmware menutup ini dengan berhenti setelah 450 ms tanpa perintah.

Perkiraan jarak berhenti, dengan **asumsi** jeda total 0,3 detik dan perlambatan 0,75 m/s²:

| Kecepatan | Jarak selama jeda | Jarak mengerem | Total |
|---|---|---|---|
| 0,35 m/s | 0,105 m | 0,082 m | 0,19 m |
| 0,48 m/s | 0,144 m | 0,154 m | 0,30 m |

Usulan awal: zona berhenti 0,40 m dan zona lambat 0,90 m dari tepi robot. Nilai akhirnya harus berasal dari pengukuran.

## G. Meringankan CPU

| Langkah | Alasan | Risiko |
|---|---|---|
| 1. Satu jembatan odometri, satu dashboard, Foxglove mati | Tidak ada beban ganda | Rendah |
| 2. Tulis ulang filter titik dan jembatan odometri ke C++ | Keduanya Python; tercatat 111% dan 76% | Sedang |
| 3. Batasi YOLO: 2 inti, 3–5 kali per detik saat mengantar | Deteksi adalah beban terbesar | Pengikutan perlu diuji ulang |
| 4. Daya 20 W (`MODE_20W_6CORE` tersedia) | Tanpa mengubah kode | Baterai dan panas |
| 5. YOLO di GPU | Penghematan terbesar | CUDA dan TensorRT belum terpasang; Ubuntu 22.04 di L4T R35 perlu dicoba di kartu cadangan |

**Pilihan: langkah 1–3 dulu.** Target usulan: CPU rata-rata di bawah 75% saat semua berjalan.
