import json
import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import serial.tools.list_ports
from nexus_runner import NexusRunner


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILE_PATH = os.path.join(BASE_DIR, "config", "machine_profile.json")


class RunnerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Nexus-Paste Runner & Настройки станка")
        self.root.geometry("760x560")
        self.cfg = self.load_cfg()
        self.vars = {}

        nb = ttk.Notebook(root)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.tab_run = ttk.Frame(nb)
        self.tab_cfg = ttk.Frame(nb)
        nb.add(self.tab_run, text="  Пульт оператора  ")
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
        top = ttk.LabelFrame(self.tab_run, text="Подключение и задание", padding=10)
        top.pack(fill="x", padx=8, pady=6)
        ttk.Label(top, text="COM-порт:").grid(row=0, column=0, sticky="w")
        self.cb_port = ttk.Combobox(top, width=12)
        self.cb_port.set(self.cfg.get("port", "COM3"))
        self.cb_port.grid(row=0, column=1, padx=5)
        ttk.Button(top, text="↻", width=3, command=self.refresh_ports).grid(row=0, column=2)

        self.var_dry = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Тест без станка (Dry-Run)", variable=self.var_dry).grid(row=0, column=3, padx=15)

        ttk.Label(top, text="Файл задания:").grid(row=1, column=0, sticky="w", pady=8)
        self.ent_job = ttk.Entry(top, width=48)
        self.ent_job.insert(0, os.path.join(BASE_DIR, "dispense_job.json"))
        self.ent_job.grid(row=1, column=1, columnspan=3, padx=5, sticky="we")
        ttk.Button(top, text="Обзор...", command=self.browse_job).grid(row=1, column=4)

        btns = ttk.Frame(self.tab_run)
        btns.pack(fill="x", padx=8, pady=4)
        ttk.Button(btns, text="▶ ЗАПУСТИТЬ ЗАДАНИЕ", command=self.start_job).pack(side="left", padx=4)
        ttk.Button(btns, text="Очистка о щётку", command=lambda: self.run_service("clean")).pack(side="left", padx=4)
        ttk.Button(btns, text="Парковка", command=lambda: self.run_service("park")).pack(side="left", padx=4)

        self.txt_log = tk.Text(self.tab_run, bg="#121417", fg="#e2e8f0", font=("Consolas", 9))
        self.txt_log.pack(fill="both", expand=True, padx=8, pady=6)
        self.refresh_ports()

    def refresh_ports(self):
        ports = [p.device for p in serial.tools.list_ports.comports()]
        self.cb_port["values"] = ports or [self.cfg.get("port", "COM3")]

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
            with open(PROFILE_PATH, "w", encoding="utf-8") as f:
                json.dump(c, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            messagebox.showerror("Ошибка сохранения", str(e))
            return False

    def start_job(self):
        job = self.ent_job.get()
        if not os.path.exists(job):
            messagebox.showerror("Ошибка", f"Файл не найден: {job}")
            return
        if not self.save_cfg():
            return
        self.txt_log.delete("1.0", "end")
        threading.Thread(target=self._worker, args=(job,), daemon=True).start()

    def _worker(self, job):
        old_out = sys.stdout
        app = self

        class Redirect:
            def write(_, text):
                if text.strip():
                    app.root.after(0, app.log, text.rstrip())
            def flush(_):
                pass

        sys.stdout = Redirect()
        try:
            runner = NexusRunner(PROFILE_PATH, dry_run=self.var_dry.get())
            runner.run_job(job)
        except Exception as e:
            self.root.after(0, self.log, f"[ОШИБКА] {e}")
        finally:
            sys.stdout = old_out

    def run_service(self, action):
        if not self.save_cfg():
            return
        runner = NexusRunner(PROFILE_PATH, dry_run=self.var_dry.get())
        runner.motion.connect()
        try:
            if action == "clean":
                runner.clean_nozzle()
            elif action == "park":
                park = runner.cfg["stations"]["park"]
                runner.motion.move_z(runner.cfg["z_safe"], runner.cfg["speeds"]["z_travel"])
                runner.motion.move_xy(float(park[0]), float(park[1]), runner.cfg["speeds"]["xy_travel"])
        finally:
            runner.motion.close()


if __name__ == "__main__":
    root = tk.Tk()
    app = RunnerApp(root)
    root.mainloop()
