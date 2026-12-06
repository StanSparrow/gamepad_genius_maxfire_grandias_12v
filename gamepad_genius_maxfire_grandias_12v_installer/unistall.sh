#!/usr/bin/env bash
set -e

if [ "$EUID" -ne 0 ]; then
    echo "Запустите скрипт с правами root: sudo ./unistall.sh"
    exit 1
fi

KERNEL_VER="$(uname -r)"
MOD_NAME="gamepad_genius_maxfire_grandias_12v"
APP_BIN_NAME="genius-maxfire-studio"

echo "=== 1. Выгрузка и удаление модуля ядра ==="
if lsmod | grep -q "^$MOD_NAME"; then
    rmmod "$MOD_NAME" || true
fi

rm -f "/lib/modules/$KERNEL_VER/extra/$MOD_NAME.ko"
depmod -a
sed -i "/^$MOD_NAME$/d" /etc/modules

echo "=== 2. Удаление исполняемого файла и ярлыка ==="
rm -f "/usr/local/bin/$APP_BIN_NAME"
rm -f /usr/share/applications/genius-maxfire-studio.desktop

echo ""
echo "Драйвер и визуализатор успешно удалены из системы."
