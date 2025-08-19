import queue
import time
import sys
sys.path.append(r'.\cython-hidapi')
import hid
from PySide6.QtCore import QObject, Signal

def list_devices():
    for d in hid.enumerate():
        print(f"VID: {hex(d['vendor_id'])}, PID: {hex(d['product_id'])}, Path: {d['path']}")

class USBToolCore(QObject):
    send_data = Signal(list)
    def __init__(self):
        super().__init__()
        self.dev = hid.device()
        self.vid = 0x0483
        self.pid = 0x5750
        self.write_msg = queue.Queue()
        self.dev_status = False

    def open_device(self):
        try:
            self.dev.open(self.vid, self.pid)
            self.dev_status = True
        except IOError as e:
            self.dev_status = False
            print("open dev error", e)

    def close_device(self):
        self.dev.close()
        self.dev_status = False

    def send_command(self, command):
        write_buf = [0] + command
        write_buf += [0] * (65 - len(write_buf))
        try:
            self.dev.write(write_buf)
            data = self.dev.read(64)
            if len(data) == 64:
                self.send_data.emit(data)
        except Exception as e:
            print("send error", e)
            self.close_device()

    def run(self):
        print("USB tool thread start")
        if not self.dev_status:
            print("Device not opened, exiting thread.")
            return
        while self.dev_status:
            try:
                msg = self.write_msg.get(timeout=1)
                if msg:
                    self.send_command(msg)
            except queue.Empty:
                pass
        print("USB tool thread stop")
 # ...existing code...

if __name__ == "__main__":
    list_devices()
    core = USBToolCore()
    core.open_device()
    core.run()       