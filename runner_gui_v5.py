python
import copy
import json
import math
import os
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

try:
    import serial
    import serial.tools.list_ports
    except ImportError:
        serial = None

        try:
            import cv2
            from PIL import Image, ImageTk
        except ImportError:
            cv2 = None
            Image = None
            ImageTk = None


            DEFAULT_CONFIG = {
            "head_type": "auger",
            "cam_dx": 15.0,
            "cam_dy": -12.0,
            "motion": {
            "feed_xy": 3000.0,
            "feed_z": 1200.0,
            "jog_feed": 1500.0,
            "safe_z": 15.0,
            "work_z": 0.5,
            "retract_z": 5.0
            },
            "valves": {
            "auger_pin": 0,
            "pneumatic_pin": 1,
            "purge_time_ms": 1500,
            "pre_delay_ms": 50,
            "post_delay_ms": 100,
            "cmd_on": "M62 P{pin}",
            "cmd_off": "M63 P{pin}"
            },
            "park": {
            "x": 0.0,
            "y": 0.0,
            "z": 25.0
            },
            "brush": {
            "x": 180.0,
            "y": 10.0,
            "z": 1.0,
            "stroke_len": 15.0,
            "passes": 3,
            "feed": 2000.0,
            "auto_clean_interval": 25
            }
            }

            DEFAULT_PRESETS = {
            str(i): {
            "name": f"Preset {i}",
            "time_ms": 80 + i * 20,
            "z_offset": 0.0,
            "retract_z": 4.0,
            "dwell_after_ms": 50
            }
            for i in range(10)
            }


class AffineTransform2D:
    """Аффинное преобразование (поворот, масштаб, перенос) по 2 реперным точкам."""

    def __init__(self):
        self.is_calibrated = False
        self.scale = 1.0
        self.cos_theta = 1.0
        self.sin_theta = 0.0
        self.tx = 0.0
        self.ty = 0.0
        self.angle_deg = 0.0

    def reset(self):
        self.is_calibrated = False
        self.scale = 1.0
        self.cos_theta = 1.0
        self.sin_theta = 0.0
        self.tx = 0.0
        self.ty = 0.0
        self.angle_deg = 0.0

    def calibrate(self, pcb_p1, pcb_p2, mach_p1, mach_p2):
        """
        pcb_p1, pcb_p2: (x, y) в системе координат платы (из файла задания)
        mach_p1, mach_p2: (x, y) реальные машинные координаты СОПЛА (уже с учётом смещения камеры)
        """
        dx_pcb = pcb_p2[0] - pcb_p1[0]
        dy_pcb = pcb_p2[1] - pcb_p1[1]
        dist_pcb = math.hypot(dx_pcb, dy_pcb)

        dx_mach = mach_p2[0] - mach_p1[0]
        dy_mach = mach_p2[1] - mach_p1[1]
        dist_mach = math.hypot(dx_mach, dy_mach)

        if dist_pcb < 1e-6 or dist_mach < 1e-6:
            raise ValueError("Реперные точки совпадают или находятся слишком близко.")

        angle_pcb = math.atan2(dy_pcb, dx_pcb)
        angle_mach = math.atan2(dy_mach, dx_mach)
        theta = angle_mach - angle_pcb

        self.scale = dist_mach / dist_pcb
        self.cos_theta = math.cos(theta)
        self.sin_theta = math.sin(theta)
        self.angle_deg = math.degrees(theta)

        rx1 = self.scale * (pcb_p1[0] * self.cos_theta - pcb_p1[1] * self.sin_theta)
        ry1 = self.scale * (pcb_p1[0] * self.sin_theta + pcb_p1[1] * self.cos_theta)

        self.tx = mach_p1[0] - rx1
        self.ty = mach_p1[1] - ry1
        self.is_calibrated = True

    def transform(self, x, y):
        if not self.is_calibrated:
            return x, y
        nx = self.scale * (x * self.cos_theta - y * self.sin_theta) + self.tx
        ny = self.scale * (x * self.sin_theta + y * self.cos_theta) + self.ty
        return nx, ny


class GrblController:
    """Потокобезопасный драйвер для общения с grblHAL по Serial (115200)."""

    def __init__(self, log_callback, status_callback):
        self.ser = None
        self.connected = False
        self.log = log_callback
        self.on_status = status_callback

        self._rx_thread = None
        self._poll_thread = None
        self._stop_event = threading.Event()
        self._cmd_lock = threading.Lock()
        self._ok_event = threading.Event()
        self._last_error = None

        self.state = "Disconnected"
        self.mpos = [0.0, 0.0, 0.0]
        self.wpos = [0.0, 0.0, 0.0]
        self.wco = [0.0, 0.0, 0.0]

    def connect(self, port, baudrate=115200):
        if serial is None:
            raise RuntimeError("Библиотека pyserial не установлена (pip install pyserial).")
        if self.connected:
            self.disconnect()

            self.ser = serial.Serial(port, baudrate=baudrate, timeout=0.1)
            self.connected = True
            self._stop_event.clear()

            # Мягкий сброс при подключении
            self.ser.write(b"\x18")
            time.sleep(0.3)
            self.ser.reset_input_buffer()

            self._rx_thread = threading.Thread(target=self._read_loop, daemon=True)
            self._rx_thread.start()

            self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
            self._poll_thread.start()
            self.log(f"[SERIAL] Подключено к {port} ({baudrate})")

    def disconnect(self):
        self._stop_event.set()
        self.connected = False
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
            self.state = "Disconnected"
            self.on_status(self.state, self.mpos, self.wpos)
            self.log("[SERIAL] Отключено")

    def _poll_loop(self):
        while not self._stop_event.is_set() and self.connected:
            try:
                if self.ser and self.ser.is_open:
                    self.ser.write(b"?")
                except Exception:
                    pass
                time.sleep(0.25)

    def _read_loop(self):
        while not self._stop_event.is_set() and self.connected:
            try:
                if not self.ser or not self.ser.is_open:
                    break
                raw = self.ser.readline()
                if not raw:
                    continue
                line = raw.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue

                if line.startswith("<") and line.endswith(">"):
                    self._parse_status(line)
                elif line == "ok":
                    self._last_error = None
                    self._ok_event.set()
                elif line.startswith("error:") or line.startswith("ALARM:"):
                    self._last_error = line
                    self._ok_event.set()
                    self.log(f"[GRBL] {line}")
                else:
                    self.log(f"[GRBL] {line}")
                except Exception as e:
                    if self.connected:
                        self.log(f"[SERIAL ERR] {e}")
                        break

    def _parse_status(self, status_line):
        # Пример: <Idle|MPos:0.000,0.000,0.000|FS:0,0>
        content = status_line[1:-1]
        parts = content.split("|")
        if parts:
            self.state = parts[0]
            for part in parts[1:]:
                if part.startswith("MPos:"):
                    coords = [float(v) for v in part[5:].split(",")]
                    if len(coords) >= 3:
                        self.mpos = coords[:3]
                        self.wpos = [self.mpos[i] - self.wco[i] for i in range(3)]
                    elif part.startswith("WPos:"):
                        coords = [float(v) for v in part[5:].split(",")]
                        if len(coords) >= 3:
                            self.wpos = coords[:3]
                            self.mpos = [self.wpos[i] + self.wco[i] for i in range(3)]
                        elif part.startswith("WCO:"):
                            coords = [float(v) for v in part[4:].split(",")]
                            if len(coords) >= 3:
                                self.wco = coords[:3]

                                self.on_status(self.state, self.mpos, self.wpos)

    def send_realtime(self, byte_cmd):
        if self.connected and self.ser and self.ser.is_open:
            self.ser.write(byte_cmd)

    def send_line(self, cmd, wait_ok=True, timeout=30.0):
        if not self.connected or not self.ser or not self.ser.is_open:
            raise RuntimeError("Контроллер не подключен.")

        clean_cmd = cmd.strip()
        if not clean_cmd:
            return

        with self._cmd_lock:
            self._ok_event.clear()
            self._last_error = None
            self.ser.write((clean_cmd + "\n").encode("utf-8"))

            if wait_ok:
                if not self._ok_event.wait(timeout=timeout):
                    raise TimeoutError(f"Таймаут ожидания ответа от grblHAL на команду: {clean_cmd}")
                if self._last_error:
                    raise RuntimeError(f"Ошибка grblHAL ({self._last_error}) на команде: {clean_cmd}")

    def wait_idle(self, timeout=60.0):
        start = time.time()
        self.send_line("G4 P0", wait_ok=True, timeout=timeout)
        while time.time() - start < timeout:
            if not self.connected:
                raise RuntimeError("Соединение потеряно во время ожидания.")
            if self.state.lower().startswith("idle"):
                return
            time.sleep(0.05)
            raise TimeoutError("Превышено время ожидания завершения движения (Idle).")


class PasteDispenserApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Nexus Paste v5 — ЧПУ-дозатор паяльной пасты (grblHAL)")
        self.root.geometry("1420x860")
        self.root.minsize(1240, 760)

        # Пути проекта
        self.script_dir = Path(__file__).resolve().parent
        self.base_dir = self.script_dir.parent
        self.config_path = self.base_dir / "config" / "machine_config.json"

        self.config = self._load_config()
        self.job_data = None
        self.job_filepath = None

        # Состояние привязки реперов (машинные координаты сопла)
        self.fid1_mach = None
        self.fid2_mach = None
        self.affine = AffineTransform2D()

        # Состояние камеры
        self.cap = None
        self.cam_running = False
        self.cam_photo = None

        # Состояние выполнения задания
        self.job_thread = None
        self.job_running = False
        self.job_paused = False
        # Используйте код с осторожностью.
        self.job_stop_flag = False
        self.dispense_counter = 0
        # Очередь логов
        self.log_queue = queue.Queue()
        # Инициализация контроллера
        self.grbl = GrblController(self.enqueue_log, self._on_grbl_status)
        # Переменные интерфейса
        self._init_tk_vars()
        self._build_ui()
        self._load_config_to_vars()
        self._refresh_ports()
        self._populate_presets_tree()
        self.root.after(100, self._process_log_queue)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
    def _init_tk_vars(self):
        self.var_port = tk.StringVar()
        self.var_head_type = tk.StringVar(value=self.config.get("head_type", "auger"))
        self.var_cam_id = tk.StringVar(value="0")
        self.var_cam_btn = tk.StringVar(value="Камера: ВКЛ")
        self.var_conn_btn = tk.StringVar(value="Подключить")
        # Статус координат
        self.var_state = tk.StringVar(value="Disconnected")
        self.var_mpos = tk.StringVar(value="X: 0.000  Y: 0.000  Z: 0.000")
        # Джойстик и смещение камеры
        self.var_jog_step = tk.StringVar(value="1.0")
        self.var_cam_dx = tk.StringVar(value="0.0")
        self.var_cam_dy = tk.StringVar(value="0.0")
        # Статус реперов
        self.var_fid1_status = tk.StringVar(value="FID1: не задан")
        self.var_fid2_status = tk.StringVar(value="FID2: не задан")
        self.var_affine_status = tk.StringVar(value="Привязка: нет (1:1)")
        # Задание и прогресс
        self.var_job_file = tk.StringVar(value="Файл задания не загружен")
        self.var_progress = tk.DoubleVar(value=0.0)
        self.var_progress_text = tk.StringVar(value="0 / 0")
        # Вкладка 2: Настройки движения
        self.var_feed_xy = tk.StringVar()
        self.var_feed_z = tk.StringVar()
        self.var_jog_feed = tk.StringVar()
        self.var_safe_z = tk.StringVar()
        self.var_work_z = tk.StringVar()
        self.var_retract_z = tk.StringVar()
        # Вкладка 2: Клапаны и G-код
        self.var_auger_pin = tk.StringVar()
        self.var_pneumatic_pin = tk.StringVar()
        self.var_purge_time = tk.StringVar()
        self.var_pre_delay = tk.StringVar()
        self.var_post_delay = tk.StringVar()
        self.var_cmd_on = tk.StringVar()
        self.var_cmd_off = tk.StringVar()
        # Вкладка 2: Парковка
        self.var_park_x = tk.StringVar()
        self.var_park_y = tk.StringVar()
        self.var_park_z = tk.StringVar()
        # Вкладка 2: Щётка и автоочистка
        self.var_brush_x = tk.StringVar()
        self.var_brush_y = tk.StringVar()
        self.var_brush_z = tk.StringVar()
        self.var_brush_len = tk.StringVar()
        self.var_brush_passes = tk.StringVar()
        self.var_brush_feed = tk.StringVar()
        self.var_auto_clean = tk.StringVar()
        # =========================================================================
        # КОНФИГУРАЦИЯ JSON
        # =========================================================================
    def _deep_merge(self, base, override):
        result = copy.deepcopy(base)
        for k, v in override.items():
            if isinstance(v, dict) and isinstance(result.get(k), dict):
                result[k] = self._deep_merge(result[k], v)
            else:
                result[k] = v
                return result
    def _load_config(self):
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    return self._deep_merge(DEFAULT_CONFIG, loaded)
            except Exception as e:
                print(f"Ошибка чтения конфига: {e}")
            else:
                self.config_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.config_path, "w", encoding="utf-8") as f:
                    json.dump(DEFAULT_CONFIG, f, indent=4, ensure_ascii=False)
                    return copy.deepcopy(DEFAULT_CONFIG)
    def _load_config_to_vars(self):
        self.var_head_type.set(self.config.get("head_type", "auger"))
        self.var_cam_dx.set(str(self.config.get("cam_dx", 0.0)))
        self.var_cam_dy.set(str(self.config.get("cam_dy", 0.0)))
        m = self.config["motion"]
        self.var_feed_xy.set(str(m["feed_xy"]))
        self.var_feed_z.set(str(m["feed_z"]))
        self.var_jog_feed.set(str(m["jog_feed"]))
        self.var_safe_z.set(str(m["safe_z"]))
        self.var_work_z.set(str(m["work_z"]))
        self.var_retract_z.set(str(m["retract_z"]))
        v = self.config["valves"]
        self.var_auger_pin.set(str(v["auger_pin"]))
        self.var_pneumatic_pin.set(str(v["pneumatic_pin"]))
        self.var_purge_time.set(str(v["purge_time_ms"]))
        self.var_pre_delay.set(str(v["pre_delay_ms"]))
        self.var_post_delay.set(str(v["post_delay_ms"]))
        self.var_cmd_on.set(str(v["cmd_on"]))
        self.var_cmd_off.set(str(v["cmd_off"]))
        p = self.config["park"]
        self.var_park_x.set(str(p["x"]))
        self.var_park_y.set(str(p["y"]))
        self.var_park_z.set(str(p["z"]))
        b = self.config["brush"]
        self.var_brush_x.set(str(b["x"]))
        self.var_brush_y.set(str(b["y"]))
        self.var_brush_z.set(str(b["z"]))
        self.var_brush_len.set(str(b["stroke_len"]))
        self.var_brush_passes.set(str(b["passes"]))
        self.var_brush_feed.set(str(b["feed"]))
        self.var_auto_clean.set(str(b["auto_clean_interval"]))
    def _save_config_from_vars(self):
        try:
            self.config["head_type"] = self.var_head_type.get()
            self.config["cam_dx"] = float(self.var_cam_dx.get())
            self.config["cam_dy"] = float(self.var_cam_dy.get())
            self.config["motion"] = {
            "feed_xy": float(self.var_feed_xy.get()),
            "feed_z": float(self.var_feed_z.get()),
            "jog_feed": float(self.var_jog_feed.get()),
            "safe_z": float(self.var_safe_z.get()),
            "work_z": float(self.var_work_z.get()),
            "retract_z": float(self.var_retract_z.get())
            }
            self.config["valves"] = {
            "auger_pin": int(self.var_auger_pin.get()),
            "pneumatic_pin": int(self.var_pneumatic_pin.get()),
            "purge_time_ms": int(self.var_purge_time.get()),
            "pre_delay_ms": int(self.var_pre_delay.get()),
            "post_delay_ms": int(self.var_post_delay.get()),
            "cmd_on": self.var_cmd_on.get().strip(),
            "cmd_off": self.var_cmd_off.get().strip()
            }
            self.config["park"] = {
            "x": float(self.var_park_x.get()),
            "y": float(self.var_park_y.get()),
            "z": float(self.var_park_z.get())
            }
            self.config["brush"] = {
            "x": float(self.var_brush_x.get()),
            "y": float(self.var_brush_y.get()),
            "z": float(self.var_brush_z.get()),
            "stroke_len": float(self.var_brush_len.get()),
            "passes": int(self.var_brush_passes.get()),
            "feed": float(self.var_brush_feed.get()),
            "auto_clean_interval": int(self.var_auto_clean.get())
            }
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
                self.enqueue_log(f"[CONFIG] Настройки сохранены в {self.config_path}")
                messagebox.showinfo("Сохранение", "Конфигурация успешно сохранена в JSON.")
            except ValueError as e:
                messagebox.showerror("Ошибка ввода", f"Проверьте числовые значения полей:\n{e}")
            except Exception as e:
                messagebox.showerror("Ошибка сохранения", str(e))
                # =========================================================================
                # ПОСТРОЕНИЕ ИНТЕРФЕЙСА
                # =========================================================================
    def _build_ui(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Start.TButton", foreground="white", background="#2e7d32", font=("Segoe UI", 10, "bold"))
        style.map("Start.TButton", background=[("active", "#1b5e20")])
        style.configure("Stop.TButton", foreground="white", background="#c62828", font=("Segoe UI", 10, "bold"))
        style.map("Stop.TButton", background=[("active", "#8e0000")])
        style.configure("Warn.TButton", foreground="black", background="#fbc02d", font=("Segoe UI", 9, "bold"))
        # --- ВЕРХНЯЯ ПАНЕЛЬ ---
        top_bar = ttk.Frame(self.root, padding=(8, 6))
        top_bar.pack(side=tk.TOP, fill=tk.X)
        ttk.Label(top_bar, text="COM-порт:").pack(side=tk.LEFT, padx=(0, 4))
        self.combo_port = ttk.Combobox(top_bar, textvariable=self.var_port, width=12, state="readonly")
        self.combo_port.pack(side=tk.LEFT, padx=2)
        ttk.Button(top_bar, text="↻", width=3, command=self._refresh_ports).pack(side=tk.LEFT, padx=2)
        ttk.Button(top_bar, textvariable=self.var_conn_btn, width=12, command=self._toggle_connection).pack(side=tk.LEFT, padx=(2, 12))
        ttk.Separator(top_bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=6)
        ttk.Label(top_bar, text="Голова:").pack(side=tk.LEFT, padx=(6, 4))
        combo_head = ttk.Combobox(top_bar, textvariable=self.var_head_type, values=["auger", "pneumatic"], width=11, state="readonly")
        combo_head.pack(side=tk.LEFT, padx=2)
        combo_head.bind("<>", lambda e: self._on_head_changed())
        ttk.Separator(top_bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=6)
        ttk.Label(top_bar, text="USB-камера ID:").pack(side=tk.LEFT, padx=(6, 4))
        ttk.Combobox(top_bar, textvariable=self.var_cam_id, values=["0", "1", "2"], width=4, state="readonly").pack(side=tk.LEFT, padx=2)
        ttk.Button(top_bar, textvariable=self.var_cam_btn, width=13, command=self._toggle_camera).pack(side=tk.LEFT, padx=(2, 12))
        ttk.Separator(top_bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=6)
        ttk.Button(top_bar, text="Парковка", command=self._action_park).pack(side=tk.LEFT, padx=4)
        ttk.Button(top_bar, text="Щётка (Очистка)", command=self._action_brush).pack(side=tk.LEFT, padx=4)
        ttk.Button(top_bar, text="Открыть dispense_job.json", command=self._open_job_file).pack(side=tk.LEFT, padx=4)
        # Статус справа в верхней панели
        status_frame = ttk.Frame(top_bar)
        status_frame.pack(side=tk.RIGHT, padx=4)
        ttk.Label(status_frame, textvariable=self.var_state, font=("Consolas", 10, "bold"), foreground="#1565c0").pack(anchor=tk.E)
        ttk.Label(status_frame, textvariable=self.var_mpos, font=("Consolas", 9)).pack(anchor=tk.E)
        # --- ВКЛАДКИ (NOTEBOOK) ---
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))
        self.tab_main = ttk.Frame(self.notebook, padding=6)
        self.tab_settings = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.tab_main, text="  Пульт и Камера  ")
        self.notebook.add(self.tab_settings, text="  Настройки движения, Клапаны, Парковка и Щётка  ")
        self._build_tab_main()
        self._build_tab_settings()
    def _build_tab_main(self):
        self.tab_main.columnconfigure(0, weight=0, minsize=310)
        self.tab_main.columnconfigure(1, weight=1, minsize=500)
        self.tab_main.columnconfigure(2, weight=0, minsize=390)
        self.tab_main.rowconfigure(0, weight=1)
        # ==================== ЛЕВАЯ КОЛОНКА: ДЖОЙСТИК И РЕПЕРЫ ====================
        left_panel = ttk.Frame(self.tab_main)
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        # Блок ручного управления
        jog_box = ttk.LabelFrame(left_panel, text="Ручное управление (Jog)", padding=8)
        jog_box.pack(fill=tk.X, pady=(0, 8))
        step_row = ttk.Frame(jog_box)
        step_row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(step_row, text="Шаг (мм):").pack(side=tk.LEFT)
        for st in ["0.05", "0.1", "1.0", "5.0", "10.0"]:
            ttk.Radiobutton(step_row, text=st, variable=self.var_jog_step, value=st).pack(side=tk.LEFT, padx=3)
            grid_frame = ttk.Frame(jog_box)
            grid_frame.pack(pady=4)
            btn_w = 6
            ttk.Button(grid_frame, text="Y+", width=btn_w, command=lambda: self._jog("Y", 1)).grid(row=0, column=1, padx=3, pady=3)
            ttk.Button(grid_frame, text="Z+", width=btn_w, command=lambda: self._jog("Z", 1)).grid(row=0, column=3, padx=(14, 3), pady=3)
            ttk.Button(grid_frame, text="X-", width=btn_w, command=lambda: self._jog("X", -1)).grid(row=1, column=0, padx=3, pady=3)
            ttk.Button(grid_frame, text="HOME $H", width=btn_w + 1, command=self._action_home).grid(row=1, column=1, padx=3, pady=3)
            ttk.Button(grid_frame, text="X+", width=btn_w, command=lambda: self._jog("X", 1)).grid(row=1, column=2, padx=3, pady=3)
            ttk.Button(grid_frame, text="Y-", width=btn_w, command=lambda: self._jog("Y", -1)).grid(row=2, column=1, padx=3, pady=3)
            ttk.Button(grid_frame, text="Z-", width=btn_w, command=lambda: self._jog("Z", -1)).grid(row=2, column=3, padx=(14, 3), pady=3)
            purge_row = ttk.Frame(jog_box)
            purge_row.pack(fill=tk.X, pady=(8, 0))
            ttk.Button(purge_row, text="Purge (Продувка / Сброс капли)", command=self._action_purge).pack(fill=tk.X)
            # Блок смещения камеры и реперов
            fid_box = ttk.LabelFrame(left_panel, text="Камера и Привязка по реперам (FID)", padding=8)
            fid_box.pack(fill=tk.X, pady=(0, 8))
            off_grid = ttk.Frame(fid_box)
            off_grid.pack(fill=tk.X, pady=(0, 6))
            ttk.Label(off_grid, text="Смещение cam_dx (мм):").grid(row=0, column=0, sticky="w", pady=2)
            ttk.Entry(off_grid, textvariable=self.var_cam_dx, width=10).grid(row=0, column=1, padx=6, pady=2)
            ttk.Label(off_grid, text="Смещение cam_dy (мм):").grid(row=1, column=0, sticky="w", pady=2)
            ttk.Entry(off_grid, textvariable=self.var_cam_dy, width=10).grid(row=1, column=1, padx=6, pady=2)
            ttk.Button(fid_box, text="Перекрестие → Сопло (учесть offset)", command=self._move_nozzle_to_camera).pack(fill=tk.X, pady=(2, 8))
            ttk.Button(fid_box, text="Зафиксировать FID1 (по центру камеры)", command=lambda: self._capture_fiducial(1)).pack(fill=tk.X, pady=2)
            ttk.Label(fid_box, textvariable=self.var_fid1_status, font=("Consolas", 8), foreground="#333").pack(anchor="w", padx=4)
            ttk.Button(fid_box, text="Зафиксировать FID2 (по центру камеры)", command=lambda: self._capture_fiducial(2)).pack(fill=tk.X, pady=(6, 2))
            ttk.Label(fid_box, textvariable=self.var_fid2_status, font=("Consolas", 8), foreground="#333").pack(anchor="w", padx=4)
            ttk.Separator(fid_box, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=8)
            ttk.Label(fid_box, textvariable=self.var_affine_status, font=("Segoe UI", 9, "bold"), foreground="#00695c").pack(anchor="w")
            ttk.Button(fid_box, text="Сбросить привязку реперов", command=self._reset_fiducials).pack(fill=tk.X, pady=(6, 0))
            # Информация о файле задания
            job_info_box = ttk.LabelFrame(left_panel, text="Текущее задание", padding=8)
            job_info_box.pack(fill=tk.BOTH, expand=True)
            ttk.Label(job_info_box, textvariable=self.var_job_file, wraplength=280, justify=tk.LEFT).pack(anchor="w")
            # ==================== ЦЕНТРАЛЬНАЯ КОЛОНКА: ВИДЕО С КАМЕРЫ ====================
            center_panel = ttk.LabelFrame(self.tab_main, text="Живое видео с USB-камеры", padding=4)
            center_panel.grid(row=0, column=1, sticky="nsew", padx=4)
            self.video_label = ttk.Label(center_panel, text="Камера выключена\nНажмите «Камера: ВКЛ» на верхней панели", anchor="center", background="#1e1e1e", foreground="#aaaaaa")
            self.video_label.pack(fill=tk.BOTH, expand=True)
            # ==================== ПРАВАЯ КОЛОНКА: ПРЕСЕТЫ, УПРАВЛЕНИЕ, ЛОГ ====================
            right_panel = ttk.Frame(self.tab_main)
            right_panel.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
            right_panel.rowconfigure(0, weight=1)
            right_panel.rowconfigure(2, weight=1)
            right_panel.columnconfigure(0, weight=1)
            # Таблица пресетов (Treeview)
            preset_box = ttk.LabelFrame(right_panel, text="Пресеты дозирования (0–9) [Двойной клик — ред.]", padding=6)
            preset_box.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
            cols = ("id", "name", "time_ms", "z_offset", "retract_z")
            self.tree_presets = ttk.Treeview(preset_box, columns=cols, show="headings", height=10)
            self.tree_presets.heading("id", text="ID")
            self.tree_presets.heading("name", text="Название")
            self.tree_presets.heading("time_ms", text="Время (мс)")
            self.tree_presets.heading("z_offset", text="Z смещ.")
            self.tree_presets.heading("retract_z", text="Подъём Z")
            self.tree_presets.column("id", width=32, anchor="center")
            self.tree_presets.column("name", width=110, anchor="w")
            self.tree_presets.column("time_ms", width=75, anchor="center")
            self.tree_presets.column("z_offset", width=65, anchor="center")
            self.tree_presets.column("retract_z", width=65, anchor="center")
            self.tree_presets.pack(fill=tk.BOTH, expand=True)
            self.tree_presets.bind("", self._on_preset_double_click)
            # Панель управления циклом
            ctrl_box = ttk.LabelFrame(right_panel, text="Выполнение задания", padding=8)
            ctrl_box.grid(row=1, column=0, sticky="ew", pady=(0, 6))
            btn_row = ttk.Frame(ctrl_box)
            btn_row.pack(fill=tk.X, pady=(0, 6))
            ttk.Button(btn_row, text="Dry Run", width=9, command=lambda: self._start_job(dry_run=True)).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)
            ttk.Button(btn_row, text="СТАРТ", style="Start.TButton", width=10, command=lambda: self._start_job(dry_run=False)).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)
            ttk.Button(btn_row, text="Пауза", style="Warn.TButton", width=8, command=self._pause_resume_job).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)
            ttk.Button(btn_row, text="СТОП", style="Stop.TButton", width=8, command=self._stop_job).pack(side=tk.LEFT, padx=2, expand=True, fill=tk.X)
            prog_row = ttk.Frame(ctrl_box)
            prog_row.pack(fill=tk.X)
            self.progress_bar = ttk.Progressbar(prog_row, variable=self.var_progress, maximum=100)
            self.progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
            ttk.Label(prog_row, textvariable=self.var_progress_text, width=10, anchor="e").pack(side=tk.RIGHT)
            # Лог событий
            log_box = ttk.LabelFrame(right_panel, text="Лог работы", padding=4)
            log_box.grid(row=2, column=0, sticky="nsew")
            self.txt_log = tk.Text(log_box, height=10, wrap=tk.WORD, font=("Consolas", 8), state=tk.DISABLED, bg="#f8f9fa")
            scroll_log = ttk.Scrollbar(log_box, command=self.txt_log.yview)
            self.txt_log.configure(yscrollcommand=scroll_log.set)
            self.txt_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            scroll_log.pack(side=tk.RIGHT, fill=tk.Y)
    def _build_tab_settings(self):
        container = ttk.Frame(self.tab_settings)
        container.pack(fill=tk.BOTH, expand=True)
        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        # --- ГРУППА 1: Параметры движения и высот ---
        motion_frame = ttk.LabelFrame(container, text="Скорости и высоты (Motion)", padding=12)
        motion_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 8))
        motion_fields = [
        ("Скорость перемещения XY (feed_xy, мм/мин):", self.var_feed_xy),
        ("Скорость опускания/подъёма Z (feed_z, мм/мин):", self.var_feed_z),
        ("Скорость ручного джойстика (jog_feed, мм/мин):", self.var_jog_feed),
        ("Безопасная высота переездов (safe_z, мм):", self.var_safe_z),
        ("Рабочая высота дозирования (work_z, мм):", self.var_work_z),
        ("Высота отрыва капли по умолчанию (retract_z, мм):", self.var_retract_z),
        ]
        for idx, (label_text, var) in enumerate(motion_fields):
            ttk.Label(motion_frame, text=label_text).grid(row=idx, column=0, sticky="w", pady=4)
            ttk.Entry(motion_frame, textvariable=var, width=16).grid(row=idx, column=1, sticky="e", padx=(12, 0), pady=4)
            # --- ГРУППА 2: Настройки клапанов и G-код ---
            valve_frame = ttk.LabelFrame(container, text="Клапаны и G-код команды (grblHAL M62/M63)", padding=12)
            valve_frame.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 8))
            valve_fields = [
            ("Выходной пин шнека (auger_pin, P#):", self.var_auger_pin),
            ("Выходной пин пневмоклапана (pneumatic_pin, P#):", self.var_pneumatic_pin),
            ("Длительность продувки Purge (мс):", self.var_purge_time),
            ("Задержка перед включением клапана (pre_delay_ms):", self.var_pre_delay),
            ("Задержка после выключения (post_delay_ms):", self.var_post_delay),
            ("Шаблон команды ВКЛ (cmd_on):", self.var_cmd_on),
            ("Шаблон команды ВЫКЛ (cmd_off):", self.var_cmd_off),
            ]
            for idx, (label_text, var) in enumerate(valve_fields):
                ttk.Label(valve_frame, text=label_text).grid(row=idx, column=0, sticky="w", pady=4)
                ttk.Entry(valve_frame, textvariable=var, width=18).grid(row=idx, column=1, sticky="e", padx=(12, 0), pady=4)
                # --- ГРУППА 3: Координаты парковки ---
                park_frame = ttk.LabelFrame(container, text="Позиция парковки (Park)", padding=12)
                park_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(0, 8))
                park_fields = [
                ("Координата парковки X (мм):", self.var_park_x),
                ("Координата парковки Y (мм):", self.var_park_y),
                ("Координата парковки Z (мм):", self.var_park_z),
                ]
                for idx, (label_text, var) in enumerate(park_fields):
                    ttk.Label(park_frame, text=label_text).grid(row=idx, column=0, sticky="w", pady=4)
                    ttk.Entry(park_frame, textvariable=var, width=16).grid(row=idx, column=1, sticky="e", padx=(12, 0), pady=4)
                    # --- ГРУППА 4: Щётка и автоочистка ---
                    brush_frame = ttk.LabelFrame(container, text="Щётка очистки сопла и Автоочистка (Brush)", padding=12)
                    brush_frame.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(0, 8))
                    brush_fields = [
                    ("Начало щётки X (мм):", self.var_brush_x),
                    ("Начало щётки Y (мм):", self.var_brush_y),
                    ("Высота чистки по Z (мм):", self.var_brush_z),
                    ("Длина прохода по X (stroke_len, мм):", self.var_brush_len),
                    ("Количество проходов (passes):", self.var_brush_passes),
                    ("Скорость чистки (feed, мм/мин):", self.var_brush_feed),
                    ("Автоочистка каждые N точек (0 = выкл):", self.var_auto_clean),
                    ]
                    for idx, (label_text, var) in enumerate(brush_fields):
                        ttk.Label(brush_frame, text=label_text).grid(row=idx, column=0, sticky="w", pady=4)
                        ttk.Entry(brush_frame, textvariable=var, width=16).grid(row=idx, column=1, sticky="e", padx=(12, 0), pady=4)
                        # --- НИЖНЯЯ КНОПКА СОХРАНЕНИЯ ---
                        bottom_bar = ttk.Frame(self.tab_settings, padding=(0, 8))
                        bottom_bar.pack(fill=tk.X)
                        ttk.Label(bottom_bar, text=f"Файл конфигурации: {self.config_path}", foreground="#555").pack(side=tk.LEFT)
                        ttk.Button(bottom_bar, text="Сохранить настройки в machine_config.json", style="Start.TButton", command=self._save_config_from_vars).pack(side=tk.RIGHT)
                        # =========================================================================
                        # ЛОГИРОВАНИЕ И СТАТУСЫ
                        # =========================================================================
    def enqueue_log(self, msg):
        timestamp = time.strftime("%H:%M:%S")
        self.log_queue.put(f"[{timestamp}] {msg}")
    def _process_log_queue(self):
        try:
            while True:
                line = self.log_queue.get_nowait()
                self.txt_log.configure(state=tk.NORMAL)
                self.txt_log.insert(tk.END, line + "\n")
                self.txt_log.see(tk.END)
                self.txt_log.configure(state=tk.DISABLED)
            except queue.Empty:
                pass
            self.root.after(100, self._process_log_queue)
    def _on_grbl_status(self, state, mpos, wpos):
        self.root.after(0, lambda: self._update_status_labels(state, mpos))
    def _update_status_labels(self, state, mpos):
        self.var_state.set(state)
        self.var_mpos.set(f"X: {mpos[0]:.3f}  Y: {mpos[1]:.3f}  Z: {mpos[2]:.3f}")
        # =========================================================================
        # УПРАВЛЕНИЕ ПОДКЛЮЧЕНИЕМ И КАМЕРОЙ
        # =========================================================================
    def _refresh_ports(self):
        if serial is None:
            self.combo_port["values"] = ["NO_PYSERIAL"]
            return
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.combo_port["values"] = ports
        if ports and not self.var_port.get():
            self.var_port.set(ports[0])
    def _toggle_connection(self):
        if self.grbl.connected:
            self.grbl.disconnect()
            self.var_conn_btn.set("Подключить")
        else:
            port = self.var_port.get()
            if not port:
                messagebox.showwarning("COM-порт", "Выберите COM-порт контроллера.")
                return
            try:
                self.grbl.connect(port, 115200)
                self.var_conn_btn.set("Отключить")
            except Exception as e:
                messagebox.showerror("Ошибка подключения", str(e))
    def _on_head_changed(self):
        head = self.var_head_type.get()
        self.config["head_type"] = head
        self.enqueue_log(f"[HEAD] Выбран тип головы: {head}")
    def _toggle_camera(self):
        if self.cam_running:
            self._stop_camera()
        else:
            self._start_camera()
    def _start_camera(self):
        if cv2 is None or ImageTk is None:
            messagebox.showerror("Ошибка библиотек", "Установите opencv-python и pillow:\npip install opencv-python pillow")
            return
        cam_idx = int(self.var_cam_id.get())
        self.cap = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(cam_idx)
        if not self.cap or not self.cap.isOpened():
            self.cap = None
            messagebox.showerror("Камера", f"Не удалось открыть USB-камеру с ID {cam_idx}")
            return
        self.cam_running = True
        self.var_cam_btn.set("Камера: ВЫКЛ")
        self.enqueue_log(f"[CAM] Камера ID {cam_idx} запущена")
        self._update_camera_frame()
    def _stop_camera(self):
        self.cam_running = False
        if self.cap:
            self.cap.release()
            self.cap = None
            self.var_cam_btn.set("Камера: ВКЛ")
            self.video_label.configure(image="", text="Камера выключена")
            self.enqueue_log("[CAM] Камера остановлена")
    def _update_camera_frame(self):
        if not self.cam_running or not self.cap:
            return
        ret, frame = self.cap.read()
        if ret:
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            lbl_w = max(self.video_label.winfo_width(), 320)
            lbl_h = max(self.video_label.winfo_height(), 240)
            h, w, _ = frame_rgb.shape
            scale = min(lbl_w / w, lbl_h / h)
            new_w, new_h = int(w * scale), int(h * scale)
            resized = cv2.resize(frame_rgb, (new_w, new_h), interpolation=cv2.INTER_AREA)
            # Отрисовка оптического перекрестия по центру кадра
            cx, cy = new_w // 2, new_h // 2
            color = (0, 255, 0)
            cv2.line(resized, (0, cy), (new_w, cy), color, 1)
            cv2.line(resized, (cx, 0), (cx, new_h), color, 1)
            cv2.circle(resized, (cx, cy), 22, color, 1)
            cv2.circle(resized, (cx, cy), 3, (255, 50, 50), -1)
            img = Image.fromarray(resized)
            self.cam_photo = ImageTk.PhotoImage(image=img)
            self.video_label.configure(image=self.cam_photo, text="")
            self.root.after(30, self._update_camera_frame)
            # =========================================================================
            # РУЧНОЕ УПРАВЛЕНИЕ, ПАРКОВКА, ЩЁТКА И PURGE
            # =========================================================================
    def _run_async(self, func, *args):
        threading.Thread(target=self._safe_exec, args=(func, *args), daemon=True).start()
    def _safe_exec(self, func, *args):
        try:
            func(*args)
        except Exception as e:
            self.enqueue_log(f"[ERR] {e}")
    def _jog(self, axis, direction):
        if not self.grbl.connected:
            self.enqueue_log("[WARN] Контроллер не подключен.")
            return
        step = float(self.var_jog_step.get()) * direction
        feed = float(self.var_jog_feed.get())
        cmd = f"$J=G91 G21 {axis}{step:.4f} F{feed:.1f}"
        self._run_async(self.grbl.send_line, cmd, True)
    def _action_home(self):
        if not self.grbl.connected:
            self.enqueue_log("[WARN] Контроллер не подключен.")
            return
        self.enqueue_log("[CMD] Запуск поиска дома ($H)...")
        self._run_async(self.grbl.send_line, "$H", True, 60.0)
    def _action_park(self):
        if not self.grbl.connected:
            self.enqueue_log("[WARN] Контроллер не подключен.")
            return
    def task():
        px = float(self.var_park_x.get())
        py = float(self.var_park_y.get())
        pz = float(self.var_park_z.get())
        safe_z = float(self.var_safe_z.get())
        f_xy = float(self.var_feed_xy.get())
        f_z = float(self.var_feed_z.get())
        self.enqueue_log(f"[PARK] Переезд на парковку X{px} Y{py} Z{pz}")
        self.grbl.send_line("G90 G21")
        self.grbl.send_line(f"G1 Z{max(safe_z, pz):.3f} F{f_z:.1f}")
        self.grbl.send_line(f"G1 X{px:.3f} Y{py:.3f} F{f_xy:.1f}")
        self.grbl.send_line(f"G1 Z{pz:.3f} F{f_z:.1f}")
        self.grbl.wait_idle()
        self.enqueue_log("[PARK] Парковка завершена.")
        self._run_async(task)
    def _action_brush(self):
        if not self.grbl.connected:
            self.enqueue_log("[WARN] Контроллер не подключен.")
            return
        self._run_async(self._execute_brush_cycle)
    def _execute_brush_cycle(self):
        bx = float(self.var_brush_x.get())
        by = float(self.var_brush_y.get())
        bz = float(self.var_brush_z.get())
        length = float(self.var_brush_len.get())
        passes = int(self.var_brush_passes.get())
    b_feed = float(self.var_brush_feed.get())
    safe_z = float(self.var_safe_z.get())
    f_xy = float(self.var_feed_xy.get())
    f_z = float(self.var_feed_z.get())
    self.enqueue_log(f"[BRUSH] Очистка сопла на щётке ({passes} проходов)...")
    self.grbl.send_line("G90 G21")
    self.grbl.send_line(f"G1 Z{safe_z:.3f} F{f_z:.1f}")
    self.grbl.send_line(f"G1 X{bx:.3f} Y{by:.3f} F{f_xy:.1f}")
    self.grbl.send_line(f"G1 Z{bz:.3f} F{f_z:.1f}")
    for _ in range(passes):
        self.grbl.send_line(f"G1 X{bx + length:.3f} F{b_feed:.1f}")
        self.grbl.send_line(f"G1 X{bx:.3f} F{b_feed:.1f}")
        self.grbl.send_line(f"G1 Z{safe_z:.3f} F{f_z:.1f}")
        self.grbl.wait_idle()
        self.enqueue_log("[BRUSH] Очистка завершена.")
    def _get_valve_commands(self):
        head = self.var_head_type.get()
        pin = int(self.var_auger_pin.get()) if head == "auger" else int(self.var_pneumatic_pin.get())
        cmd_on = self.var_cmd_on.get().format(pin=pin)
        cmd_off = self.var_cmd_off.get().format(pin=pin)
        return cmd_on, cmd_off
    def _action_purge(self):
        if not self.grbl.connected:
            self.enqueue_log("[WARN] Контроллер не подключен.")
            return
    def task():
        purge_ms = int(self.var_purge_time.get())
        cmd_on, cmd_off = self._get_valve_commands()
        self.enqueue_log(f"[PURGE] Продувка ({self.var_head_type.get()}) {purge_ms} мс...")
        self.grbl.send_line(cmd_on)
        self.grbl.send_line(f"G4 P{purge_ms / 1000.0:.3f}")
        self.grbl.send_line(cmd_off)
        self.grbl.wait_idle()
        self.enqueue_log("[PURGE] Продувка завершена.")
        self._run_async(task)
    def _move_nozzle_to_camera(self):
        if not self.grbl.connected:
            self.enqueue_log("[WARN] Контроллер не подключен.")
            return
        dx = float(self.var_cam_dx.get())
        dy = float(self.var_cam_dy.get())
        feed = float(self.var_jog_feed.get())
        # Если камера смотрит в точку (X_cam, Y_cam), то сопло находится на (X_cam - dx, Y_cam - dy)
        # Чтобы подвести сопло в центр кадра, сдвигаемся на (-dx, -dy)
        cmd = f"$J=G91 G21 X{-dx:.4f} Y{-dy:.4f} F{feed:.1f}"
        self.enqueue_log(f"[OFFSET] Подвод сопла в точку прицеливания камеры (dX={-dx}, dY={-dy})")
        self._run_async(self.grbl.send_line, cmd, True)
        # =========================================================================
        # ЗАГРУЗКА ЗАДАНИЯ И ПРИВЯЗКА РЕПЕРОВ
        # =========================================================================
    def _open_job_file(self):
        initial_dir = str(self.base_dir) if self.base_dir.exists() else os.getcwd()
        filepath = filedialog.askopenfilename(
        title="Выберите файл задания dispense_job.json",
        initialdir=initial_dir,
        filetypes=[("JSON files", ".json"), ("All files", ".*")]
        )
        if not filepath:
            return
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "tasks" not in data or not isinstance(data["tasks"], list):
                    raise ValueError("В файле задания отсутствует массив 'tasks'.")
                self.job_data = data
                self.job_filepath = filepath
                self._reset_fiducials()
                # Загрузка пресетов из задания, если они есть
                if "presets" in data and isinstance(data["presets"], dict):
                    self._populate_presets_tree(data["presets"])
                else:
                    self._populate_presets_tree()
                    fids = data.get("fiducials", [])
                    tasks_count = len(data["tasks"])
                    self.var_job_file.set(
                    f"Файл: {os.path.basename(filepath)}\n"
                    f"Реперов в файле: {len(fids)}\n"
                    f"Точек дозирования: {tasks_count}"
                    )
                    self.var_progress.set(0)
                    self.var_progress_text.set(f"0 / {tasks_count}")
                    self.enqueue_log(f"[JOB] Загружено задание: {filepath} (точек: {tasks_count}, реперов: {len(fids)})")
                except Exception as e:
                    messagebox.showerror("Ошибка чтения задания", str(e))
    def _capture_fiducial(self, index):
        if not self.job_data:
            messagebox.showwarning("Нет задания", "Сначала откройте файл dispense_job.json.")
            return
        fids = self.job_data.get("fiducials", [])
        if len(fids) < 2:
            messagebox.showwarning("Реперы", "В загруженном файле задания меньше 2 реперных точек (fiducials).")
            return
        cam_dx = float(self.var_cam_dx.get())
        cam_dy = float(self.var_cam_dy.get())
        # Камера наведена на репер -> машинные координаты сопла в этой точке = MPos_cam - cam_offset
        nozzle_x = self.grbl.mpos[0] - cam_dx
        nozzle_y = self.grbl.mpos[1] - cam_dy
        if index == 1:
            self.fid1_mach = (nozzle_x, nozzle_y)
            self.var_fid1_status.set(f"FID1 (сопло): X={nozzle_x:.3f}, Y={nozzle_y:.3f}")
            self.enqueue_log(f"[FID1] Зафиксирован: X={nozzle_x:.3f}, Y={nozzle_y:.3f}")
        else:
            self.fid2_mach = (nozzle_x, nozzle_y)
            self.var_fid2_status.set(f"FID2 (сопло): X={nozzle_x:.3f}, Y={nozzle_y:.3f}")
            self.enqueue_log(f"[FID2] Зафиксирован: X={nozzle_x:.3f}, Y={nozzle_y:.3f}")
            if self.fid1_mach and self.fid2_mach:
                try:
                    pcb_p1 = (float(fids[0]["x"]), float(fids[0]["y"]))
                    pcb_p2 = (float(fids[1]["x"]), float(fids[1]["y"]))
                    self.affine.calibrate(pcb_p1, pcb_p2, self.fid1_mach, self.fid2_mach)
                    self.var_affine_status.set(
                    f"Привязка ОК: угол {self.affine.angle_deg:+.3f}°, масштаб {self.affine.scale:.4f}"
                    )
                    self.enqueue_log(
                    f"[AFFINE] Калибровка выполнена: угол={self.affine.angle_deg:.3f}°, "
                    f"масштаб={self.affine.scale:.5f}, сдвиг=({self.affine.tx:.3f}, {self.affine.ty:.3f})"
                    )
                except Exception as e:
                    self.affine.reset()
                    self.var_affine_status.set("Ошибка калибровки реперов!")
                    messagebox.showerror("Ошибка калибровки", str(e))
    def _reset_fiducials(self):
        self.fid1_mach = None
        self.fid2_mach = None
        self.affine.reset()
        self.var_fid1_status.set("FID1: не задан")
        self.var_fid2_status.set("FID2: не задан")
        self.var_affine_status.set("Привязка: нет (1:1)")
        self.enqueue_log("[FID] Привязка реперов сброшена.")
        # =========================================================================
        # ТАБЛИЦА ПРЕСЕТОВ (0–9)
        # =========================================================================
    def _populate_presets_tree(self, custom_presets=None):
        for item in self.tree_presets.get_children():
            self.tree_presets.delete(item)
            source = copy.deepcopy(DEFAULT_PRESETS)
            if custom_presets:
                for k, v in custom_presets.items():
                    if str(k) in source and isinstance(v, dict):
                        source[str(k)].update(v)
                        for idx in range(10):
                            key = str(idx)
                            p = source[key]
                            self.tree_presets.insert(
                            "",
                            tk.END,
                            iid=key,
                            values=(key, p.get("name", f"Preset {idx}"), p.get("time_ms", 100), p.get("z_offset", 0.0), p.get("retract_z", 4.0))
                            )
    def _get_current_presets_dict(self):
        presets = {}
        for item_id in self.tree_presets.get_children():
            vals = self.tree_presets.item(item_id, "values")
            presets[str(vals[0])] = {
            "name": str(vals[1]),
            "time_ms": int(float(vals[2])),
            "z_offset": float(vals[3]),
            "retract_z": float(vals[4])
            }
            return presets
    def _on_preset_double_click(self, event):
        selected = self.tree_presets.selection()
        if not selected:
            return
        item_id = selected[0]
        vals = list(self.tree_presets.item(item_id, "values"))
        new_time = simpledialog.askinteger(
        f"Пресет {vals[0]} ({vals[1]})",
        "Время дозирования (мс):",
        initialvalue=int(float(vals[2])),
        minvalue=1,
        maxvalue=60000,
        parent=self.root
        )
        if new_time is None:
            return
        new_z_off = simpledialog.askfloat(
        f"Пресет {vals[0]} ({vals[1]})",
        "Смещение по Z относительно work_z (мм):",
        initialvalue=float(vals[3]),
        minvalue=-50.0,
        maxvalue=50.0,
        parent=self.root
        )
        if new_z_off is None:
            return
        new_retract = simpledialog.askfloat(
        f"Пресет {vals[0]} ({vals[1]})",
        "Высота подъёма после точки (retract_z, мм):",
        initialvalue=float(vals[4]),
        minvalue=0.1,
        maxvalue=100.0,
        parent=self.root
        )
        if new_retract is None:
            return
        vals[2] = new_time
        vals[3] = round(new_z_off, 3)
        vals[4] = round(new_retract, 3)
        self.tree_presets.item(item_id, values=vals)
        self.enqueue_log(f"[PRESET] Обновлён пресет #{vals[0]}: {new_time} мс, Z_off={vals[3]}, Retract={vals[4]}")
        # =========================================================================
        # ЦИКЛ ВЫПОЛНЕНИЯ ЗАДАНИЯ (DRY RUN / СТАРТ / ПАУЗА / СТОП)
        # =========================================================================
    def _start_job(self, dry_run=False):
        if self.job_running:
            messagebox.showinfo("Выполнение", "Задание уже выполняется.")
            return
        if not self.job_data or not self.job_data.get("tasks"):
            messagebox.showwarning("Нет задания", "Сначала загрузите файл dispense_job.json.")
            return
        if not self.grbl.connected:
            messagebox.showwarning("Нет подключения", "Подключите контроллер grblHAL по COM-порту.")
            return
        if not self.affine.is_calibrated and self.job_data.get("fiducials"):
            ans = messagebox.askyesno(
            "Реперы не привязаны",
            "Реперные точки FID1/FID2 не зафиксированы. Выполнять в координатах 1:1 без поворота и сдвига?"
            )
            if not ans:
                return
            self.job_running = True
            self.job_paused = False
            self.job_stop_flag = False
            self.dispense_counter = 0
            self.job_thread = threading.Thread(target=self._job_worker, args=(dry_run,), daemon=True)
            self.job_thread.start()
    def _pause_resume_job(self):
        if not self.job_running:
            return
        if not self.job_paused:
            self.job_paused = True
            self.grbl.send_realtime(b"!")
            self.enqueue_log("[JOB] ПАУЗА (Feed Hold)")
        else:
            self.job_paused = False
            self.grbl.send_realtime(b"~")
            self.enqueue_log("[JOB] ВОЗОБНОВЛЕНИЕ (Cycle Start)")
    def _stop_job(self):
        if not self.job_running:
            return
        self.job_stop_flag = True
        self.job_paused = False
        # Мягкий сброс grblHAL для немедленной остановки и отключения выходов M62
        self.grbl.send_realtime(b"\x18")
        self.enqueue_log("[JOB] АВАРИЙНЫЙ СТОП! Отправлен Soft Reset (0x18).")
    def _job_worker(self, dry_run):
        mode_str = "DRY RUN (без подачи пасты)" if dry_run else "РАБОЧИЙ ЦИКЛ ДОЗИРОВАНИЯ"
        self.enqueue_log(f"=== ЗАПУСК: {mode_str} ===")
        tasks = self.job_data["tasks"]
        total = len(tasks)
        presets = self._get_current_presets_dict()
        f_xy = float(self.var_feed_xy.get())
        f_z = float(self.var_feed_z.get())
        safe_z = float(self.var_safe_z.get())
        base_work_z = float(self.var_work_z.get())
        default_retract = float(self.var_retract_z.get())
        pre_delay_s = int(self.var_pre_delay.get()) / 1000.0
        post_delay_s = int(self.var_post_delay.get()) / 1000.0
        auto_clean_n = int(self.var_auto_clean.get())
        cmd_on, cmd_off = self._get_valve_commands()
        try:
            self.grbl.send_line("G90 G21")
            self.grbl.send_line(f"G1 Z{safe_z:.3f} F{f_z:.1f}")
            for idx, task in enumerate(tasks):
                if self.job_stop_flag:
                    break
                while self.job_paused and not self.job_stop_flag:
                    time.sleep(0.1)
                    if self.job_stop_flag:
                        break
                    # Автоочистка на щётке каждые N точек
                    if not dry_run and auto_clean_n > 0 and idx > 0 and (idx % auto_clean_n == 0):
                        self.enqueue_log(f"[AUTO-CLEAN] Плановая очистка после {idx} точек...")
                        self._execute_brush_cycle()
                        raw_x = float(task["x"])
                        raw_y = float(task["y"])
                        tx, ty = self.affine.transform(raw_x, raw_y)
                        preset_id = str(task.get("preset", 0))
                        preset = presets.get(preset_id, presets["0"])
                        disp_ms = int(task.get("time_ms", preset["time_ms"]))
                        z_off = float(task.get("z_offset", preset["z_offset"]))
                        retract_z = float(task.get("retract_z", preset.get("retract_z", default_retract)))
                        target_z = base_work_z + z_off
                        # 1. Переезд в точку по XY на безопасной высоте
                        self.grbl.send_line(f"G1 X{tx:.3f} Y{ty:.3f} F{f_xy:.1f}")
                        # 2. Опускание сопла на рабочую высоту
                        self.grbl.send_line(f"G1 Z{target_z:.3f} F{f_z:.1f}")
                        # 3. Дозирование
                        if not dry_run:
                            if pre_delay_s > 0:
                                self.grbl.send_line(f"G4 P{pre_delay_s:.3f}")
                                self.grbl.send_line(cmd_on)
                                self.grbl.send_line(f"G4 P{disp_ms / 1000.0:.3f}")
                                self.grbl.send_line(cmd_off)
                                if post_delay_s > 0:
                                    self.grbl.send_line(f"G4 P{post_delay_s:.3f}")
                                else:
                                    self.grbl.send_line("G4 P0.05")
                                    # 4. Отрыв капли и подъём на безопасную высоту
                                    lift_z = max(safe_z, target_z + retract_z)
                                    self.grbl.send_line(f"G1 Z{lift_z:.3f} F{f_z:.1f}")
                                    self.grbl.wait_idle()
                                    # Обновление прогресса
                                    done = idx + 1
                                    pct = (done / total) * 100.0
                                    self.root.after(0, lambda d=done, t=total, p=pct: self._update_progress_ui(d, t, p))
                                    if not self.job_stop_flag:
                                        self.enqueue_log(f"=== ЗАДАНИЕ УСПЕШНО ЗАВЕРШЕНО ({total}/{total}) ===")
                                        self._action_park()
                                    else:
                                        self.enqueue_log("=== ЗАДАНИЕ ПРЕРВАНО ПОЛЬЗОВАТЕЛЕМ ===")
                                    except Exception as e:
                                        self.enqueue_log(f"[JOB ERROR] Ошибка выполнения: {e}")
                                        try:
                                            self.grbl.send_line(cmd_off, wait_ok=False)
                                        except Exception:
                                            pass
                                    finally:
                                        self.job_running = False
                                        self.job_paused = False
    def _update_progress_ui(self, done, total, pct):
        self.var_progress.set(pct)
        self.var_progress_text.set(f"{done} / {total}")
    def _on_close(self):
        if self.job_running:
            if not messagebox.askyesno("Выход", "Задание выполняется. Остановить и закрыть программу?"):
                return
            self._stop_job()
            self._stop_camera()
            self.grbl.disconnect()
            self.root.destroy()
            if name == "main":
                root = tk.Tk()
                app = PasteDispenserApp(root)
                root.mainloop()
