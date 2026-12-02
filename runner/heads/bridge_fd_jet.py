from .base_head import BaseHeadDriver

class BridgeFDJetDriver(BaseHeadDriver):
    def dispense_dot(self, x, y, z_work, volume_mm3):
        pin = self.params.get("strobe_pin", 2)
        self.motion.move_z(z_work, self.speeds["z_travel"])
        self.motion.send_line(f"M62 P{pin}")
        self.motion.send_line(f"G1 X{x:.3f} Y{y:.3f} F{self.speeds['xy_travel']}")
        self.motion.send_line(f"M63 P{pin}")

    def dispense_path(self, segments, volume_per_mm, feed):
        if len(segments) < 2:
            return
        pin = self.params.get("strobe_pin", 2)
        self.motion.move_z(segments[0][2], self.speeds["z_travel"])
        self.motion.send_line(f"M62 P{pin}")
        for x, y, z in segments[1:]:
            self.motion.send_line(f"G1 X{x:.3f} Y{y:.3f} Z{z:.3f} F{feed}")
        self.motion.send_line(f"M63 P{pin}")
        self.motion.move_z(self.z_safe, self.speeds["z_travel"])
