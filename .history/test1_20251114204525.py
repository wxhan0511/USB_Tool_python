import queue
import time
import sys
sys.path.append(r'.\cython-hidapi')
import hid
import serial
import serial.tools.list_ports
import usb.core
import usb.util
from PySide6.QtCore import QObject, Signal

def list_devices():
    """列出所有HID设备"""
    for d in hid.enumerate():
        print(f"VID: {hex(d['vendor_id'])}, PID: {hex(d['product_id'])}, Path: {d['path']}")

class USBToolCore(QObject):
    send_data = Signal(list)

    def __init__(self, vid=0x8888, pid=0xEFEF, serial_port_num=None):
        super().__init__()
        self.vid = vid
        self.pid = pid
        self.dev = None
        self.ep_in = None
        self.ep_out = None
        self.serial_port_num = serial_port_num
        self.serial_port = None
        self.dev_status = False
        self.HID = True  # 启用HID
        self.CDC = True  # 启用CDC
        self.write_msg = queue.Queue()

    def open_device(self):
        """打开HID和CDC设备"""
        if self.HID:
            try:
                # 查找USB设备
                self.dev = usb.core.find(idVendor=self.vid, idProduct=self.pid)
                if self.dev is None:
                    print(f"Error: Device not found (VID={hex(self.vid)}, PID={hex(self.pid)})")
                    return False

                # 设置配置
                self.dev.set_configuration()

                # 查找HID接口
                cfg = self.dev.get_active_configuration()
                hid_interface = None
                for intf in cfg:
                    if intf.bInterfaceClass == 0x03:  # HID类
                        hid_interface = intf
                        break

                if hid_interface is None:
                    print("Error: HID interface not found")
                    return False

                # 查找HID端点
                self.ep_in = usb.util.find_descriptor(
                    hid_interface,
                    custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN
                )
                self.ep_out = usb.util.find_descriptor(
                    hid_interface,
                    custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
                )

                if self.ep_in is None or self.ep_out is None:
                    print("Error: HID endpoints not found")
                    return False

                print(f"HID IN endpoint: {hex(self.ep_in.bEndpointAddress)}")
                print(f"HID OUT endpoint: {hex(self.ep_out.bEndpointAddress)}")

                # 分离内核驱动（Windows通常不需要）
                try:
                    if self.dev.is_kernel_driver_active(hid_interface.bInterfaceNumber):
                        self.dev.detach_kernel_driver(hid_interface.bInterfaceNumber)
                        print("Detached kernel driver")
                except usb.core.USBError as e:
                    print(f"Warning: Could not detach kernel driver: {e}")

                self.dev_status = True
            except usb.core.USBError as e:
                print(f"Error opening HID device: {e}")
                return False

        if self.CDC:
            try:
                if not self.serial_port_num:
                    self.serial_port_num = self.find_cdc_port()
                if self.serial_port_num:
                    self.serial_port = serial.Serial(
                        port=self.serial_port_num, baudrate=115200, timeout=1
                    )
                    if self.serial_port.is_open:
                        print("CDC device opened successfully")
                    else:
                        print("Failed to open CDC device")
                        return False
                else:
                    print("Error: CDC port not found")
                    return False
            except serial.SerialException as e:
                print(f"Error opening CDC device: {e}")
                return False

        return True

    def find_cdc_port(self):
        """查找CDC虚拟串口"""
        ports = serial.tools.list_ports.comports()
        for port in ports:
            if port.vid == self.vid and port.pid == self.pid:
                print(f"Found CDC port: {port.device}")
                return port.device
        print("Warning: CDC port not found")
        return None

    def close_device(self):
        """关闭设备"""
        if self.HID and self.dev:
            usb.util.dispose_resources(self.dev)
            self.dev = None
            self.dev_status = False
            print("HID device closed")
        if self.CDC and self.serial_port:
            self.serial_port.close()
            self.serial_port = None
            print("CDC device closed")

    def send_command(self, command):
        """发送HID命令并接收响应"""
        if not self.HID or not self.dev_status:
            print("Error: HID device not opened")
            return

        # 构造65字节报告（首字节为Report ID=0）
        write_buf = [0] + command
        write_buf += [0] * (65 - len(write_buf))
        try:
            self.ep_out.write(write_buf, timeout=1000)
            print(f"HID Sent: {write_buf[:16]}...")
            # 立即读取64字节响应
            data = self.ep_in.read(64, timeout=1000)
            print(f"HID Received: {list(data)[:16]}...")
            self.send_data.emit(list(data))
        except usb.core.USBError as e:
            print(f"HID Send/Receive error: {e}")
            self.close_device()

    def receive_data(self, expect_len=64, total_timeout_ms=2000):
        """循环读取HID报告，直到达到expect_len或超时"""
        if not self.HID or not self.dev_status:
            print("Error: HID device not opened")
            return None

        buf = []
        start = time.time()
        try:
            while (time.time() - start) * 1000 < total_timeout_ms:
                try:
                    chunk = self.ep_in.read(64, timeout_ms=1000)
                    if chunk:
                        print(f"HID Chunk: {list(chunk)[:16]}...")
                        buf.extend(chunk)
                        if len(buf) >= expect_len:
                            data = buf[:expect_len]
                            print(f"HID Received complete: {list(data)[:16]}...")
                            self.send_data.emit(list(data))
                            return data
                except usb.core.USBError as e:
                    print(f"HID Read error: {e}")
                    continue
            if buf:
                print(f"HID Timeout, partial: {list(buf)[:16]}...")
                self.send_data.emit(list(buf))
                return buf
            print("HID No data received")
            return None
        except Exception as e:
            print(f"HID Receive error: {e}")
            self.close_device()
            return None

    def send_cdc_command(self, command):
        """发送CDC命令"""
        if not self.CDC or not self.serial_port or not self.serial_port.is_open:
            print("Error: CDC device not opened")
            return
        try:
            self.serial_port.write(command)
            print(f"CDC Sent: {command}")
            response = self.serial_port.read(64)
            if response:
                print(f"CDC Received: {response}")
            else:
                print("CDC No response")
        except serial.SerialException as e:
            print(f"CDC Error: {e}")
            self.serial_port.close()
            self.serial_port = None

# 测试程序
if __name__ == "__main__":
    list_devices()
    tool = USBToolCore(vid=0x8888, pid=0xEFEF)
    try:
        if tool.open_device():
            # 测试HID
            print("\nTesting HID...")
            tool.send_command([1, 2, 3, 4])  # 发送示例命令
            data = tool.receive_data(expect_len=64, total_timeout_ms=2000)
            if data:
                print(f"HID Final data: {list(data)[:16]}...")
            
            # 测试CDC
            print("\nTesting CDC...")
            tool.send_cdc_command(b"CDC Test\r\n")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        tool.close_device()