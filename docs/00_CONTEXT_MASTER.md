# Context master RAMABOT V3 dan Mode 4

Catatan serah terima untuk melanjutkan pekerjaan di alat lain, misalnya Codex. Keadaan per **29 Desember 2026**.
Angka dan alasan lengkap ada di dokumen 01–05; berkas ini adalah ringkasan dan petunjuk kerja.

## 1. Tujuan
Menambah **Mode 4**: satu mode yang memuat semua penelitian RAMABOT (LiDAR 2D, LiDAR 4D, dan kamera) untuk robot otonom di rumah sakit. Tugas awal: **antar ke ruangan, ikuti petugas, pulang**.

Sidang 4 Januari 2027 memakai **Mode 2D, 4D, dan Vision**. Mode 4 bukan bagian dari sidang.

## 2. Status

| Hal | Keadaan |
|---|---|
| Kerangka, audit, metode, arsitektur, rencana uji | Selesai sebagai rancangan |
| Kode Mode 4 (`rama_hospital`) | **Belum ada** |
| Mode 4D | 14 tujuan berhasil pada 29 Des |
| Mode 2D | 3 tujuan berhasil pada 29 Des |
| Mode Vision | Berjalan; setelah perbaikan 29 Des, mengikuti terus-menerus belum terbukti di log |
| Tombol Stop baru | Lulus 16 kasus simulasi. Di robot: izin gerak berhasil dimatikan, tetapi **belum diuji saat robot sedang bergerak**, dan belum diuji di mode 2D/4D |

## 3. Perangkat

| Bagian | Keterangan |
|---|---|
| Komputer | Jetson Xavier NX, 6 inti, RAM 6,7 GB, L4T R35.6.5, Ubuntu 22.04, daya 15 W |
| Unitree L1 | `/dev/unilidar`, tinggi 1,44 m di atas rangka |
| RPLIDAR A2M8 | `/dev/rplidar`, dekat rangka bawah |
| RealSense D435 | USB 3, 424x240, tinggi 1,25 m, menunduk 7,5° |
| M5Stack | `/dev/m5stack`, 115200 baud. Kirim `CMD:v,w`, terima `ODO:x,y,yaw,v,w,...` |
| Ukuran robot | Sekitar 0,57 x 0,50 m |

Firmware menghentikan roda 450 ms setelah perintah terakhir. Belum dipastikan bahwa kode firmware di repo sama dengan yang terpasang.

## 4. Perangkat lunak sekarang
Layanan `rama-navigation.service` menjalankan dashboard (HTTPS port 8080). Dashboard menyalakan dan mematikan program tiap mode.

| Mode | Launch | Isi utama |
|---|---|---|
| `2d` | `robot_bringup_launch.py` + `nav2_launch.py` | RPLIDAR, AMCL, Nav2 |
| `4d` | `robot_bringup_l1_launch.py` + `nav2_3d_launch.py` | Unitree L1, ICP 3D, Nav2 |
| `vision` | `d435_crowd_follow_launch.py` | D435, YOLOv8n, pelacak, pengikut |

Lingkungan layanan, wajib sama agar node terlihat:
```bash
export ROS_DOMAIN_ID=0 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_fastrtps_cpp
```

Berkas di robot yang tidak ada di repo: `~/ramabot_waypoints` (akun, sertifikat, titik aktif), `~/ramabot_experiments` (data uji).

### Topik penting

| Topik | Arti |
|---|---|
| `/cmd_vel` | Perintah roda, dibaca `mapping_odom_bridge` |
| `/odom` | Odometri 50 Hz |
| `/scan` | LiDAR 2D |
| `/unilidar/cloud_filtered` | Titik LiDAR 4D setelah disaring |
| `/amcl_pose` | Posisi dari AMCL atau ICP; pada ICP hanya terbit saat pencocokan berhasil |
| `/human_detection/stats`, `/human_detection/lock_status` | Status deteksi dan kunci target |
| `/follower/state` | Status pengikut |
| `/follower/set_enabled` (layanan) | Izin gerak Mode 3; nilai awal selalu mati |

## 5. Repositori

| Repo | Branch terakhir | Isi |
|---|---|---|
| `Ramabot3.0_extend` | `main`, `mode4-dev` | Repo ini |
| `Ramabot_V3_Dual_LiDAR_Nav` | `demo-sidang-20261229` | Navigasi, belum memuat perbaikan tombol Stop |
| `Ramabot_V3_Vision_Crowd_Follow` | `vision-safety-20261229` | Vision, commit `4440347` |

Di robot, `~/rama_nav_ws/src/rama_navigation` masih punya perubahan yang belum di-commit, termasuk perbaikan Stop. Salinannya ada di repo ini. Jangan menjalankan `git reset` atau `git checkout` di sana.

