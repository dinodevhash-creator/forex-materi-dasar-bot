#!/data/data/com.termux/files/usr/bin/bash
# Installer 1-klik untuk menjalankan MasWa Materi Dasar Bot di Android Termux
set -e

echo "=== 1. Memasang Python & Termux API (tanpa library berat) ==="
pkg update -y
pkg install -y python termux-api

echo "=== 2. Mengaktifkan Wake-Lock agar Android tidak mematikan bot ==="
termux-wake-lock || true

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ ! -f "$SCRIPT_DIR/config.env" ]; then
  cp "$SCRIPT_DIR/config.env.example" "$SCRIPT_DIR/config.env"
  echo "[INFO] File config.env dibuat. Edit file tersebut untuk mengisi METAAPI_TOKEN, METAAPI_ACCOUNT_ID, dan TELEGRAM."
fi

echo "=== 3. Menjalankan Uji Coba Offline (REPLAY_TEST) ==="
python3 "$SCRIPT_DIR/termux_bot.py" --mode REPLAY_TEST

echo ""
echo "Selesai! Langkah selanjutnya di Termux Android:"
echo "  1) Edit konfigurasi : nano $SCRIPT_DIR/config.env"
echo "  2) Uji data live    : python3 $SCRIPT_DIR/termux_bot.py --mode DRY_RUN"
echo "  3) Auto-eksekusi    : python3 $SCRIPT_DIR/termux_bot.py --mode METAAPI_AUTO  (WAJIB AKUN DEMO DULU!)"
