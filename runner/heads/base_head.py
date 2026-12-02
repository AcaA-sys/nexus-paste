class BaseHeadDriver:
    def __init__(self, motion, params, speeds, z_safe):
        self.motion = motion
        self.params = params
        self.speeds = speeds
        self.z_safe = z_safe

    def dispense_dot(self, x, y, z_work, volume_mm3):
        raise NotImplementedError

    def dispense_path(self, segments, volume_per_mm, feed):
        raise NotImplementedError
