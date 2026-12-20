# REST API: gambar → WebP (desain singkat)

Disetujui user 2026-12-21 ("Gas").

## Tujuan

User punya banyak gambar yang mau diubah ke WebP lewat API tools (tools.stackfolio.web.id), dari script atau
app lain. Hasil harus **selalu WebP**, dan API tidak boleh terbuka untuk umum.

- **Bukan tujuan:** upload ZIP, antrean di latar belakang, simpan hasil di server, CORS, rate limit.
- **Gagal kalau:** hasilnya kadang JPG/PNG (seperti `/api/tools/compress` sekarang), atau siapa pun bisa pakai
  tanpa key.

## Pendekatan

1. **Dipilih: endpoint baru `POST /api/v1/webp` + key.** Endpoint browser yang ada tetap apa adanya.
2. Pakai `/api/tools/compress` apa adanya: terbuka tanpa key dan bisa mengembalikan file asli. Ditolak.
3. Pasang key di semua `/api/*`: halaman web ikut butuh key. Ditolak.

## Desain

- `POST /api/v1/webp`, multipart: `file` (wajib), `quality` 1–100 (default 80), `max_size` px sisi terpanjang
  (opsional, tidak memperbesar). Satu gambar per request.
- Key di header `X-API-Key`, dibandingkan dengan `TOOLS_WORK_API_KEY` (env, di server lewat
  `sudo app env-set tools TOOLS_WORK_API_KEY`). Salah/kosong → `401`. Env kosong → `503` (API mati).
- Balasan: file `.webp` (`image/webp`), header sama dengan API lama (`X-Filename`, `X-Status`, `X-Note`).
- **Selalu WebP:** opsi baru `always_convert` di `CompressOptions`. Hasil WebP dikembalikan walau lebih besar;
  file asli hanya dikembalikan kalau memang sudah WebP. Gambar animasi (non-WebP) ditolak `415`.
- Antre lewat slot yang sama (`TOOLS_WORK_MAX_JOBS`), batas ukuran sama (`TOOLS_WORK_MAX_UPLOAD_MB`).
- Error JSON seperti sekarang: `{"error", "code"}`. Tidak ada yang disimpan di server.
- Contoh script `scripts/webp-folder.sh`: ubah satu folder ke WebP, satu per satu, key dari env.

## Diserahkan ke pembuat

Nama file dan struktur blueprint, isi pesan error, bentuk test.
