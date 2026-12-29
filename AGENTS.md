# Panduan untuk agen pengodean (Codex, Claude Code, dan lainnya)

Baca `docs/00_CONTEXT_MASTER.md` sebelum mengubah apa pun. Balas pengguna dalam bahasa Indonesia yang sederhana.

## Proyek ini
RAMABOT V3 adalah robot roda dua penggerak diferensial untuk penelitian. Otaknya Jetson Xavier NX (ROS 2 Humble), motornya dikendalikan M5Stack. Repositori ini menyiapkan **Mode 4**, gabungan navigasi LiDAR dan pengikutan manusia.

## Aturan keselamatan
1. **Robot ini nyata dan bisa bergerak.** Jangan menjalankan `ros2 launch`, `ros2 topic pub`, `ros2 service call`, `ros2 action`, atau `ros2 param set` pada robot tanpa izin pengguna untuk langkah itu.
2. Jangan membuka `/dev/m5stack`, `/dev/rplidar`, atau `/dev/unilidar` dari program uji.
3. Uji logika memakai node tiruan di `ROS_DOMAIN_ID` selain 0, dengan `ROS_LOCALHOST_ONLY=1`.
4. Data hilang atau basi harus membuat robot **berhenti**, bukan dianggap aman.
5. Hanya satu program yang boleh menulis ke `/cmd_vel`.

## Yang tidak boleh diubah
- **Mode 2D, 4D, dan Vision dipakai untuk sidang 4 Januari 2027.** Jangan mengubah `src/rama_navigation`, `src/rama_vision_follow`, atau `firmware` sampai pengguna menyatakan sidang selesai.
- Jangan mengubah atau membangun di `~/rama_nav_ws` dan `~/ros2_ws` pada robot. Keduanya dipakai layanan yang berjalan, dan pemasangannya memakai symlink, sehingga perubahan berkas langsung berlaku saat layanan dinyalakan ulang.
- Jangan memakai `sudo`, `systemctl`, atau `kill` tanpa izin.

## Tempat bekerja
- Branch: `mode4-dev`. Jangan mendorong langsung ke `main` tanpa izin.
- Kode baru: paket `src/rama_hospital`.
- Workspace terpisah: `~/ramabot_ws`.

## Membangun dan memeriksa
```bash
cd ~/ramabot_ws
source /opt/ros/humble/setup.bash
nice -n 10 colcon build --symlink-install --packages-select rama_hospital
colcon test --packages-select rama_hospital && colcon test-result --verbose
```
Membangun `rama_navigation` lama (lebih dari 5 menit) karena PCL. Jangan membangunnya saat robot dipakai.

## Gaya kerja
- Perubahan kecil, satu tujuan per commit. Commit dan push hanya bila diminta.
- Bedakan yang **terbukti** (ada hasil uji) dari **dugaan**. Jangan mengarang angka.
- Laporkan uji yang gagal atau dilewati apa adanya.
- Repositori ini publik: jangan memasukkan kata sandi, sertifikat, wajah orang, atau data pasien.
- Setelah pekerjaan penting, perbarui bagian "Status" dan "Riwayat keputusan" di context master.

## Aturan commit

Jangan menambahkan baris `Co-Authored-By` atau atribusi alat AI pada pesan commit. Kontributor repo ini hanya pemiliknya.
