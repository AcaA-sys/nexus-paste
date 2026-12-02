import math

class HeightMap3D:
    def __init__(self, base_z=0.0):
        self.base_z = base_z
        self.points = []

    def add_sample(self, x, y, z):
        self.points.append((float(x), float(y), float(z)))

    def get_z(self, x, y):
        if not self.points:
            return self.base_z
        num, den = 0.0, 0.0
        for px, py, pz in self.points:
            d = math.hypot(x - px, y - py)
            if d < 1e-4:
                return pz
            w = 1.0 / (d * d)
            num += w * pz
            den += w
        return num / den

    def segment_path(self, pts, max_step=2.0, z_gap=0.15):
        if len(pts) < 2:
            return []
        result = []
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            dist = math.hypot(x1 - x0, y1 - y0)
            steps = max(1, int(math.ceil(dist / max_step)))
            for s in range(steps):
                t = s / steps
                sx = x0 + (x1 - x0) * t
                sy = y0 + (y1 - y0) * t
                sz = self.get_z(sx, sy) + z_gap
                result.append((sx, sy, sz))
        lx, ly = pts[-1]
        result.append((lx, ly, self.get_z(lx, ly) + z_gap))
        return result
