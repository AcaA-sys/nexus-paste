import time
import serial


class MotionGrbl:
    def __init__(self, port, baudrate=115200, rx_buf_size=128, dry_run=False):
        self.port = port
        self.baudrate = baudrate
        self.rx_buf_size = rx_buf_size
        self.dry_run = dry_run
        self.ser = None
        self.sent_lengths = []

    def connect(self):
        if self.dry_run:
            print("[DRY-RUN] Виртуальное подключение к grblHAL")
            return
        self.ser = serial.Serial(self.port, self.baudrate, timeout=1.0)
        time.sleep(2.0)
        self.ser.reset_input_buffer()
        self.send_line("G21 G90")
        self.wait_idle()

    def _read_ack(self):
        line = self.ser.readline().decode("ascii", errors="ignore").strip()
        if line == "ok":
            if self.sent_lengths:
                self.sent_lengths.pop(0)
        elif line.startswith("error:"):
            if self.sent_lengths:
                self.sent_lengths.pop(0)
            raise RuntimeError(f"Ошибка grblHAL: {line}")
        return line

    def send_line(self, cmd):
        cmd = cmd.strip()
        if not cmd:
            return
        if self.dry_run:
            print(f"  >> {cmd}")
            return
        payload = (cmd + "\n").encode("ascii")
        while sum(self.sent_lengths) + len(payload) > self.rx_buf_size:
            self._read_ack()
        self.ser.write(payload)
        self.sent_lengths.append(len(payload))

    def wait_idle(self):
        if self.dry_run:
            return
        self.send_line("G4 P0.001")
        while self.sent_lengths:
            self._read_ack()

    def move_xy(self, x, y, feed):
        self.send_line(f"G0 X{x:.3f} Y{y:.3f} F{feed}")

    def move_z(self, z, feed):
        self.send_line(f"G1 Z{z:.3f} F{feed}")

    def get_machine_pos(self):
        if self.dry_run:
            return (0.0, 0.0, 0.0)
        self.wait_idle()
        self.ser.write(b"?")
        while True:
            resp = self.ser.readline().decode("ascii", errors="ignore").strip()
            if resp.startswith("<") and "MPos:" in resp:
                try:
                    part = resp.split("MPos:", 1)[1].split("|", 1)[0].rstrip(">")
                    coords = [float(v) for v in part.split(",")]
                    return tuple(coords[:3])
                except (ValueError, IndexError):
                    continue

    def probe_z(self, z_min, feed, z_retract):
        if self.dry_run:
            self.send_line(f"G38.2 Z{z_min:.3f} F{feed}")
            self.move_z(z_retract, 2000)
            return 0.05
        self.wait_idle()
        payload = f"G38.2 Z{z_min:.3f} F{feed}\n".encode("ascii")
        self.ser.write(payload)
        self.sent_lengths.append(len(payload))
        z_hit = None
        while self.sent_lengths:
            resp = self._read_ack()
            if resp.startswith("[PRB:"):
                try:
                    data = resp.split("[PRB:", 1)[1].split(":", 1)[0].split(",")
                    z_hit = float(data[2])
                except (IndexError, ValueError):
                    pass
        if z_hit is None:
            raise RuntimeError("Сбой зондирования: датчик не сработал до z_min")
        self.move_z(z_retract, 2000)
        return z_hit

    def close(self):
        if self.ser and self.ser.is_open:
            self.wait_idle()
            self.ser.close()
