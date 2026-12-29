# 2. Audit kelengkapan

Diperiksa pada robot tanggal 29 Desember 2026. **Ada** = tersedia dan pernah berjalan. **Sebagian** = ada, tetapi belum cukup untuk Mode 4.

## Kesiapan per bagian

| Bagian | Status | Bukti atau kekurangan |
|---|---|---|
| LiDAR 4D Unitree L1 | Ada | 14 tujuan berhasil pada 29 Des |
| LiDAR 2D RPLIDAR A2M8 | Sebagian | Berjalan, tetapi filter badan robot menunggu `/scan_raw` sedangkan driver mengirim `/scan` |
| Kamera D435 | Ada | Warna 30 Hz, kedalaman 15 Hz |
| Deteksi manusia | Sebagian | 6,6–7,6 kali per detik, di CPU |
| Mengikuti orang | Sebagian | Pernah berjalan 23 Des; setelah perbaikan 29 Des belum ada bukti mengikuti terus-menerus |
| Odometri dan motor | Ada | 50 Hz; kode firmware menghentikan roda 450 ms setelah perintah putus |
| Peta dan titik ruangan | Sebagian | Peta 2D dan 4D tidak sejajar (lihat bawah) |
| Dashboard | Sebagian | Tombol Stop diperbaiki dan lulus simulasi; di robot baru terbukti mematikan izin gerak, **belum saat robot bergerak** |
| Pencatat percobaan | Sebagian | Galat posisi belum dibandingkan dengan meteran |
| Pengatur misi | **Belum ada** | Perlu dibuat |
| Pengatur prioritas perintah roda | **Belum ada** | `twist_mux` 4.3.0 sudah terpasang |
| Pengaman tabrakan mandiri | **Belum ada** | `nav2_collision_monitor` 1.1.20 sudah terpasang |
| Pengawas sensor | **Belum ada** | Perlu dibuat |

## Penghalang (wajib beres sebelum robot bergerak di Mode 4)

### P1. CPU tidak cukup
Angka 100% berarti satu inti penuh; Jetson punya 6 inti (600%).

| Beban | CPU | Sumber |
|---|---|---|
| Program Mode 4D yang tercatat (ICP, odometri, kendali, filter, dashboard) | sekitar 300% | median `NAV_4D`, 14 Des |
| Tambahan Mode 3 (deteksi 248%, kendali ikut 39%, kamera 15%) | sekitar 302% | pengukuran 29 Des |
| **Perkiraan gabungan** | **sekitar 600% dari 600%** | belum termasuk driver L1, perencana jalur, dan pengatur misi |

Catatan 14 Des bahkan menunjukkan total 590–597% di Mode 1 dan 2. Angka ini perlu diukur ulang karena konfigurasi sudah berubah.

### P2. Peta 2D dan 4D tidak sejajar
Lima titik yang sama dicocokkan antara kedua peta. Sisa ketidakcocokan **rata-rata (RMS) 0,39 m**, dan terbesar 0,68 m di Home. Jarak Home ke R 3.03 adalah 12,29 m di peta 2D, tetapi 11,45 m di peta 4D.

Artinya koordinat ruangan tidak bisa dipindahkan antar-peta. Penyebabnya belum diketahui: bisa skala peta, bisa juga titik yang disimpan pada posisi fisik berbeda.

### P3. Banyak program menulis ke `/cmd_vel`
Nav2, gerak pemulihan Nav2, Mode 3, dashboard, dan Foxglove bisa mengirim perintah roda langsung. Tanpa pengatur, perintahnya saling menimpa.

### P4. Kegagalan posisi tidak terlihat
Bila ICP gagal, program posisi 4D tetap mengirim posisi terakhir tanpa peringatan. Robot bisa berjalan dengan posisi salah. Pada 29 Des juga ada 19 peringatan "titik awal di area terlarang" dari perencana jalur; penyebabnya belum diketahui.

## Kekurangan untuk lingkungan rumah sakit

| Kekurangan | Risiko | Tindakan |
|---|---|---|
| E-STOP yang ditemukan di kode adalah tombol joystick nirkabel | Tidak bekerja bila sinyal atau firmware bermasalah | Pastikan ada tombol yang memutus daya motor langsung |
| Tidak ditemukan bumper atau sensor tepi di kode firmware | Kontak dan tangga tidak terdeteksi | Pasang sebelum uji di antara orang umum |
| Tidak ditemukan pembacaan baterai di kode firmware | Robot mati di tengah koridor | Tambah pengukuran tegangan |
| Foxglove (port 8765) terbuka ke jaringan | Orang lain di jaringan berpotensi mengirim perintah | Matikan atau batasi di Mode 4 |
| Kata sandi Wi-Fi ditulis di kode firmware | Mudah bocor saat kode dibagikan | Pindahkan ke berkas rahasia yang tidak ikut Git |
| Kamera melihat pasien | Privasi (UU 27/2022 tentang Pelindungan Data Pribadi) | Tidak menyimpan gambar; beri tanda pada robot |

Acuan yang perlu dipelajari: ISO 13482 (robot layanan), ISO 14971 (manajemen risiko), IEC 60601-1 (bila masuk kategori peralatan medis). Repositori ini **tidak** mengklaim memenuhi standar tersebut.

## Data yang perlu dibereskan
- **Uji 1 (jarak kamera):** kolom jarak sebenarnya tidak ikut berubah; galatnya belum sah.
- **Uji 3 (gain):** `kons-s01`–`s03` dan `agr-s01`–`s03` memakai gain optimal (0,75 / 1,45 / 0,48). Hanya `s04`–`s06` yang benar.
