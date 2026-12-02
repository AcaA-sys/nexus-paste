from .base_head import BaseHeadDriver

class PneumaticValveDriver(BaseHeadDriver):
    def dispense_dot(self, x, y, z_work, volume_mm3):
        vp = self.params.get("valve_pin", 0)
        vac_p = self.params.get("vac_pin", 1)
        pulse_s = max(0.005, (volume_mm3 * self.params.get("ms_per_mm3", 850)) / 1000.0)
        vac_s = self.params.get("vac_pulse_ms", 15) / 1000.0
        whip_z = z_work + self.params.get("whip_dist", 1.5)

        self.motion.move_z(z_work, self.speeds["z_plunge"])
        self.motion.send_line(f"M62 P{vp}")
        self.motion.send_line(f"G4 P{pulse_s:.4f}")
        self.motion.send_line(f"M63 P{vp}")
        if vac_s > 0:
            self.motion.send_line(f"M62 P{vac_p}")
            self.motion.send_line(f"G4 P{vac_s:.4f}")
            self.motion.send_line(f"M63 P{vac_p}")
        self.motion.move_z(whip_z, self.params.get("whip_feed", 3000))
        self.motion.move_z(self.z_safe, self.speeds["z_travel"])

    def dispense_path(self, segments, volume_per_mm, feed):
        if len(segments) < 2:
            return
        vp = self.params.get("valve_pin", 0)
        vac_p = self.params.get("vac_pin", 1)
        vac_s = self.params.get("vac_pulse_ms", 15) / 1000.0

        sx, sy, sz = segments[0]
        self.motion.move_z(sz, self.speeds["z_plunge"])
        self.motion.send_line(f"M62 P{vp}")
        for x, y, z in segments[1:]:
            self.motion.send_line(f"G1 X{x:.3f} Y{y:.3f} Z{z:.3f} F{feed}")
        self.motion.send_line(f"M63 P{vp}")
        if vac_s > 0:
            self.motion.send_line(f"M62 P{vac_p}")
            self.motion.send_line(f"G4 P{vac_s:.4f}")
            self.motion.send_line(f"M63 P{vac_p}")
        self.motion.move_z(self.z_safe, self.speeds["z_travel"])
