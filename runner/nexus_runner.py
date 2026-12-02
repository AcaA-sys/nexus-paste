import json
import os

from core.aligner import AffineAligner
from core.height_map import HeightMap3D
from core.motion_grbl import MotionGrbl
from heads.pneumatic import PneumaticValveDriver
from heads.stepper_auger import StepperAugerDriver
from heads.dc_brake import DCMotorBrakeDriver
from heads.bridge_fd_jet import BridgeFDJetDriver


class NexusRunner:
    def __init__(self, profile_path="config/machine_profile.json", dry_run=True):
        profile_path = os.path.abspath(profile_path)
        with open(profile_path, "r", encoding="utf-8-sig") as f:
            self.cfg = json.load(f)

        self.dry_run = dry_run
        self.preset_fids = None
        self.aligner = AffineAligner()
        self.hmap = HeightMap3D(base_z=0.0)
        self.motion = MotionGrbl(
            self.cfg.get("port", "COM3"),
            self.cfg.get("baudrate", 115200),
            rx_buf_size=self.cfg.get("rx_buffer_size", 128),
            dry_run=dry_run,
        )

    def _head(self, nozzle_id):
        nozzle = self.cfg["nozzles"][str(nozzle_id)]
        head_type = nozzle["head_type"]
        params = dict(self.cfg["head_params"].get(head_type, {}))
        params.update({"offset": nozzle.get("offset", [0.0, 0.0])})
        common = (
            self.motion,
            params,
            self.cfg["speeds"],
            self.cfg["z_safe"],
        )
        return {
            "pneumatic": PneumaticValveDriver,
            "stepper": StepperAugerDriver,
            "dc_brake": DCMotorBrakeDriver,
            "bridge_fd": BridgeFDJetDriver,
        }[head_type](*common)

    def calibrate_fiducials(self, fids):
        if len(fids) < 2:
            print("[ALIGN] Менее двух реперов — поворот и смещение не применяются.")
            return
        if self.preset_fids and len(self.preset_fids) >= 2:
            cad1 = (float(fids[0]["x"]), float(fids[0]["y"]))
            cad2 = (float(fids[1]["x"]), float(fids[1]["y"]))
            mach1 = tuple(self.preset_fids[0])
            mach2 = tuple(self.preset_fids[1])
            self.aligner.calibrate_2pt(cad1, cad2, mach1, mach2)
            print("[ALIGN] Применена привязка по двум зафиксированным реперам.")
        elif self.dry_run:
            print("[ALIGN] Dry-run: интерактивная привязка пропущена.")

    def build_height_map(self, job):
        probe_mode = self.cfg["probe"].get("mode", "none")
        if probe_mode == "none" or not job.get("probe_points"):
            print("[Z-MAP] Карта высот не строится.")
            return
        if probe_mode == "optic_hub":
            print("[Z-MAP] optic_hub пока не реализован; используются базовые Z.")
            return
        if probe_mode != "touch_probe":
            print(f"[Z-MAP] Неизвестный режим probe.mode: {probe_mode}")
            return

        probe = self.cfg["probe"]
        off_x, off_y = probe.get("sensor_offset", [0.0, 0.0])
        z_start = float(probe.get("z_start", self.cfg["z_safe"]))
        z_min = float(probe.get("z_min", -5.0))
        feed = int(probe.get("feed", 150))
        for point in job["probe_points"]:
            x = float(point["x"]) + float(off_x)
            y = float(point["y"]) + float(off_y)
            self.motion.move_z(z_start, feed)
            self.motion.move_xy(x, y, self.cfg["speeds"]["xy_travel"])
            z_hit = self.motion.probe_z(z_min, feed, z_start)
            self.hmap.add_sample(float(point["x"]), float(point["y"]), z_hit)
        print(f"[Z-MAP] Получено точек: {len(self.hmap.points)}")

    def clean_nozzle(self):
        stations = self.cfg["stations"]
        brush_z = float(stations.get("brush_z", 0.5))
        start = stations["brush_start"]
        end = stations["brush_end"]
        speeds = self.cfg["speeds"]
        self.motion.move_z(self.cfg["z_safe"], speeds["z_travel"])
        self.motion.move_xy(float(start[0]), float(start[1]), speeds["xy_travel"])
        self.motion.move_z(brush_z, speeds["z_plunge"])
        self.motion.move_xy(float(end[0]), float(end[1]), speeds["xy_travel"])
        self.motion.move_z(self.cfg["z_safe"], speeds["z_travel"])

    def _transform_task(self, task):
        x = float(task["x"])
        y = float(task["y"])
        tx, ty = self.aligner.transform(x, y)
        nozzle = self.cfg["nozzles"][str(task["nozzle"])]
        off_x, off_y = nozzle.get("offset", [0.0, 0.0])
        return tx + float(off_x), ty + float(off_y)

    def run_job(self, job_path):
        with open(job_path, "r", encoding="utf-8-sig") as f:
            job = json.load(f)
        if job.get("format") != "NEXUS_DISPENSE_JOB_V4":
            raise ValueError("Неверный формат задания: ожидается NEXUS_DISPENSE_JOB_V4")

        self.motion.connect()
        try:
            if self.cfg["stations"].get("clean_on_start", False):
                self.clean_nozzle()

            self.calibrate_fiducials(job.get("fiducials", []))
            self.build_height_map(job)

            dot_count = 0
            active_nozzle = None
            head = None

            for task in job.get("tasks", []):
                task_type = task.get("type")
                if task_type == "clean":
                    self.clean_nozzle()
                    continue

                nozzle_id = int(task["nozzle"])
                if nozzle_id != active_nozzle:
                    nozzle = self.cfg["nozzles"][str(nozzle_id)]
                    if active_nozzle is not None and self.cfg["stations"].get("clean_on_toolchange", True):
                        self.clean_nozzle()
                    head = self._head(nozzle_id)
                    active_nozzle = nozzle_id

                if task_type == "dot":
                    x, y = self._transform_task(task)
                    diameter = float(self.cfg["nozzles"][str(nozzle_id)]["diameter"])
                    surface_z = self.hmap.get_z(float(task["x"]), float(task["y"]))
                    z_work = surface_z + diameter * float(task.get("z_gap_factor", 0.6))
                    head.dispense_dot(x, y, z_work, float(task["volume_mm3"]))
                    dot_count += 1

                    every = int(self.cfg["stations"].get("clean_every_dots", 0) or 0)
                    if every > 0 and dot_count % every == 0:
                        self.clean_nozzle()

                elif task_type == "path":
                    points = []
                    for point in task["points"]:
                        px, py = self.aligner.transform(float(point[0]), float(point[1]))
                        nozzle = self.cfg["nozzles"][str(nozzle_id)]
                        off_x, off_y = nozzle.get("offset", [0.0, 0.0])
                        px += float(off_x)
                        py += float(off_y)
                        points.append((px, py))
                    diameter = float(self.cfg["nozzles"][str(nozzle_id)]["diameter"])
                    z_gap = diameter * 0.6
                    segments = self.hmap.segment_path(points, max_step=2.0, z_gap=z_gap)
                    head.dispense_path(
                        segments,
                        float(task["volume_per_mm"]),
                        int(task.get("feed_mm_min", 1200)),
                    )
                else:
                    print(f"[RUNNER] Неизвестный тип задачи: {task_type}")

            park = self.cfg["stations"].get("park", [0.0, 0.0])
            self.motion.move_z(self.cfg["z_safe"], self.cfg["speeds"]["z_travel"])
            self.motion.move_xy(float(park[0]), float(park[1]), self.cfg["speeds"]["xy_travel"])
        finally:
            self.motion.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Nexus-Paste runner")
    parser.add_argument("job", nargs="?", default="dispense_job.json")
    parser.add_argument("--profile", default="config/machine_profile.json")
    parser.add_argument("--run", action="store_true", help="Disable dry-run")
    args = parser.parse_args()
    NexusRunner(args.profile, dry_run=not args.run).run_job(args.job)
