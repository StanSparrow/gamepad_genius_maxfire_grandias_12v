import sys
import os
import json
import subprocess
import glob
import time
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QComboBox, QPushButton, QLabel, QListWidget,
    QGroupBox, QCheckBox, QMessageBox
)
from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont
import evdev
from evdev import UInput, ecodes as e

PROFILES_FILE = "genius_profiles.json"

# Коды кнопок строго в том порядке, как они объявлены в твоём main.c (genius_btn_map[12])
DRIVER_BTN_CODES = [
    e.BTN_TRIGGER,  # 0 -> Кнопка 1 (низ)
    e.BTN_THUMB,    # 1 -> Кнопка 2 (право)
    e.BTN_THUMB2,   # 2 -> Кнопка 3 (лево)
    e.BTN_TOP,      # 3 -> Кнопка 4 (верх)
    e.BTN_TOP2,     # 4 -> Кнопка 5 (L1)
    e.BTN_PINKIE,   # 5 -> Кнопка 6 (R1)
    e.BTN_BASE,     # 6 -> Кнопка 7 (L2)
    e.BTN_BASE2,    # 7 -> Кнопка 8 (R2)
    e.BTN_BASE3,    # 8 -> Кнопка 9 (SELECT)
    e.BTN_BASE4,    # 9 -> Кнопка 10 (START)
    e.BTN_BASE5,    # 10 -> Кнопка 11 (Левый стик нажатие)
    e.BTN_BASE6,    # 11 -> Кнопка 12 (Правый стик нажатие)
]

GAMEPAD_CONTROLS = [
    ("BTN_0", "1"),
    ("BTN_1", "2"),
    ("BTN_2", "3"),
    ("BTN_3", "4"),
    ("BTN_4", "R1"),
    ("BTN_5", "R2"),
    ("BTN_6", "L1"),
    ("BTN_7", "L2"),
    ("BTN_8", "SELECT"),
    ("BTN_9", "START"),
    ("BTN_10", "Нажатие левого стика"),
    ("BTN_11", "Нажатие правого стика"),
    ("HAT_UP", "Крестик Вверх"),
    ("HAT_DOWN", "Крестик Вниз"),
    ("HAT_LEFT", "Крестик Влево"),
    ("HAT_RIGHT", "Крестик Вправо"),
    ("LSTICK_UP", "Левый стик Вверх"),
    ("LSTICK_DOWN", "Левый стик Вниз"),
    ("LSTICK_LEFT", "Левый стик Влево"),
    ("LSTICK_RIGHT", "Левый стик Вправо"),
    ("RSTICK_UP", "Правый стик Вверх"),
    ("RSTICK_DOWN", "Правый стик Вниз"),
    ("RSTICK_LEFT", "Правый стик Влево"),
    ("RSTICK_RIGHT", "Правый стик Вправо"),
]

ACTION_OPTIONS = [
    ("ЛКМ (Левая кнопка мыши)", "BTN_LEFT"),
    ("ПКМ (Правая кнопка мыши)", "BTN_RIGHT"),
    ("СКМ (Средняя кнопка мыши)", "BTN_MIDDLE"),
    ("Скролл вверх", "WHEEL_UP"),
    ("Скролл вниз", "WHEEL_DOWN"),
    ("Скролл влево", "WHEEL_LEFT"),
    ("Скролл вправо", "WHEEL_RIGHT"),
    ("Курсор мыши вверх", "CURSOR_UP"),
    ("Курсор мыши вниз", "CURSOR_DOWN"),
    ("Курсор мыши влево", "CURSOR_LEFT"),
    ("Курсор мыши вправо", "CURSOR_RIGHT"),
    ("Вызов виртуальной клавиатуры", "TOGGLE_OSK"),
    ("Enter", "KEY_ENTER"),
    ("Space (Пробел)", "KEY_SPACE"),
    ("Esc", "KEY_ESC"),
    ("Tab", "KEY_TAB"),
    ("Backspace", "KEY_BACKSPACE"),
    ("Delete", "KEY_DELETE"),
    ("Ctrl (Левый)", "KEY_LEFTCTRL"),
    ("Ctrl (Правый)", "KEY_RIGHTCTRL"),
    ("Shift (Левый)", "KEY_LEFTSHIFT"),
    ("Shift (Правый)", "KEY_RIGHTSHIFT"),
    ("Alt (Левый)", "KEY_LEFTALT"),
    ("Alt (Правый)", "KEY_RIGHTALT"),
    ("Super (Win)", "KEY_LEFTMETA"),
    ("Стрелка Вверх", "KEY_UP"),
    ("Стрелка Вниз", "KEY_DOWN"),
    ("Стрелка Влево", "KEY_LEFT"),
    ("Стрелка Вправо", "KEY_RIGHT"),
    ("Page Up", "KEY_PAGEUP"),
    ("Page Down", "KEY_PAGEDOWN"),
    ("Home", "KEY_HOME"),
    ("End", "KEY_END"),
    ("Громкость +", "KEY_VOLUMEUP"),
    ("Громкость -", "KEY_VOLUMEDOWN"),
    ("Отключить звук (Mute)", "KEY_MUTE"),
    ("Пауза / Воспроизведение", "KEY_PLAYPAUSE"),
    ("Следующий трек", "KEY_NEXTSONG"),
    ("Предыдущий трек", "KEY_PREVIOUSSONG"),
] + [(f"F{i}", f"KEY_F{i}") for i in range(1, 13)] \
  + [(str(i), f"KEY_{i}") for i in range(10)] \
  + [(ch, f"KEY_{ch}") for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]

