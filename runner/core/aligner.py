import math

class AffineAligner:
    def __init__(self):
        self.tx = 0.0
        self.ty = 0.0
        self.cos_a = 1.0
        self.sin_a = 0.0

    def calibrate_2pt(self, cad_p1, cad_p2, mach_p1, mach_p2):
        dx_c, dy_c = cad_p2[0] - cad_p1[0], cad_p2[1] - cad_p1[1]
        dx_m, dy_m = mach_p2[0] - mach_p1[0], mach_p2[1] - mach_p1[1]
        ang_c = math.atan2(dy_c, dx_c)
        ang_m = math.atan2(dy_m, dx_m)
        theta = ang_m - ang_c
        self.cos_a = math.cos(theta)
        self.sin_a = math.sin(theta)
        self.tx = mach_p1[0] - (cad_p1[0] * self.cos_a - cad_p1[1] * self.sin_a)
        self.ty = mach_p1[1] - (cad_p1[0] * self.sin_a + cad_p1[1] * self.cos_a)

    def transform(self, x, y):
        nx = self.tx + (x * self.cos_a - y * self.sin_a)
        ny = self.ty + (x * self.sin_a + y * self.cos_a)
        return round(nx, 4), round(ny, 4)
