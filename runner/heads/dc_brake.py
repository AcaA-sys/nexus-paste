from .base_head import BaseHeadDriver

class DCMotorBrakeDriver(BaseHeadDriver):
    def dispense_dot(self, x, y, z_work, volume_mm3):
        pwm = self.params.get("pwm_max", 1000)
        pre_s = self.params.get("pre_delay_ms", 40) / 1000.0
        self.motion.move_z(z_work, self.speeds["z_plunge"])
        self.motion.send_line(f"M3 S{pwm}")
        self.motion.send_line(f"G4 P{pre_s:.4f}")
        self.motion.send_line("M5")
        self.motion.move_z(self.z_safe, self.speeds["z_travel"])

    def dispense_path(self, segments, volume_per_mm, feed):
        if len(segments) < 2:
            return
        pwm = self.params.get("pwm_max", 1000)
        pre_s = self.params.get("pre_delay_ms", 40) / 1000.0
        self.motion.move_z(segments[0][2], self.speeds["z_plunge"])
        self.motion.send_line(f"M3 S{pwm}")
        self.motion.send_line(f"G4 P{pre_s:.4f}")
        for x, y, z in segments[1:]:
            self.motion.send_line(f"G1 X{x:.3f} Y{y:.3f} Z{z:.3f} F{feed}")
        self.motion.send_line("M5")
        self.motion.move_z(self.z_safe, self.speeds["z_travel"])
