# 5. Tahapan dan rencana uji

**Uji di robot** untuk suatu tahap hanya dimulai bila syarat tahap sebelumnya lulus. Menulis kode dan uji tiruan boleh lebih dulu.

| Tahap | Pekerjaan | Syarat lulus |
|---|---|---|
| 0. Lindungi sidang | Mode 1–3 tidak diubah sampai 4 Januari 2027. Kode Mode 4 ditulis di `mode4-dev` dan diuji dengan node tiruan | Demo tiga mode tetap berjalan |
| 1. Bereskan dasar | Uji Stop di robot, sambungkan `/scan`, ukur ulang CPU, sejajarkan peta | Stop terbukti di tiap mode; filter 2D menerima data; sisa peta ≤ 0,10 m |
| 2. Jalur roda aman | `twist_mux`, `collision_monitor`, pengawas sensor; **roda diangkat** | Semua uji gangguan (E3) lulus |
| 3. Mengantar | Nav2 lewat jalur baru, sensor 4D + 2D | S1–S5 tidak lebih buruk dari data 19 Des |
| 4. Mengikuti | Mode 3 lewat jalur baru | Mengikuti ≥ 20 m tanpa kontak |
| 5. Satu mode | Pengatur misi, dashboard, optimasi CPU | Perpindahan tugas (E2) lulus; CPU rata-rata < 75% |
| 6. Simulasi rumah sakit | Koridor kampus dengan relawan, kursi roda, meja dorong, tiang infus | Uji penuh (E5) lulus |

Uji di rumah sakit sungguhan berada **di luar** rencana ini. Itu memerlukan izin etik, penilaian risiko, dan perangkat keselamatan di dokumen 2.

## Protokol uji
Semua angka target adalah usulan untuk disepakati dengan pembimbing.

| Kode | Pertanyaan | Cara | Ukuran | Target usulan |
|---|---|---|---|---|
| E1 | Apakah gabungan merusak yang sudah baik? | S1–S5, 10 kali, Mode 4 dibanding Mode 1 | Keberhasilan, waktu, galat **dengan meteran** | Keberhasilan ≥ 95% |
| E2 | Apakah perpindahan tugas andal? | Ikuti → antar → pulang, 20 kali | Berhasil, waktu pindah, gerak tak diperintah | ≥ 95%; nol gerak liar |
| E3 | Apakah gagal berarti berhenti? | Matikan satu per satu: L1, RPLIDAR, kamera, ICP, YOLO, misi; 10 kali | Waktu dan jarak berhenti | 100% berhenti; ≤ 0,40 m |
| E4 | Apakah komputer sanggup? | 30 menit semua berjalan | CPU, RAM, suhu, laju data | CPU < 75%; tanpa data basi |
| E5 | Apakah tugas utuh berhasil? | Skenario rumah sakit, 10 kali | Selesai, campur tangan, jarak terdekat ke orang | ≥ 90%; nol kontak |
| E6 | Apakah gabungan sensor berguna? | Benda rendah, menggantung, dan tipis; tiap sensor lalu gabungan | Persentase terdeteksi | Gabungan ≥ sensor terbaik |

### Aturan data
- Ukur posisi akhir dengan meteran atau tanda lantai, bukan hanya posisi menurut robot.
- Simpan nilai parameter yang **benar-benar aktif** pada setiap percobaan, supaya label salah seperti pada Uji 3 tidak terulang.
- Acak urutan percobaan antar-metode.
- Laporkan median, sebaran, dan semua kegagalan. Untuk keberhasilan, sertakan selang kepercayaan: 10 dari 10 berhasil belum berarti 100%.
- Jangan merekam wajah pasien atau pengunjung.
