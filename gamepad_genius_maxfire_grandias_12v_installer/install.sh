#!/usr/bin/env bash
set -e

if [ "$EUID" -ne 0 ]; then
    echo "Запустите установщик с правами root: sudo ./install.sh"
    exit 1
fi

INSTALLER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BASE_DIR="$(dirname "$INSTALLER_DIR")"

DRIVER_DIR="$BASE_DIR/gamepad_genius_maxfire_grandias_12v_driver"
VIS_DIR="$BASE_DIR/gamepad_genius_maxfire_grandias_12v_visualizer"

if [ ! -d "$DRIVER_DIR" ] || [ ! -d "$VIS_DIR" ]; then
    echo "Ошибка: не найдены соседние папки драйвера или визуализатора в $BASE_DIR"
    exit 1
fi

REAL_USER="${SUDO_USER:-$USER}"
KERNEL_VER="$(uname -r)"
MOD_NAME="gamepad_genius_maxfire_grandias_12v"
APP_BIN_NAME="genius-maxfire-studio"

echo "=== 1. Установка системных пакетов и заголовков ядра ==="
apt-get update
apt-get install -y \
    build-essential \
    linux-headers-"$KERNEL_VER" \
    python3 \
    python3-pip \
    python3-evdev \
    wmctrl \
    libxcb-cursor0 \
    onboard \
    policykit-1

echo "=== 2. Установка PyQt6 и PyInstaller ==="
sudo -u "$REAL_USER" python3 -m pip install --upgrade pip
sudo -u "$REAL_USER" python3 -m pip install PyQt6 pyinstaller

echo "=== 3. Сборка и установка модуля ядра ($MOD_NAME) ==="
cd "$DRIVER_DIR"
make clean || true
make

if lsmod | grep -q "^$MOD_NAME"; then
    rmmod "$MOD_NAME" || true
fi

mkdir -p "/lib/modules/$KERNEL_VER/extra"
cp "$DRIVER_DIR/$MOD_NAME.ko" "/lib/modules/$KERNEL_VER/extra/"
depmod -a
modprobe "$MOD_NAME"

if ! grep -q "^$MOD_NAME$" /etc/modules; then
    echo "$MOD_NAME" >> /etc/modules
fi

if [ -f /etc/initramfs-tools/modules ] && ! grep -q "^$MOD_NAME$" /etc/initramfs-tools/modules; then
    echo "$MOD_NAME" >> /etc/initramfs-tools/modules
    update-initramfs -u
fi

cat << EOF > /etc/udev/rules.d/99-genius-maxfire.rules
SUBSYSTEM=="input", ATTRS{idVendor}=="1a5c", ATTRS{idProduct}=="3033", MODE="0666"
KERNEL=="genius_ctl", MODE="0666"
EOF
udevadm control --reload-rules && udevadm trigger || true

echo "=== 4. Сборка исполняемого файла визуализатора ==="
cd "$VIS_DIR"
sudo -u "$REAL_USER" python3 -m PyInstaller \
    --onefile \
    --windowed \
    --clean \
    --paths /usr/lib/python3/dist-packages \
    --name "$APP_BIN_NAME" \
    main.py

install -m 0755 "$VIS_DIR/dist/$APP_BIN_NAME" "/usr/local/bin/$APP_BIN_NAME"
rm -rf "$VIS_DIR/build" "$VIS_DIR/dist" "$VIS_DIR/$APP_BIN_NAME.spec"

echo "=== 5. Создание ярлыка в меню приложений ==="
cat << EOF > /usr/share/applications/genius-maxfire-studio.desktop
[Desktop Entry]
Name=Genius MaxFire Grandias 12V
Comment=Настройка и визуализатор геймпада
Exec=/usr/local/bin/$APP_BIN_NAME
Icon=input-gaming
Terminal=false
Type=Application
Categories=Utility;Settings;
EOF

echo "=== 6. Первичная привязка геймпада (если подключен) ==="
for dev_path in /sys/bus/usb/devices/*; do
    if [ -f "$dev_path/idVendor" ] && [ -f "$dev_path/idProduct" ]; then
        vid=$(tr '[:upper:]' '[:lower:]' < "$dev_path/idVendor")
        pid=$(tr '[:upper:]' '[:lower:]' < "$dev_path/idProduct")
        if [ "$vid" = "1a5c" ] && [ "$pid" = "3033" ]; then
            bus_name=$(basename "$dev_path")
            for iface_path in "$dev_path/$bus_name":*; do
                if [ -d "$iface_path" ]; then
                    iface=$(basename "$iface_path")
                    [ -e "/sys/bus/usb/drivers/usbhid/$iface" ] && echo -n "$iface" > /sys/bus/usb/drivers/usbhid/unbind || true
                    [ ! -e "/sys/bus/usb/drivers/$MOD_NAME/$iface" ] && echo -n "$iface" > /sys/bus/usb/drivers/$MOD_NAME/bind || true
                fi
            done
        fi
    fi
done

sleep 0.5
chmod 0666 /dev/input/event* /dev/genius_ctl || true

echo ""
echo "Установка завершена! Запустить программу можно из меню приложений или командой: $APP_BIN_NAME"