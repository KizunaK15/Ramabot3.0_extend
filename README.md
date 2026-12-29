# Ramabot 3.0 Extend: persiapan Mode 4 (terpadu) untuk rumah sakit

Repositori ini menyatukan seluruh penelitian RAMABOT V3 dan memuat kerangka untuk satu mode tambahan, **Mode 4**, yang menggabungkan navigasi LiDAR dan pengikutan manusia.

> **Status 29 Desember 2026: tahap rancangan.** Kode Mode 1–3 di sini adalah salinan dari robot. **Kode Mode 4 belum ada.** Robot ini purwarupa penelitian dan belum layak dipakai di sekitar pasien.

## Baca berurutan

| Dokumen | Isi |
|---|---|
| [0. Context master](docs/00_CONTEXT_MASTER.md) | Ringkasan serah terima, status, dan langkah berikutnya (untuk Codex: mulai dari [AGENTS.md](AGENTS.md)) |
| [1. Kerangka berpikir](docs/01_KERANGKA_BERPIKIR.md) | Masalah, pertanyaan penelitian, batas lingkup, keputusan yang perlu dipilih |
| [2. Audit kelengkapan](docs/02_AUDIT_KELENGKAPAN.md) | Yang sudah ada, yang kurang, dan penghalang |
| [3. Analisis metode](docs/03_ANALISIS_METODE.md) | Pilihan metode, bukti data, alasan memilih |
| [4. Arsitektur Mode 4](docs/04_ARSITEKTUR_MODE4.md) | Lapisan, alur perintah roda, status misi, penanganan gangguan |
| [5. Tahapan dan rencana uji](docs/05_TAHAPAN_DAN_UJI.md) | Urutan kerja, syarat lulus, protokol uji |

## Isi repositori

| Folder | Isi |
|---|---|
| `src/rama_navigation` | Mode 1 (4D, Unitree L1) dan Mode 2 (2D, RPLIDAR A2M8), dashboard, peta, URDF |
| `src/rama_vision_follow` | Mode 3 (kamera D435, YOLOv8n, pengikutan manusia) |
| `firmware` | Kode M5Stack dan joystick. Kata sandi Wi-Fi diganti `GANTI_PASSWORD_WIFI` |
| `third_party` | Versi driver pihak ketiga dan perubahan kita pada FAST-LIO |
| `deploy` | Layanan systemd, aturan udev, titik ruangan, setelan jarak Mode 3 |

Yang **tidak** disertakan: akun dan sertifikat dashboard, data mentah percobaan, rekaman bag, dan peta cadangan.

## Membangun

Butuh Ubuntu 22.04, ROS 2 Humble, Nav2, PCL, dan RealSense ROS.

```bash
mkdir -p ~/ramabot_ws && cd ~/ramabot_ws
git clone https://github.com/KizunaK15/Ramabot3.0_extend.git
vcs import . < Ramabot3.0_extend/third_party/ramabot.repos
source /opt/ros/humble/setup.bash
colcon build --symlink-install --packages-select sllidar_ros2 unitree_lidar_ros2 rama_vision_follow rama_navigation
```

FAST-LIO hanya dipakai untuk membuat peta. Lihat [third_party/README.md](third_party/README.md) untuk menerapkan perubahannya. Sebagian kode masih memakai jalur tetap `/home/jetson/...`, jadi di komputer lain perlu disesuaikan.

## Lisensi

`rama_navigation` menyatakan Apache-2.0 dan `rama_vision_follow` menyatakan MIT. Model `yolov8n*.onnx` berasal dari Ultralytics, yang memakai AGPL-3.0 atau lisensi komersial; tinjau ini sebelum dipakai di luar penelitian. FAST-LIO berlisensi GPL-2.0, sehingga di sini hanya disimpan perubahannya.