class GamepadVisualizerWidget(QWidget):
    """Вкладка 2: Визуализатор реального Genius MaxFire Grandias 12V"""
    def __init__(self):
        super().__init__()
        self.setMinimumSize(700, 440)
        self.lx, self.ly = 128, 128
        self.rx, self.ry = 128, 128
        self.hat_x, self.hat_y = 0, 0
        self.pressed = [False] * 12

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        cx, cy = w // 2, h // 2

        # Чёрный корпус геймпада
        p.setBrush(QBrush(QColor("#1e2024")))
        p.setPen(QPen(QColor("#444952"), 3))
        p.drawRoundedRect(cx - 250, cy - 125, 500, 240, 65, 65)

        # Серые верхние шифты: 7 (L2), 5 (L1), 6 (R1), 8 (R2)
        bumpers = [
            (cx - 210, cy - 148, 72, 22, "L2", 7),
            (cx - 125, cy - 148, 72, 22, "L1", 6),
            (cx + 53,  cy - 148, 72, 22, "R1", 4),
            (cx + 138, cy - 148, 72, 22, "R2", 5),
        ]
        for bx, by, bw, bh, label, idx in bumpers:
            active = self.pressed[idx]
            p.setBrush(QBrush(QColor("#00d26a") if active else QColor("#b8bec7")))
            p.setPen(QPen(QColor("#222"), 1))
            p.drawRoundedRect(bx, by, bw, bh, 6, 6)
            p.setPen(QColor("#ffffff") if active else QColor("#111111"))
            p.drawText(QRectF(bx, by, bw, bh), Qt.AlignmentFlag.AlignCenter, label)

        # Круглая серая подложка крестовины слева
        dx, dy = cx - 160, cy - 45
        p.setBrush(QBrush(QColor("#9aa0a8")))
        p.setPen(QPen(QColor("#555"), 2))
        p.drawEllipse(QPointF(dx, dy), 46, 46)

        # Направления крестовины
        dpad_dirs = [
            (dx - 14, dy - 40, 28, 26, self.hat_y == -1),  # Вверх
            (dx - 14, dy + 14, 28, 26, self.hat_y == 1),   # Вниз
            (dx - 40, dy - 14, 26, 28, self.hat_x == -1),  # Влево
            (dx + 14, dy - 14, 26, 28, self.hat_x == 1),   # Вправо
        ]
        for rx_pos, ry_pos, rw, rh, active in dpad_dirs:
            p.setBrush(QBrush(QColor("#00d26a") if active else QColor("#cfd4dc")))
            p.drawRoundedRect(rx_pos, ry_pos, rw, rh, 4, 4)

        # Справа 4 серые кнопки с реальным расположением цифр: 4 сверху, 2 справа, 1 снизу, 3 слева
        bx_c, by_c = cx + 160, cy - 45
        face_btns = [
            (bx_c,      by_c - 34, "4", 3),  # Верх -> индекс 3
            (bx_c + 34, by_c,      "2", 1),  # Право -> индекс 1
            (bx_c,      by_c + 34, "1", 0),  # Низ -> индекс 0
            (bx_c - 34, by_c,      "3", 2),  # Лево -> индекс 2
        ]
        for x, y, txt, idx in face_btns:
            active = self.pressed[idx]
            p.setBrush(QBrush(QColor("#00d26a") if active else QColor("#cfd4dc")))
            p.setPen(QPen(QColor("#333"), 2))
            p.drawEllipse(QPointF(x, y), 17, 17)
            p.setPen(QColor("#ffffff") if active else QColor("#111111"))
            p.drawText(QRectF(x - 17, y - 17, 34, 34), Qt.AlignmentFlag.AlignCenter, txt)

        # Кнопки SELECT (9) и START (10) в центре
        for sx, txt, idx in [(cx - 72, "SELECT", 8), (cx + 16, "START", 9)]:
            active = self.pressed[idx]
            p.setBrush(QBrush(QColor("#00d26a") if active else QColor("#4f545c")))
            p.setPen(QPen(QColor("#222"), 1))
            p.drawRoundedRect(sx, cy - 35, 56, 18, 6, 6)
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(sx, cy - 35, 56, 18), Qt.AlignmentFlag.AlignCenter, txt)

        # Два синих аналоговых стика (нажатие: 11 и 12)
        sticks = [
            (cx - 75, cy + 50, self.lx, self.ly, 10, "L"),
            (cx + 75, cy + 50, self.rx, self.ry, 11, "R"),
        ]
        for sx, sy, ax_x, ax_y, idx, lbl in sticks:
            p.setBrush(QBrush(QColor("#141619")))
            p.setPen(QPen(QColor("#3d424a"), 2))
            p.drawEllipse(QPointF(sx, sy), 38, 38)

            off_x = ((ax_x - 128) / 128.0) * 20
            off_y = ((ax_y - 128) / 128.0) * 20
            pressed = self.pressed[idx]
            p.setBrush(QBrush(QColor("#00d26a") if pressed else QColor("#1e56a0")))
            p.setPen(QPen(QColor("#0d2b52"), 2))
            p.drawEllipse(QPointF(sx + off_x, sy + off_y), 20, 20)
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(sx + off_x - 20, sy + off_y - 20, 40, 40),
                       Qt.AlignmentFlag.AlignCenter, lbl)


class GeniusStudioWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Устройство не подключено")
        self.resize(960, 680)

        self.profiles = self.load_profiles()
        self.current_profile = "Default (Рабочий стол)"
        if self.current_profile not in self.profiles:
            self.profiles[self.current_profile] = {
                "LSTICK_MOUSE": ["MOUSE_MOVE"],
                "RSTICK_SCROLL": ["MOUSE_SCROLL"],
                "BTN_0": ["BTN_LEFT"],
                "BTN_1": ["BTN_RIGHT"],
                "BTN_4": ["KEY_VOLUMEDOWN"],
                "BTN_5": ["KEY_VOLUMEUP"],
            }

        self.gamepad = None
        self.stick_dirs = {
            "LSTICK_UP": False, "LSTICK_DOWN": False,
            "LSTICK_LEFT": False, "LSTICK_RIGHT": False,
            "RSTICK_UP": False, "RSTICK_DOWN": False,
            "RSTICK_LEFT": False, "RSTICK_RIGHT": False,
        }
        self.scroll_tick = 0
        self.setup_uinput()
        self.find_gamepad()
        self.init_ui()

        # Опрос событий геймпада (каждые 8 мс)
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll_gamepad)
        self.poll_timer.start(8)
        
    def highlight_assigned_items(self):
        prof = self.profiles.get(self.current_profile, {})

        # Собираем все задействованные коды клавиш ПК (для 1-го списка)
        assigned_actions = set()
        for key_list in prof.values():
            assigned_actions.update(key_list)

        active_bg = QColor("#d4f5dd")
        active_fg = QColor("#0a4f1d")
        default_bg = QColor(Qt.GlobalColor.transparent)
        default_fg = self.palette().text().color()

        font_bold = QFont()
        font_bold.setBold(True)
        font_norm = QFont()

        # Подсвечиваем назначенные действия ПК в первом списке
        for row, (_, act_code) in enumerate(ACTION_OPTIONS):
            item = self.action_list.item(row)
            if act_code in assigned_actions:
                item.setBackground(active_bg)
                item.setForeground(active_fg)
                item.setFont(font_bold)
            else:
                item.setBackground(default_bg)
                item.setForeground(default_fg)
                item.setFont(font_norm)

        # Подсвечиваем назначенные кнопки/стики геймпада во втором списке
        for row, (ctrl_code, _) in enumerate(GAMEPAD_CONTROLS):
            item = self.ctrl_list.item(row)
            if prof.get(ctrl_code):
                item.setBackground(active_bg)
                item.setForeground(active_fg)
                item.setFont(font_bold)
            else:
                item.setBackground(default_bg)
                item.setForeground(default_fg)
                item.setFont(font_norm)

    def auto_bind_driver(self):
        # Если геймпад уже виден в evdev, ничего делать не нужно
        self.find_gamepad()
        if self.gamepad is not None:
            return

        # Ищем USB-интерфейс с VID=1a5c и PID=3033 в sysfs
        target_iface = None
        for dev_path in glob.glob("/sys/bus/usb/devices/*"):
            vid_file = os.path.join(dev_path, "idVendor")
            pid_file = os.path.join(dev_path, "idProduct")
            if os.path.exists(vid_file) and os.path.exists(pid_file):
                try:
                    with open(vid_file) as f:
                        vid = f.read().strip().lower()
                    with open(pid_file) as f:
                        pid = f.read().strip().lower()
                    if vid == "1a5c" and pid == "3033":
                        bus_name = os.path.basename(dev_path)
                        ifaces = glob.glob(os.path.join(dev_path, f"{bus_name}:*"))
                        if ifaces:
                            target_iface = os.path.basename(ifaces[0])
                            break
                except Exception:
                    pass

        if not target_iface:
            return

        # Перепривязываем с usbhid на твой драйвер и выдаём права через pkexec (одно окно пароля)
        cmd = (
            f"if [ -e /sys/bus/usb/drivers/usbhid/{target_iface} ]; then "
            f"echo -n '{target_iface}' > /sys/bus/usb/drivers/usbhid/unbind; fi; "
            f"if [ ! -e /sys/bus/usb/drivers/gamepad_genius_maxfire_grandias_12v/{target_iface} ]; then "
            f"echo -n '{target_iface}' > /sys/bus/usb/drivers/gamepad_genius_maxfire_grandias_12v/bind; fi; "
            f"sleep 0.5; "
            f"chmod 0666 /dev/input/event* /dev/uinput"
        )
        subprocess.run(["pkexec", "sh", "-c", cmd], check=False)
        time.sleep(0.2)

    def setup_uinput(self):
        try:
            virtual_actions = {
                "TOGGLE_OSK",
                "WHEEL_UP", "WHEEL_DOWN", "WHEEL_LEFT", "WHEEL_RIGHT",
                "CURSOR_UP", "CURSOR_DOWN", "CURSOR_LEFT", "CURSOR_RIGHT"
            }
            key_codes = [
                getattr(e, code)
                for _, code in ACTION_OPTIONS
                if hasattr(e, code) and code not in virtual_actions
            ]
            caps = {
                e.EV_KEY: list(set(key_codes)),
                e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL]
            }
            self.ui = UInput(caps, name="Genius-MaxFire-Mapper")
        except Exception as ex:
            QMessageBox.critical(
                self, "Ошибка /dev/uinput",
                f"Не удалось открыть /dev/uinput:\n{ex}\n\nВыполните:\nsudo chmod 0666 /dev/uinput"
            )
            sys.exit(1)

    def find_gamepad(self):
        for path in evdev.list_devices():
            try:
                dev = evdev.InputDevice(path)
                if "Genius MaxFire Grandias 12V" in dev.name:
                    self.gamepad = dev
                    return
            except Exception:
                pass

    def init_ui(self):
        tabs = QTabWidget()
        self.setCentralWidget(tabs)

        # ==================== ВКЛАДКА 1: НАСТРОЙКИ ====================
        tab_cfg = QWidget()
        cfg_layout = QVBoxLayout(tab_cfg)

        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("<b>Запущенное оконное приложение:</b>"))
        self.app_combo = QComboBox()
        self.app_combo.setMinimumWidth(300)
        self.app_combo.currentTextChanged.connect(self.on_profile_selected)
        top_bar.addWidget(self.app_combo)

        btn_refresh = QPushButton("Обновить список")
        btn_refresh.clicked.connect(self.refresh_x11_windows)
        top_bar.addWidget(btn_refresh)
        
        self.btn_connect = QPushButton("Подключить устройство")
        self.btn_connect.clicked.connect(self.reconnect_gamepad)
        top_bar.addWidget(self.btn_connect)
        
        top_bar.addStretch()
        cfg_layout.addLayout(top_bar)

        mid_layout = QHBoxLayout()

        # Список 1: Кнопки и стики геймпада
        left_box = QGroupBox("1. Клавиши клавиатуры и кнопки мыши")
        left_v = QVBoxLayout(left_box)
        self.action_list = QListWidget()
        for title, _ in ACTION_OPTIONS:
            self.action_list.addItem(title)
        self.action_list.setCurrentRow(0)
        self.action_list.currentRowChanged.connect(self.update_binding_label)
        left_v.addWidget(self.action_list)
        mid_layout.addWidget(left_box, 2)

        # Список 2: Все клавиши и кнопки мыши
        center_box = QGroupBox("2. Кнопки и стики геймпада")
        center_v = QVBoxLayout(center_box)
        self.ctrl_list = QListWidget()
        for _, title in GAMEPAD_CONTROLS:
            self.ctrl_list.addItem(title)
        self.ctrl_list.setCurrentRow(0)
        center_v.addWidget(self.ctrl_list)
        mid_layout.addWidget(center_box, 2)

        # Правая панель: Управление и текущее назначение
        right_box = QGroupBox("3. Назначенное действие")
        right_v = QVBoxLayout(right_box)
        right_v.addSpacing(16)

        self.lbl_current_bind = QLabel("Не назначено")
        self.lbl_current_bind.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_current_bind.setStyleSheet("font-size: 15px; font-weight: bold; color: #0078d7; padding: 10px;")
        self.lbl_current_bind.setWordWrap(True)
        right_v.addWidget(self.lbl_current_bind)

        right_v.addSpacing(18)

        self.chk_combo_mode = QCheckBox("Режим комбинации (добавлять клавиши, напр. Ctrl + Tab)")
        right_v.addWidget(self.chk_combo_mode)

        right_v.addSpacing(8)

        btn_assign = QPushButton("Назначить")
        btn_assign.setMinimumHeight(38)
        btn_assign.clicked.connect(self.assign_selected_action)
        right_v.addWidget(btn_assign)

        btn_clear = QPushButton("Очистить назначение")
        btn_clear.setMinimumHeight(34)
        btn_clear.clicked.connect(self.clear_current_binding)
        right_v.addWidget(btn_clear)

        right_v.addStretch()
        mid_layout.addWidget(right_box, 2)
        cfg_layout.addLayout(mid_layout)
        tabs.addTab(tab_cfg, "1. Назначение")

        # ==================== ВКЛАДКА 2: ВИЗУАЛИЗАТОР ====================
        tab_vis = QWidget()
        vis_layout = QVBoxLayout(tab_vis)

        self.lbl_status = QLabel("Статус драйвера: ожидание...")
        self.lbl_status.setStyleSheet("font-weight: bold; padding: 4px;")
        vis_layout.addWidget(self.lbl_status)

        self.visualizer = GamepadVisualizerWidget()
        vis_layout.addWidget(self.visualizer, 1)

        self.lbl_axes = QLabel("Левый стик: (128, 128) | Правый стик: (128, 128) | Крестовина: (0, 0)")
        vis_layout.addWidget(self.lbl_axes)

        tabs.addTab(tab_vis, "2. Визуализатор нажатий")

        self.refresh_x11_windows()
        self.update_binding_label()
        self.highlight_assigned_items()

    # -------------------- ОКНА X11 --------------------
    def refresh_x11_windows(self):
        current = self.app_combo.currentText()
        self.app_combo.blockSignals(True)
        self.app_combo.clear()
        self.app_combo.addItem("Default (Рабочий стол)")

        seen = {"Default (Рабочий стол)"}
        try:
            out = subprocess.check_output(["wmctrl", "-lx"], text=True)
            for line in out.splitlines():
                parts = line.split(None, 4)
                if len(parts) >= 3:
                    wm_class = parts[2].split(".")[-1]
                    if wm_class and wm_class not in seen:
                        seen.add(wm_class)
                        self.app_combo.addItem(wm_class)
        except Exception:
            pass

        for prof in self.profiles.keys():
            if prof not in seen:
                self.app_combo.addItem(prof)

        idx = self.app_combo.findText(current)
        if idx >= 0:
            self.app_combo.setCurrentIndex(idx)
        self.app_combo.blockSignals(False)

    def reconnect_gamepad(self):
        if self.gamepad is not None:
            try:
                self.gamepad.close()
            except Exception:
                pass
            self.gamepad = None
        self.auto_bind_driver()
        self.find_gamepad()

    def check_active_x11_window(self):
        if not self.chk_auto_switch.isChecked():
            return
        try:
            win_id = subprocess.check_output(["xdotool", "getactivewindow"], text=True).strip()
            wm_class = subprocess.check_output(["xprop", "-id", win_id, "WM_CLASS"], text=True)
            if '"' in wm_class:
                app_name = wm_class.split('"')[-2]
                if app_name in self.profiles and app_name != self.current_profile:
                    idx = self.app_combo.findText(app_name)
                    if idx >= 0:
                        self.app_combo.setCurrentIndex(idx)
        except Exception:
            pass

    def on_profile_selected(self, name):
        if not name:
            return
        self.current_profile = name
        if name not in self.profiles:
            self.profiles[name] = {}
        self.update_binding_label()
        self.highlight_assigned_items()

    # -------------------- НАЗНАЧЕНИЯ --------------------
    def get_selected_control_code(self):
        row = self.ctrl_list.currentRow()
        return GAMEPAD_CONTROLS[row][0] if row >= 0 else "BTN_0"

    def update_binding_label(self):
        act_row = self.action_list.currentRow()
        if act_row < 0:
            self.lbl_current_bind.setText("Не назначено")
            return

        target_key_code = ACTION_OPTIONS[act_row][1]
        prof = self.profiles.get(self.current_profile, {})
        ctrl_code_to_name = {c: title for c, title in GAMEPAD_CONTROLS}

        assigned_ctrls = []
        for ctrl_code, key_list in prof.items():
            if target_key_code in key_list:
                assigned_ctrls.append(ctrl_code_to_name.get(ctrl_code, ctrl_code))

        if assigned_ctrls:
            self.lbl_current_bind.setText(f"Назначено: {', '.join(assigned_ctrls)}")
        else:
            self.lbl_current_bind.setText("Не назначено")

    def assign_selected_action(self):
        if not self.current_profile:
            return
        act_row = self.action_list.currentRow()
        if act_row < 0:
            return
        key_code = ACTION_OPTIONS[act_row][1]
        code = self.get_selected_control_code()
        prof = self.profiles.setdefault(self.current_profile, {})

        if self.chk_combo_mode.isChecked():
            cur = prof.setdefault(code, [])
            if key_code not in cur:
                cur.append(key_code)
        else:
            prof[code] = [key_code]

        self.save_profiles()
        self.update_binding_label()
        self.highlight_assigned_items()

    def assign_stick_mode(self):
        code = self.get_selected_control_code()
        prof = self.profiles.setdefault(self.current_profile, {})
        if code == "LSTICK_MOUSE":
            prof[code] = ["MOUSE_MOVE"]
        elif code == "RSTICK_SCROLL":
            prof[code] = ["MOUSE_SCROLL"]
        else:
            QMessageBox.information(self, "Подсказка", "Выберите в списке слева Левый или Правый стик.")
            return
        self.save_profiles()
        self.update_binding_label()

    def clear_current_binding(self):
        if not self.current_profile:
            return
        act_row = self.action_list.currentRow()
        if act_row < 0:
            return

        target_key_code = ACTION_OPTIONS[act_row][1]
        prof = self.profiles.setdefault(self.current_profile, {})

        for ctrl_code in list(prof.keys()):
            if target_key_code in prof[ctrl_code]:
                prof[ctrl_code].remove(target_key_code)
                if not prof[ctrl_code]:
                    del prof[ctrl_code]

        self.save_profiles()
        self.update_binding_label()
        self.highlight_assigned_items()

    def load_profiles(self):
        if os.path.exists(PROFILES_FILE):
            try:
                with open(PROFILES_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_profiles(self):
        with open(PROFILES_FILE, "w", encoding="utf-8") as f:
            json.dump(self.profiles, f, ensure_ascii=False, indent=2)

    # -------------------- ЧТЕНИЕ ИЗ ТВОЕГО ДРАЙВЕРА --------------------
    def emit_keys(self, key_list, state):
        for k in key_list:
            if k == "OPEN_OSK" and state == 1:
                subprocess.Popen(["onboard"])
            elif k == "WHEEL_UP" and state == 1:
                self.ui.write(e.EV_REL, e.REL_WHEEL, 1)
            elif k == "WHEEL_DOWN" and state == 1:
                self.ui.write(e.EV_REL, e.REL_WHEEL, -1)
            elif k == "WHEEL_LEFT" and state == 1:
                self.ui.write(e.EV_REL, e.REL_HWHEEL, -1)
            elif k == "WHEEL_RIGHT" and state == 1:
                self.ui.write(e.EV_REL, e.REL_HWHEEL, 1)
            elif hasattr(e, k):
                self.ui.write(e.EV_KEY, getattr(e, k), state)
        self.ui.syn()

    def poll_gamepad(self):
        if self.gamepad is None:
            self.find_gamepad()
            if self.gamepad is None:
                self.lbl_status.setText("Статус: геймпад не найден")
                self.setWindowTitle("Устройство не подключено")
                self.btn_connect.setEnabled(True)
                return

        self.btn_connect.setEnabled(False)
        self.lbl_status.setText(f"Подключено: {self.gamepad.name} ({self.gamepad.path})")
        self.setWindowTitle(f"{self.gamepad.name}")
        prof = self.profiles.get(self.current_profile, {})

        try:
            while True:
                ev = self.gamepad.read_one()
                if ev is None:
                    break

                if ev.type == e.EV_KEY and ev.code in DRIVER_BTN_CODES:
                    idx = DRIVER_BTN_CODES.index(ev.code)
                    self.visualizer.pressed[idx] = bool(ev.value)
                    keys = prof.get(f"BTN_{idx}", [])
                    if keys and ev.value in (0, 1):
                        self.emit_keys(keys, ev.value)

                elif ev.type == e.EV_ABS:
                    if ev.code == e.ABS_X:
                        self.visualizer.lx = ev.value
                    elif ev.code == e.ABS_Y:
                        self.visualizer.ly = ev.value
                    elif ev.code == e.ABS_Z:
                        self.visualizer.ry = ev.value
                    elif ev.code == e.ABS_RZ:
                        self.visualizer.rx = ev.value
                    elif ev.code == e.ABS_HAT0X:
                        prev_x = self.visualizer.hat_x
                        self.visualizer.hat_x = ev.value
                        if prev_x != -1 and ev.value == -1:
                            self.emit_keys(prof.get("HAT_LEFT", []), 1)
                        elif prev_x == -1 and ev.value != -1:
                            self.emit_keys(prof.get("HAT_LEFT", []), 0)
                        if prev_x != 1 and ev.value == 1:
                            self.emit_keys(prof.get("HAT_RIGHT", []), 1)
                        elif prev_x == 1 and ev.value != 1:
                            self.emit_keys(prof.get("HAT_RIGHT", []), 0)
                    elif ev.code == e.ABS_HAT0Y:
                        prev_y = self.visualizer.hat_y
                        self.visualizer.hat_y = ev.value
                        if prev_y != -1 and ev.value == -1:
                            self.emit_keys(prof.get("HAT_UP", []), 1)
                        elif prev_y == -1 and ev.value != -1:
                            self.emit_keys(prof.get("HAT_UP", []), 0)
                        if prev_y != 1 and ev.value == 1:
                            self.emit_keys(prof.get("HAT_DOWN", []), 1)
                        elif prev_y == 1 and ev.value != 1:
                            self.emit_keys(prof.get("HAT_DOWN", []), 0)

        except OSError:
            self.gamepad = None
            self.btn_connect.setEnabled(True)
            return

        # Дискретные события (клавиши клавиатуры / кнопки мыши) при отклонении стиков
        deadzone = 35
        new_stick_dirs = {
            "LSTICK_UP":    (self.visualizer.ly - 128) < -deadzone,
            "LSTICK_DOWN":  (self.visualizer.ly - 128) > deadzone,
            "LSTICK_LEFT":  (self.visualizer.lx - 128) < -deadzone,
            "LSTICK_RIGHT": (self.visualizer.lx - 128) > deadzone,
            "RSTICK_UP":    (self.visualizer.ry - 128) < -deadzone,
            "RSTICK_DOWN":  (self.visualizer.ry - 128) > deadzone,
            "RSTICK_LEFT":  (self.visualizer.rx - 128) < -deadzone,
            "RSTICK_RIGHT": (self.visualizer.rx - 128) > deadzone,
        }
        for s_code, is_active in new_stick_dirs.items():
            if is_active != self.stick_dirs[s_code]:
                self.stick_dirs[s_code] = is_active
                keys = prof.get(s_code, [])
                if keys:
                    self.emit_keys(keys, 1 if is_active else 0)

        # Собираем все активные элементы геймпада для непрерывного движения курсора и скролла
        active_controls = {}
        for i, is_on in enumerate(self.visualizer.pressed):
            if is_on:
                active_controls[f"BTN_{i}"] = 1.0

        if self.visualizer.hat_y == -1:
            active_controls["HAT_UP"] = 1.0
        elif self.visualizer.hat_y == 1:
            active_controls["HAT_DOWN"] = 1.0
        if self.visualizer.hat_x == -1:
            active_controls["HAT_LEFT"] = 1.0
        elif self.visualizer.hat_x == 1:
            active_controls["HAT_RIGHT"] = 1.0

        stick_axes = [
            ("LSTICK_LEFT", "LSTICK_RIGHT", self.visualizer.lx - 128),
            ("LSTICK_UP",   "LSTICK_DOWN",  self.visualizer.ly - 128),
            ("RSTICK_LEFT", "RSTICK_RIGHT", self.visualizer.rx - 128),
            ("RSTICK_UP",   "RSTICK_DOWN",  self.visualizer.ry - 128),
        ]
        for neg_code, pos_code, delta in stick_axes:
            if delta < -14:
                active_controls[neg_code] = min(1.5, abs(delta) / 64.0)
            elif delta > 14:
                active_controls[pos_code] = min(1.5, abs(delta) / 64.0)

        # Непрерывное движение курсора и колеса мыши при удержании
        move_x, move_y, wheel_v, wheel_h = 0.0, 0.0, 0, 0
        for ctrl_code, factor in active_controls.items():
            actions = prof.get(ctrl_code, [])
            speed = 8.0 * factor
            if "CURSOR_LEFT" in actions:
                move_x -= speed
            if "CURSOR_RIGHT" in actions:
                move_x += speed
            if "CURSOR_UP" in actions:
                move_y -= speed
            if "CURSOR_DOWN" in actions:
                move_y += speed
            if "WHEEL_UP" in actions:
                wheel_v = 1
            if "WHEEL_DOWN" in actions:
                wheel_v = -1
            if "WHEEL_LEFT" in actions:
                wheel_h = -1
            if "WHEEL_RIGHT" in actions:
                wheel_h = 1

        need_syn = False
        if int(move_x) != 0 or int(move_y) != 0:
            self.ui.write(e.EV_REL, e.REL_X, int(move_x))
            self.ui.write(e.EV_REL, e.REL_Y, int(move_y))
            need_syn = True

        if wheel_v != 0 or wheel_h != 0:
            self.scroll_tick += 1
            if self.scroll_tick % 6 == 0:
                if wheel_v != 0:
                    self.ui.write(e.EV_REL, e.REL_WHEEL, wheel_v)
                if wheel_h != 0:
                    self.ui.write(e.EV_REL, e.REL_HWHEEL, wheel_h)
                need_syn = True
        else:
            self.scroll_tick = 0

        if need_syn:
            self.ui.syn()

        btn_names = ["1", "2", "3", "4", "R1", "R2", "L1", "L2", "SELECT", "START", "L3", "R3"]
        active_btns = [btn_names[i] for i, is_on in enumerate(self.visualizer.pressed) if is_on]
        btns_str = ", ".join(active_btns) if active_btns else "нет"

        self.visualizer.update()
        self.lbl_axes.setText(
            f"Левый стик: ({self.visualizer.lx}, {self.visualizer.ly}) | "
            f"Правый стик: ({self.visualizer.rx}, {self.visualizer.ry}) | "
            f"Крестик: ({self.visualizer.hat_x}, {self.visualizer.hat_y}) | "
            f"Кнопка: {btns_str}"
        )

if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = GeniusStudioWindow()
    win.show()
    sys.exit(app.exec())
