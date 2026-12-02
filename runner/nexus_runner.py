# 1. Добавляем поддержку заранее зафиксированных реперов (preset_fids) в nexus_runner.py
$runPath = "c:\Users\KDFX Modes\Downloads\nexus-paste-system\runner\nexus_runner.py"
$run = Get-Content $runPath -Raw -Encoding UTF8

$oldInit = "        self.hmap = HeightMap3D(base_z=0.0)"
$newInit = "        self.hmap = HeightMap3D(base_z=0.0)`n        self.preset_fids = None"

$oldCal = @'
    def calibrate_fiducials(self, fids):
        if len(fids) < 2 or self.dry_run:
            print("[ALIGN] Пропуск калибровки реперов (dry-run или < 2 реперов).")
            return
'@

$newCal = @'
    def calibrate_fiducials(self, fids):
        if len(fids) < 2:
            print("[ALIGN] < 2 реперов в задании — работа без поворота.")
            return
        if self.preset_fids and len(self.preset_fids) >= 2:
            m1, m2 = self.preset_fids[0], self.preset_fids[1]
            self.aligner.calibrate_2pt((fids[0]["x"], fids[0]["y"]), (fids[1]["x"], fids[1]["y"]), m1, m2)
            print(f"[ALIGN] Применены реперы из пульта: FID1={m1}, FID2={m2}")
            return
        if self.dry_run:
            print("[ALIGN] Пропуск интерактивной калибровки в режиме dry-run.")
            return
'@

$run = $run.Replace($oldInit, $newInit).Replace($oldCal, $newCal)
Set-Content $runPath -Value $run -Encoding UTF8

# 2. Пересобираем runner_gui.py с панелью Jogging, статусом MPos и фиксацией реперов
$guiPath = "c:\Users\KDFX Modes\Downloads\nexus-paste-system\runner\runner_gui.py"
Set-Content -Path $guiPath -Encoding UTF8 -Value @'
import os, json, threading, tkinter as tk
from tkinter import ttk, filedialog, messagebox
import serial.tools.list_ports
from nexus_runner import NexusRunner
from core.motion_grbl import MotionGrbl

PROFILE_PATH = "config/machine_profile.json"

class RunnerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Nexus-Paste Runner & Настройки станка")
        self.root.geometry("820x640")
        self.cfg = self.load_cfg()
        self.vars = {}
        self.fid_mach = [None, None]
        self.live_motion = None

        nb = ttk.Notebook(root)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        self.tab_run = ttk.Frame(nb)
        self.tab_cfg = ttk.Frame(nb)
        nb.add(self.tab_run, text="  Пульт оператора и Jogging  ")
        nb.add(self.tab_cfg, text="  Настройки станка  ")

        self.build_run_tab()
        self.build_cfg_tab()

    def load_cfg(self):
        with open(PROFILE_PATH, "r", encoding="utf-8-sig") as f:
            return json.load(f)

    def log(self, msg):
        self.txt_log.insert("end", msg + "\n")
        self.txt_log.see("end")

    def build_run_tab(self):
        top = ttk.LabelFrame(self.tab_run, text="Подключение и файл задания", padding=8)
        top.pack(fill="x", padx=8, pady=4)

        ttk.Label(top, text="COM-порт:").grid(row=0, column=0, sticky="w")
        self.cb_port = ttk.Combobox(top, width=10)
        self.cb_port.set(self.cfg.get("port", "COM3"))
        self.cb_port.grid(row=0, column=1, padx=4)
        ttk.Button(top, text="↻", width=3, command=self.refresh_ports).grid(row=0, column=2)
        ttk.Button(top, text="Подключить", command=self.toggle_connect).grid(row=0, column=3, padx=6)

        self.var_dry = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Тест без станка (Dry-Run)", variable=self.var_dry).grid(row=0, column=4, padx=10)

        ttk.Label(top, text="Задание:").grid(row=1, column=0, sticky="w", pady=6)
        self.ent_job = ttk.Entry(top, width=52)
        self.ent_job.insert(0, "dispense_job.json")
        self.ent_job.grid(row=1, column=1, columnspan=4, padx=4, sticky="we")
        ttk.Button(top, text="Обзор...", command=self.browse_job).grid(row=1, column=5)

        # Средняя панель: слева Jogging, справа привязка реперов
        mid = ttk.Frame(self.tab_run)
        mid.pack(fill="x", padx=8, pady=4)

        jog_box = ttk.LabelFrame(mid, text="Ручной переезд (Jogging)", padding=8)
        jog_box.pack(side="left", fill="both", expand=True, padx=(0, 4))

        step_row = ttk.Frame(jog_box)
        step_row.grid(row=0, column=0, columnspan=5, pady=(0, 6))
        ttk.Label(step_row, text="Шаг (мм):").pack(side="left")
        self.var_step = tk.DoubleVar(value=1.0)
        for st in [0.1, 1.0, 10.0]:
            ttk.Radiobutton(step_row, text=str(st), variable=self.var_step, value=st).pack(side="left", padx=4)

        ttk.Button(jog_box, text="Y+", width=6, command=lambda: self.jog(0, 1, 0)).grid(row=1, column=1, pady=2)
        ttk.Button(jog_box, text="X-", width=6, command=lambda: self.jog(-1, 0, 0)).grid(row=2, column=0, pady=2)
        ttk.Button(jog_box, text="X+", width=6, command=lambda: self.jog(1, 0, 0)).grid(row=2, column=2, pady=2)
        ttk.Button(jog_box, text="Y-", width=6, command=lambda: self.jog(0, -1, 0)).grid(row=3, column=1, pady=2)

        ttk.Button(jog_box, text="Z+", width=6, command=lambda: self.jog(0, 0, 1)).grid(row=1, column=3, padx=(14, 2))
        ttk.Button(jog_box, text="Z-", width=6, command=lambda: self.jog(0, 0, -1)).grid(row=3, column=3, padx=(14, 2))

        ttk.Button(jog_box, text="$H Домой", width=11, command=lambda: self.raw_cmd("$H")).grid(row=1, column=4, padx=6)
        ttk.Button(jog_box, text="$X Сброс", width=11, command=lambda: self.raw_cmd("$X")).grid(row=2, column=4, padx=6)
        tk.Button(jog_box, text="! АВАР. СТОП", bg="#c53030", fg="white", font=("Arial", 8, "bold"), width=12, command=self.estop).grid(row=3, column=4, padx=6)

        self.lbl_pos = ttk.Label(jog_box, text="MPos: X 0.000 | Y 0.000 | Z 0.000", font=("Consolas", 9, "bold"))
        self.lbl_pos.grid(row=4, column=0, columnspan=5, pady=(6, 0), sticky="w")

        fid_box = ttk.LabelFrame(mid, text="Привязка платы по 2 реперам", padding=8)
        fid_box.pack(side="right", fill="both", expand=True, padx=(4, 0))

        ttk.Button(fid_box, text="Зафиксировать FID 1", command=lambda: self.capture_fid(0)).grid(row=0, column=0, pady=4, sticky="we")
        self.lbl_fid1 = ttk.Label(fid_box, text="FID1: не задан")
        self.lbl_fid1.grid(row=0, column=1, padx=8, sticky="w")

        ttk.Button(fid_box, text="Зафиксировать FID 2", command=lambda: self.capture_fid(1)).grid(row=1, column=0, pady=4, sticky="we")
        self.lbl_fid2 = ttk.Label(fid_box, text="FID2: не задан")
        self.lbl_fid2.grid(row=1, column=1, padx=8, sticky="w")

        ttk.Button(fid_box, text="Сбросить реперы", command=self.clear_fids).grid(row=2, column=0, pady=4, sticky="we")
        ttk.Button(fid_box, text="Обновить MPos (?)", command=self.update_pos).grid(row=2, column=1, padx=8, sticky="we")

        btns = ttk.Frame(self.tab_run)
        btns.pack(fill="x", padx=8, pady=4)
        ttk.Button(btns, text="▶ ЗАПУСТИТЬ ЗАДАНИЕ", command=self.start_job).pack(side="left", padx=4)
        ttk.Button(btns, text="Очистка о щётку", command=lambda: self.run_service("clean")).pack(side="left", padx=4)
        ttk.Button(btns, text="Парковка", command=lambda: self.run_service("park")).pack(side="left", padx=4)

        self.txt_log = tk.Text(self.tab_run, bg="#121417", fg="#e2e8f0", font=("Consolas", 9))
        self.txt_log.pack(fill="both", expand=True, padx=8, pady=6)
        self.refresh_ports()

    def get_motion(self):
        if self.live_motion is None:
            self.live_motion = MotionGrbl(self.cb_port.get(), self.cfg["baudrate"], dry_run=self.var_dry.get())
            self.live_motion.connect()
        return self.live_motion

    def toggle_connect(self):
        try:
            if self.live_motion:
                self.live_motion.close()
                self.live_motion = None
                self.log("[COM] Порт отключён.")
            else:
                self.get_motion()
                self.log(f"[COM] Подключено к {self.cb_port.get()} (dry_run={self.var_dry.get()})")
                self.update_pos()
        except Exception as e:
            messagebox.showerror("Ошибка COM", str(e))

    def jog(self, dx, dy, dz):
        try:
            m = self.get_motion()
            st = self.var_step.get()
            m.send_line(f"$J=G91 G21 X{dx*st:.3f} Y{dy*st:.3f} Z{dz*st:.3f} F1500")
            self.update_pos()
        except Exception as e:
            self.log(f"[JOG ОШИБКА] {e}")

    def raw_cmd(self, cmd):
        try:
            m = self.get_motion()
            m.send_line(cmd)
            self.log(f"[CMD] {cmd}")
            self.update_pos()
        except Exception as e:
            self.log(f"[CMD ОШИБКА] {e}")

    def estop(self):
        if self.live_motion and self.live_motion.ser and self.live_motion.ser.is_open:
            self.live_motion.ser.write(b"!\x18")
        self.log("[АВАРИЙНЫЙ СТОП] Отправлен сигнал Feed Hold + Soft Reset!")

    def update_pos(self):
        try:
            m = self.get_motion()
            pos = m.get_machine_pos()
            self.lbl_pos.config(text=f"MPos: X {pos[0]:.3f} | Y {pos[1]:.3f} | Z {pos[2]:.3f}")
            return pos
        except Exception:
            return (0.0, 0.0, 0.0)

    def capture_fid(self, idx):
        pos = self.update_pos()
        self.fid_mach[idx] = (pos[0], pos[1])
        lbl = self.lbl_fid1 if idx == 0 else self.lbl_fid2
        lbl.config(text=f"FID{idx+1}: X={pos[0]:.3f}, Y={pos[1]:.3f}")
        self.log(f"[ALIGN] Зафиксирован репер FID{idx+1}: ({pos[0]:.3f}, {pos[1]:.3f})")

    def clear_fids(self):
        self.fid_mach = [None, None]
        self.lbl_fid1.config(text="FID1: не задан")
        self.lbl_fid2.config(text="FID2: не задан")

    def refresh_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.cb_port["values"] = ports or ["COM3"]

    def browse_job(self):
        p = filedialog.askopenfilename(filetypes=[("JSON задания", "*.json")])
        if p:
            self.ent_job.delete(0, "end")
            self.ent_job.insert(0, p)

    def add_field(self, parent, r, c, label, key_path, val):
        ttk.Label(parent, text=label).grid(row=r, column=c, sticky="w", padx=4, pady=3)
        e = ttk.Entry(parent, width=12)
        e.insert(0, str(val))
        e.grid(row=r, column=c + 1, padx=4, pady=3)
        self.vars[key_path] = e

    def build_cfg_tab(self):
        c = self.cfg
        f1 = ttk.LabelFrame(self.tab_cfg, text="Движение и 3D-карта высот (Z-MAP)", padding=8)
        f1.pack(fill="x", padx=8, pady=4)
        self.add_field(f1, 0, 0, "Скорость XY (мм/мин):", "speeds.xy_travel", c["speeds"]["xy_travel"])
        self.add_field(f1, 0, 2, "Скорость Z (мм/мин):", "speeds.z_plunge", c["speeds"]["z_plunge"])
        self.add_field(f1, 0, 4, "Безопасная Z (мм):", "z_safe", c["z_safe"])
        ttk.Label(f1, text="Режим Z-MAP:").grid(row=1, column=0, sticky="w", padx=4)
        self.cb_probe = ttk.Combobox(f1, width=12, values=["none", "touch_probe", "optic_hub"])
        self.cb_probe.set(c["probe"]["mode"])
        self.cb_probe.grid(row=1, column=1, padx=4)
        self.add_field(f1, 1, 2, "Смещ. датчика X:", "probe.off_x", c["probe"]["sensor_offset"][0])
        self.add_field(f1, 1, 4, "Смещ. датчика Y:", "probe.off_y", c["probe"]["sensor_offset"][1])

        f2 = ttk.LabelFrame(self.tab_cfg, text="Сопла и дозирующие головы", padding=8)
        f2.pack(fill="x", padx=8, pady=4)
        for idx, nid in enumerate(["1", "2"]):
            nz = c["nozzles"][nid]
            ttk.Label(f2, text=f"Сопло {nid} тип:").grid(row=idx, column=0, sticky="w", padx=4)
            cb = ttk.Combobox(f2, width=10, values=["pneumatic", "stepper", "dc_brake", "bridge_fd"])
            cb.set(nz["head_type"])
            cb.grid(row=idx, column=1, padx=4)
            self.vars[f"noz.{nid}.type"] = cb
            self.add_field(f2, idx, 2, "Диаметр (мм):", f"noz.{nid}.dia", nz["diameter"])
            self.add_field(f2, idx, 4, "Offset X:", f"noz.{nid}.ox", nz["offset"][0])
            self.add_field(f2, idx, 6, "Offset Y:", f"noz.{nid}.oy", nz["offset"][1])

        f3 = ttk.LabelFrame(self.tab_cfg, text="Калибровка приводов", padding=8)
        f3.pack(fill="x", padx=8, pady=4)
        hp = c["head_params"]
        self.add_field(f3, 0, 0, "Пневмо (мс/мм³):", "hp.pneu.ms", hp["pneumatic"]["ms_per_mm3"])
        self.add_field(f3, 0, 2, "Вакуум (мс):", "hp.pneu.vac", hp["pneumatic"]["vac_pulse_ms"])
        self.add_field(f3, 0, 4, "Отрыв Z-Whip (мм):", "hp.pneu.whip", hp["pneumatic"]["whip_dist"])
        self.add_field(f3, 1, 0, "Шаговик (шаг/мм³):", "hp.step.k", hp["stepper"]["steps_per_mm3"])
        self.add_field(f3, 1, 2, "Откат Retract (мм):", "hp.step.ret", hp["stepper"]["retract_mm"])
        self.add_field(f3, 1, 4, "DC-мотор ШИМ:", "hp.dc.pwm", hp["dc_brake"]["pwm_max"])

        f4 = ttk.LabelFrame(self.tab_cfg, text="Сервисная очистка сопла", padding=8)
        f4.pack(fill="x", padx=8, pady=4)
        self.add_field(f4, 0, 0, "Каждые N точек (0=выкл):", "st.every", c["stations"].get("clean_every_dots", 0))
        self.var_cstart = tk.BooleanVar(value=c["stations"].get("clean_on_start", False))
        ttk.Checkbutton(f4, text="Перед стартом платы", variable=self.var_cstart).grid(row=0, column=2, padx=10)
        self.var_ctool = tk.BooleanVar(value=c["stations"].get("clean_on_toolchange", True))
        ttk.Checkbutton(f4, text="При смене сопла", variable=self.var_ctool).grid(row=0, column=3, padx=10)
        ttk.Button(self.tab_cfg, text="💾 СОХРАНИТЬ ПРОФИЛЬ СТАНКА", command=self.save_cfg).pack(pady=10)

    def save_cfg(self):
        try:
            c = self.cfg
            c["port"] = self.cb_port.get()
            c["speeds"]["xy_travel"] = int(float(self.vars["speeds.xy_travel"].get()))
            c["speeds"]["z_plunge"] = int(float(self.vars["speeds.z_plunge"].get()))
            c["z_safe"] = float(self.vars["z_safe"].get())
            c["probe"]["mode"] = self.cb_probe.get()
            c["probe"]["sensor_offset"] = [float(self.vars["probe.off_x"].get()), float(self.vars["probe.off_y"].get())]
            for nid in ["1", "2"]:
                c["nozzles"][nid]["head_type"] = self.vars[f"noz.{nid}.type"].get()
                c["nozzles"][nid]["diameter"] = float(self.vars[f"noz.{nid}.dia"].get())
                c["nozzles"][nid]["offset"] = [float(self.vars[f"noz.{nid}.ox"].get()), float(self.vars[f"noz.{nid}.oy"].get())]
            c["head_params"]["pneumatic"]["ms_per_mm3"] = float(self.vars["hp.pneu.ms"].get())
            c["head_params"]["pneumatic"]["vac_pulse_ms"] = float(self.vars["hp.pneu.vac"].get())
            c["head_params"]["pneumatic"]["whip_dist"] = float(self.vars["hp.pneu.whip"].get())
            c["head_params"]["stepper"]["steps_per_mm3"] = float(self.vars["hp.step.k"].get())
            c["head_params"]["stepper"]["retract_mm"] = float(self.vars["hp.step.ret"].get())
            c["head_params"]["dc_brake"]["pwm_max"] = int(float(self.vars["hp.dc.pwm"].get()))
            c["stations"]["clean_every_dots"] = int(float(self.vars["st.every"].get()))
            c["stations"]["clean_on_start"] = self.var_cstart.get()
            c["stations"]["clean_on_toolchange"] = self.var_ctool.get()
            with open(PROFILE_PATH, "w", encoding="utf-8") as f:
                json.dump(c, f, indent=2, ensure_ascii=False)
        except Exception as e:
            messagebox.showerror("Ошибка сохранения", str(e))

    def start_job(self):
        job = self.ent_job.get()
        if not os.path.exists(job):
            messagebox.showerror("Ошибка", f"Файл не найден: {job}")
            return
        if self.live_motion:
            self.live_motion.close()
            self.live_motion = None
        self.save_cfg()
        self.txt_log.delete("1.0", "end")
        threading.Thread(target=self._worker, args=(job,), daemon=True).start()

    def _worker(self, job):
        import sys
        old_out = sys.stdout

        class Redirect:
            def write(_, s):
                if s.strip():
                    self.root.after(0, self.log, s.rstrip())

            def flush(_):
                pass

        sys.stdout = Redirect()
        try:
            r = NexusRunner(PROFILE_PATH, dry_run=self.var_dry.get())
            if self.fid_mach[0] and self.fid_mach[1]:
                r.preset_fids = self.fid_mach
            r.run_job(job)
        except Exception as e:
            self.root.after(0, self.log, f"[ОШИБКА] {e}")
        finally:
            sys.stdout = old_out

    def run_service(self, action):
        if self.live_motion:
            self.live_motion.close()
            self.live_motion = None
        self.save_cfg()
        r = NexusRunner(PROFILE_PATH, dry_run=self.var_dry.get())
        r.motion.connect()
        if action == "clean":
            r.clean_nozzle()
        elif action == "park":
            pk = r.cfg["stations"]["park"]
            r.motion.move_z(r.cfg["z_safe"], r.cfg["speeds"]["z_travel"])
            r.motion.move_xy(pk[0], pk[1], r.cfg["speeds"]["xy_travel"])
        r.motion.close()
        self.log(f"[СЕРВИС] Команда '{action}' выполнена.")


if __name__ == "__main__":
    root = tk.Tk()
    app = RunnerApp(root)
    root.mainloop()













