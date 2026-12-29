# Pihak ketiga

`ramabot.repos` mengunci versi yang dipakai di robot. FAST-LIO hanya diperlukan untuk membuat peta baru.

Menerapkan perubahan FAST-LIO, dari folder workspace:

```bash
cd third_party_src/FAST_LIO && git submodule update --init && git apply ../../Ramabot3.0_extend/third_party/patches/fast_lio_unitree_l1.patch && cp -r ../../Ramabot3.0_extend/third_party/fast_lio_extra/* .
```