## 6. Temuan yang menentukan rancangan
1. **CPU:** Mode 4D sekitar 300% dan tambahan Mode 3 sekitar 302%, dari total 600%. YOLO berjalan di CPU; CUDA dan TensorRT tidak terpasang.
2. **Peta 2D dan 4D tidak sejajar:** RMS 0,39 m. Jangan memakai titik ruangan 2D di peta 4D.
3. **Galat posisi pada data uji berasal dari posisi menurut robot sendiri**, bukan meteran.
4. **Filter LiDAR 2D:** driver mengirim `/scan`, filter membaca `/scan_raw`. Dari kode, filternya tidak menerima data.
5. **ICP gagal tanpa tanda:** `map -> odom` tetap dikirim dengan nilai lama.
6. **`behavior_server` Nav2 menulis langsung ke `/cmd_vel`**, melewati penghalus kecepatan.
7. **`safe_follower` terus mengirim nol walau dijeda**, sehingga prioritasnya harus di bawah Nav2.
8. **`nav2_collision_monitor` 1.1.20 mengabaikan data basi**, jadi perlu pengawas sensor sendiri.
9. **Mode 3 berjalan tanpa LiDAR** (`use_lidar` bernilai false).
10. **Data:** Uji 1 galatnya belum sah; Uji 3 `kons-s01`–`s03` dan `agr-s01`–`s03` memakai gain optimal.

## 7. Riwayat keputusan

| Tanggal | Keputusan | Oleh |
|---|---|---|
| 29 Des 2026 | Sidang memakai Mode 2D, 4D, dan Vision | Pengguna |
| 29 Des 2026 | Mode 4 boleh dikerjakan sekarang di branch dan mode terpisah | Pengguna |
| 29 Des 2026 | Pekerjaan dilanjutkan memakai Codex | Pengguna |
| 29 Des 2026 | ICP 3D sebagai posisi utama; Smac 2D + DWB dipertahankan; mesin status untuk misi | **Usulan**, belum disetujui |
| 29 Des 2026 | Tugas awal antar, ikuti, pulang; nilai batas pengawas; target uji | **Usulan**, belum disetujui |

## 8. Urutan kerja berikutnya
Langkah 1–5 bisa dikerjakan **tanpa menggerakkan robot** dan tanpa menyentuh kode sidang.

1. Buat paket `src/rama_hospital` (Python, `ament_python`) dengan folder `launch`, `config`, `test`.
2. Tulis `sensor_watchdog.py` sebagai logika murni dulu, lalu node ROS. Selesai bila tiap sensor yang diputus menghasilkan kunci berhenti dalam batas waktunya.
3. Tulis `mission_manager.py`: `SIAGA`, `MENGANTAR`, `MENGIKUTI`, `PULANG`, `BERHENTI_AMAN`. Selesai bila semua perpindahan di dokumen 04 teruji, termasuk yang harus ditolak.
4. Susun `twist_mux.yaml` dan `collision_monitor.yaml`. Uji dengan node tiruan di domain ROS terpisah: pastikan hanya satu penulis `/cmd_vel`.
5. Susun `nav2_params_mode4.yaml` dan `mode4_hospital_launch.py`. Alihkan keluaran `behavior_server`.
6. **Dengan pengguna di dekat robot dan roda diangkat:** ukur CPU gabungan dan jalankan uji gangguan E3.
7. Setelah sidang: tambahkan pilihan Mode 4 ke dashboard, perbaiki jalur `/scan`, dan sejajarkan peta.

Bagian dashboard yang perlu disesuaikan di langkah 7: `MODE_CONFIGS`, `SENSOR_TAGS`, `_sensor_seen`, `_launch_stack_for_mode`, `cancel_navigation`, `_load_saved_mode`, dan pemeriksaan `isVis` di halaman web. Sampai saat itu, Mode 4 dinyalakan lewat launch sendiri dengan layanan utama dimatikan, karena port serial tidak bisa dipakai dua program.

## 9. Pertanyaan yang masih terbuka
- Apakah ada tombol fisik yang memutus daya motor? Di kode hanya ditemukan E-STOP nirkabel.
- Apa penyebab peta tidak sejajar: skala peta atau posisi titik yang berbeda?
- Apa penyebab peringatan "titik awal di area terlarang" di Mode 4D?
- Berapa CPU sebenarnya sekarang? Data 14 Desember perlu diukur ulang.
- Apakah target uji di dokumen 05 disetujui pembimbing?

## 10. Kalimat pembuka untuk Codex
> Baca `AGENTS.md` dan `docs/00_CONTEXT_MASTER.md`. Bekerja di branch `mode4-dev`. Ringkas pemahamanmu dan rencana untuk langkah 1 dan 2 di bagian 8, lalu tunggu persetujuan saya. Jangan mengubah kode Mode 2D, 4D, atau Vision, dan jangan menggerakkan robot.
