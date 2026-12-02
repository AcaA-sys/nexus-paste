import math
from .base_head import BaseHeadDriver

class StepperAugerDriver(BaseHeadDriver):
    def __init__(self, motion, params, speeds, z_safe):
        super().__init__(motion, params, speeds, z_safe)
        self.axis = params.get("axis", "A")
        self.k_steps = params.get("steps_per_mm3", 12.5)
        self.retract = params.get("retract_mm", 0.25)
        self.ret_feed = params.get("retract_feed", 600)
        self.pos_a = 0.0

    def dispense_dot(self, x, y, z_work, volume_mm3):
        da = volume_mm3 * self.k_steps
        self.motion.move_z(z_work, self.speeds["z_plunge"])
        self.pos_a += da
        self.motion.send_line(f"G1 {self.axis}{self.pos_a:.4f} F{self.ret_feed}")
        self.pos_a -= self.retract
        self.motion.send_line(f"G1 {self.axis}{self.pos_a:.4f} F{self.ret_feed}")
        self.motion.move_z(self.z_safe, self.speeds["z_travel"])

    def dispense_path(self, segments, volume_per_mm, feed):
        if len(segments) < 2:
            return
        px, py, pz = segments[0]
        self.motion.move_z(pz, self.speeds["z_plunge"])
        self.pos_a += self.retract
        self.motion.send_line(f"G1 {self.axis}{self.pos_a:.4f} F{self.ret_feed}")
        for x, y, z in segments[1:]:
            seg_len = math.hypot(x - px, y - py)
            self.pos_a += seg_len * volume_per_mm * self.k_steps
            self.motion.send_line(f"G1 X{x:.3f} Y{y:.3f} Z{z:.3f} {self.axis}{self.pos_a:.4f} F{feed}")
            px, py = x, y
        self.pos_a -= self.retract
        self.motion.send_line(f"G1 {self.axis}{self.pos_a:.4f} F{self.ret_feed}")
        self.motion.move_z(self.z_safe, self.speeds["z_travel"])
