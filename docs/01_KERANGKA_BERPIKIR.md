# 1. Kerangka berpikir

## Masalah
Tiga mode RAMABOT V3 sudah berjalan, tetapi **saling terpisah**. Berganti mode berarti mematikan seluruh program lalu menyalakan yang lain. Akibatnya:

- Saat mengantar (Mode 1/2), robot tidak mengenali manusia; semua benda dianggap rintangan biasa.
- Saat mengikuti orang (Mode 3), robot tidak tahu posisinya di peta, dan LiDAR mati.
- Tidak ada tugas utuh seperti "ikuti perawat ke ruangan, lalu pulang sendiri".

## Gagasan inti
Mode 4 **bukan** tiga mode yang dinyalakan bersamaan. Mode 4 adalah satu sistem dengan pembagian tugas:

| Penelitian | Peran di Mode 4 |
|---|---|
| Mode 1: LiDAR 4D + ICP 3D | Mengetahui posisi robot; melihat rintangan tinggi |
| Mode 2: LiDAR 2D | Melihat rintangan rendah; pembanding posisi (tahap lanjut) |
| Mode 3: kamera + YOLO | Mengenali manusia dan mengikuti orang yang dipilih |
| Dashboard dan firmware | Memberi tugas; pengaman terakhir di roda |

```mermaid
flowchart LR
  A[Tiga mode terpisah] --> B[Satu pengatur misi]
  B --> C[Satu jalur perintah roda]
  C --> D[Satu lapis pengaman untuk semua tugas]
  D --> E[Tugas utuh di koridor rumah sakit]
```

## Pertanyaan penelitian (usulan)
1. Apakah gabungan LiDAR 4D, LiDAR 2D, dan kamera mendeteksi rintangan yang terlewat bila hanya memakai satu sensor?
2. Seberapa andal perpindahan antara *mengantar* dan *mengikuti* tanpa menyalakan ulang program?
3. Berapa jarak dan waktu berhenti saat sensor atau program gagal?
4. Apakah semuanya sanggup berjalan pada Jetson Xavier NX?

**Kebaruan yang bisa diklaim** ada pada penggabungan dan pembuktian keselamatannya di komputer kecil, bukan pada algoritma baru.

## Lingkup

| Termasuk | Tidak termasuk (tahap ini) |
|---|---|
| Antar ke ruangan, ikuti petugas, pulang | Naik lift, membuka pintu |
| Koridor dalam ruangan, lantai datar, satu lantai | Tangga, tanjakan, luar ruangan |
| Melambat di dekat manusia | Memandu pasien (tidak ada kamera belakang) |
| Uji di gedung kampus sebagai simulasi | Uji dengan pasien sungguhan |

## Prinsip
1. **Mode 1–3 tidak diubah perilakunya.** Mode 4 ditambahkan di sampingnya, jadi demo sidang tetap aman.
2. **Gagal berarti berhenti.** Data hilang atau basi tidak pernah dianggap aman.
3. **Satu jalur ke roda.** Tidak ada program yang boleh melewati lapis pengaman.
4. **Ukur dulu, baru pilih metode.** Yang sudah terbukti dipertahankan; yang baru harus menang di data.

## Keputusan yang perlu Anda pilih

| No | Keputusan | Saran |
|---|---|---|
| K1 | Kapan mulai menulis kode Mode 4 | **Diputuskan:** sekarang, di branch `mode4-dev` dan paket terpisah. Mode sidang tidak disentuh |
| K2 | Tugas pertama | Antar + Ikuti + Pulang |
| K3 | Penentu posisi utama | LiDAR 4D (alasan di dokumen 3) |
| K4 | Cara meringankan CPU | Optimasi program dulu, baru GPU |
| K5 | Perangkat keras tambahan | E-STOP pemutus daya motor dan bumper sebelum uji di antara orang umum |
