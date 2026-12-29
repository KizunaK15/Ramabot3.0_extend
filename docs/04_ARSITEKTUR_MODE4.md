# 4. Arsitektur Mode 4 (rancangan)

Yang bertanda **[baru]** belum dibuat.

## Gambaran besar

```mermaid
flowchart TB
  subgraph S[Sensor]
    L1[Unitree L1]
    RP[RPLIDAR A2M8]
    CAM[Kamera D435]
    ENC[Encoder dan IMU]
  end
  subgraph P[Persepsi dan posisi]
    F4[Filter titik 4D]
    F2[Filter badan robot 2D]
    ICP[Posisi: ICP 3D]
    DET[Deteksi dan pelacak manusia]
  end
  subgraph T[Tugas]
    MIS["Pengatur misi [baru]"]
    NAV[Nav2]
    FOL[Pengikut orang]
  end
  subgraph K[Keselamatan]
    MUX["twist_mux [baru]"]
    COL["collision_monitor [baru]"]
    WD["Pengawas sensor [baru]"]
  end
  FW[Firmware M5Stack] --> MOT[Motor]
  DASH[Dashboard] --> MIS
  L1 --> F4 --> ICP --> NAV
  F4 --> NAV
  RP --> F2 --> NAV
  CAM --> DET --> FOL
  ENC --> ICP
  DET --> MIS
  MIS --> NAV
  MIS --> FOL
  NAV --> MUX
  FOL --> MUX
  WD -- kunci berhenti --> MUX
  MUX --> COL --> FW
  F4 --> COL
  F2 --> COL
```

## Jalur perintah roda
Hanya `collision_monitor` yang boleh menulis ke `/cmd_vel`.

| Pengirim | Topik baru | Prioritas |
|---|---|---|
| Pengawas sensor dan tombol Stop | `/safety/stop` (kunci) | 255 |
| Nav2, lewat penghalus kecepatan | `/cmd_vel_nav_out` | 20 |
| Pengikut orang | `/cmd_vel_follow` | 10 |
| Keluaran `twist_mux` | `/cmd_vel_raw` | – |
| Keluaran `collision_monitor` | `/cmd_vel` | – |

Tiga jebakan yang sudah ditemukan saat audit:
1. **Gerak pemulihan Nav2 melewati penghalus.** Pada launch bawaan Humble, `behavior_server` menulis langsung ke `/cmd_vel`, jadi harus dialihkan juga.
2. **Pengikut orang terus mengirim nol walau dijeda.** Bila prioritasnya lebih tinggi, Nav2 akan tertahan selamanya. Karena itu prioritasnya di bawah Nav2.
3. **Joystick tidak lewat ROS.** Ia langsung ke firmware, jadi tidak melewati lapis pengaman ini.

## Status misi

```mermaid
stateDiagram-v2
  [*] --> SIAGA
  SIAGA --> MENGANTAR: pilih ruangan
  SIAGA --> MENGIKUTI: kunci petugas
  MENGIKUTI --> MENGANTAR: pilih ruangan
  MENGIKUTI --> SIAGA: target hilang atau selesai
  MENGANTAR --> SIAGA: tiba
  SIAGA --> PULANG: perintah pulang
  PULANG --> SIAGA: tiba di Home
  MENGANTAR --> BERHENTI_AMAN: gangguan atau Stop
  MENGIKUTI --> BERHENTI_AMAN: gangguan atau Stop
  PULANG --> BERHENTI_AMAN: gangguan atau Stop
  BERHENTI_AMAN --> SIAGA: operator mengizinkan
```

Aturan perpindahan:
- Tugas lama dihentikan dan **dikonfirmasi berhenti** sebelum tugas baru dimulai.
- Menyala selalu masuk `SIAGA` tanpa izin gerak.
- `BERHENTI_AMAN` tidak pernah pulih sendiri.
- Pindah dari mengikuti ke mengantar hanya boleh bila posisi di peta sehat.

## Pengawas sensor
Nilai batas adalah usulan awal.

| Yang diawasi | Batas | Tindakan |
|---|---|---|
| Titik 4D `/unilidar/cloud_filtered` | 0,5 detik | Berhenti |
| `/scan` hasil filter | 0,5 detik | Berhenti |
| `/odom` | 0,2 detik | Berhenti |
| Posisi baru dari ICP | 2 detik saat bergerak | Berhenti (mengantar, pulang) |
| Kedalaman kamera | 0,2 detik | Berhenti (mengikuti) |
| Hasil YOLO | 0,75 detik | Lepas target (mengikuti) |
| Status pengatur misi | 1 detik | Berhenti |

## Perilaku di dekat manusia
Saat mengantar, deteksi manusia dari kamera dipakai untuk **memperlambat**, lewat `nav2_msgs/SpeedLimit`. Deteksi manusia tidak pernah menjadi satu-satunya alasan untuk berhenti: LiDAR tetap menghentikan robot walau YOLO gagal mengenali orang.

## Kerangka koordinat

```
map -> odom -> base_footprint -> (laser_frame, unilidar_lidar, camera_link)
```

- `map -> odom`: hanya dari ICP 3D.
- `odom -> base_footprint`: hanya dari jembatan odometri.
- Posisi kamera sekarang ditulis di launch Mode 3; di Mode 4 perlu masuk ke URDF agar satu sumber.

## Berkas yang akan ditambahkan

```
src/rama_hospital/                    paket baru, Mode 1-3 tidak disentuh
  launch/mode4_hospital_launch.py
  config/twist_mux.yaml
  config/collision_monitor.yaml
  config/nav2_params_mode4.yaml       salinan 4D + sumber /scan
  config/safety_limits.yaml
  rama_hospital/mission_manager.py
  rama_hospital/sensor_watchdog.py
  test/
```

Satu perubahan kecil tetap perlu di dashboard: pilihan "Mode 4" dan tombol tugasnya.
