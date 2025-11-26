import queue
import time
import sys
sys.path.append(r'.\cython-hidapi')
import hid
from PySide6.QtCore import QObject, Signal
import serial
import struct
import usb.core
import usb.util

def list_devices():
    for d in hid.enumerate():
        print(f"VID: {hex(d['vendor_id'])}, PID: {hex(d['product_id'])}, Path: {d['path']}")

class USBToolCore(QObject):
    send_data = Signal(list)
    def __init__(self):
        super().__init__()
        self.dev = hid.device()
        #宏开关
        self.HID = False#主函数定义，此处无需修改
        self.CDC = True#主函数定义，此处无需修改
        #FOR hid device
        self.vid = 0#⚠️主函数定义，此处无需修改
        self.pid = 0#⚠️主函数定义，此处无需修改
        self.write_msg = queue.Queue()
        self.dev_status = False
        #FOR cdc device
        self.serial_port_num = None
        self.serial_port = None

    def open_device(self):
        if self.HID:
                self.dev = usb.core.find(idVendor=self.vid, idProduct=self.pid)
        if self.dev is None:
            sys.exit(1)

        # 设置配置
            try:
                self.dev.set_configuration()
            except usb.core.USBError as e:
                sys.exit(1)
        # 查找HID接口
        cfg = self.dev.get_active_configuration()
        for intf in cfg:
            logger.info(f"Interface {intf.bInterfaceNumber}: Class {hex(intf.bInterfaceClass)}")
            print(f"Interface {intf.bInterfaceNumber}: Class {hex(intf.bInterfaceClass)}")
            if intf.bInterfaceClass == 0x03:  # HID类
                self.hid_interface = intf
                break

        if self.hid_interface is None:
            logger.error("HID interface not found")
            print("Error: HID interface not found. Check firmware configuration.")
            sys.exit(1)

        logger.info(f"HID interface found: Interface {self.hid_interface.bInterfaceNumber}")
        print(f"HID interface found: Interface {self.hid_interface.bInterfaceNumber}")
                self.ep_in = usb.util.find_descriptor(
                self.dev,
                custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN
                )
                self.ep_out = usb.util.find_descriptor(
                self.dev,
                custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
                )
            except IOError as e:
                self.dev_status = False
                print("open dev error", e)
        if self.CDC:
            try:
                self.serial_port = serial.Serial(port=self.serial_port_num, baudrate=115200, timeout=1)
                if self.serial_port.is_open:
                    print("CDC device opened successfully.")
                else:
                    print("Failed to open CDC device.")
            except serial.SerialException as e:
                print("Error opening CDC device:", e)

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
                print("收到数据:", data)  # 立马打印收到的数据
                self.send_data.emit(data)
        except Exception as e:
            print("send error", e)
            self.close_device()
    def receive_data(self, expect_len=64, total_timeout_ms=2000):
        """
        循环读取短 report 并累积直到达到 expect_len 或超时。
        hid.read(n, timeout_ms=...) 每次返回一个 report/chunk，长度不一定等于 expect_len。
        """
        buf = []
        start = time.time()
        try:
            while (time.time() - start) * 1000 < total_timeout_ms:
                chunk = self.dev.read(64, timeout_ms=5000)
                if not chunk:
                    continue
                print("chunk len:", len(chunk), chunk)
                buf.extend(chunk)
                if len(buf) >= expect_len:
                    data = buf[:expect_len]
                    print("收到完整累积数据:", len(data), data)
                    self.send_data.emit(data)
                    return data
            if buf:
                print("超时，收到部分数据:", len(buf), buf)
                self.send_data.emit(buf)
                return buf
            return None
        except Exception as e:
            print("receive error", e)
            self.close_device()

    def run(self):
        if self.HID:
            print("HID tool thread start")
            if not self.dev_status:
                print("Device not opened, exiting thread.")
                return
            while self.dev_status:
                try:
                    #core.write_msg.put([0x01, 0x02, 0x03, 0x04])  # 一直发送命令
                    msg = self.write_msg.get(timeout=1)
                    if msg:
                        self.send_command(msg)
                        print("Sent command:", msg)
                except queue.Empty:
                    # 增加自动接收数据并打印
                    self.receive_data()
            print("HID tool stop")
        if self.CDC:
            print("CDC tool start")
            if not self.serial_port or not self.serial_port.is_open:
                print("CDC device not opened, exiting.")
                return
            while self.serial_port.is_open:
                try:
                    # 从队列获取数据，固定为64字节，修改为1s超时
                    #core.write_msg.put([0xA0, 0x16,powername]) # 一直发送命令
                    msg = self.write_msg.get(timeout=1)
                    if msg:
                        # 补齐到64字节
                        if len(msg) < 64:
                            msg += [0] * (64 - len(msg))
                        elif len(msg) > 64:
                            msg = msg[:64]
                        data_to_send = bytes(msg)
                        self.serial_port.write(data_to_send)
                        print("Sent CDC data:", [f"{b:02X}" for b in data_to_send])
                       # 等待回复，2s超时
                        start_time = time.time()
                        received_data = b''
                        while time.time() - start_time < 1:
                            if self.serial_port.in_waiting > 0:
                                received_data += self.serial_port.read(self.serial_port.in_waiting)
                                # 如果协议有定长可加判断
                                break
                            time.sleep(0.05)  # 每次等待50ms
                        if received_data:
                            print("Received CDC data:", [f"{b:02X}" for b in received_data])
                            self.send_data.emit(list(received_data))
                        else:
                            print("No CDC data received (timeout).")
                except queue.Empty:
                    print("queue.Empty.")
                    pass
                except Exception as e:
                    print("CDC communication error:", e)
                    break
            print("CDC tool stop")
 # ...existing code...

if __name__ == "__main__":
    list_devices()
    core = USBToolCore()
    #宏开关
    core.CDC=False#⚠️
    core.HID=True#⚠️
if core.HID:
    #选择设备
    core.vid=0x8888 #for GTB
    core.pid=0xEFEF  #for GTB
    ############################################
    #打开该设备
    core.open_device()
    # 向该设备发送第一条数据,持续发送在run函数里修改
    #core.write_msg.put([0x01, 0x02, 0x03, 0x04])
    core.run()
if core.CDC:
    core.serial_port_num = 'COM41'  # ⚠️⚠️⚠️⚠️⚠️替换为实际的串口号 , 注意避免其他串口工具占用该串口
    ''  # ⚠️⚠️⚠️⚠️⚠️替换为实际的串口号 , 注意避免其他串口工具占用该串口
    core.open_device()
    #core.write_msg.put([0xA0, 0x14,0,0,0,0,0,0,0,0]) #ELVSS关不掉
    # 向该设备发送第一条数据,持续发送在run函数里修改
    # GET_ID
    #core.write_msg.put([0xA0,0x10])#ok
    #time.sleep(1)
    #GET_SW_VERSION
    #core.write_msg.put([0xA0,0x11])#ok
    #time.sleep(1)
    # VOL_SET  ELVDD:0,ELVSS:1,VCC2,IOVCC:3  ra xb IOVCC 4，VCI 5，VSP，6，VSN，7
    # float to int8_t array
    vol = 3300  # Example volume level
    vol_array = list(struct.pack('f', vol))  # 4字节float
    powername = 0x5 # iovcc打开VCI也开，设置默认打开两个，检查使能

    #core.write_msg.put([0xA0, 0x12,powername] + vol_array)
    # LIM_SET
    lim = 3300  # Example volume level
    lim_array = list(struct.pack('f', lim))  # 4字节float

    #core.write_msg.put([0xA0, 0x13,powername] + lim_array)
    # ALL_POWER_EN
    # core.write_msg.put([0xA0, 0x14,1,1,1,1,1,1,1,1])
    #time.sleep(2)
    # SINGLE_POWER_EN
    #core.write_msg.put([0xA0, 0x15,powername,1])
    #time.sleep(2)
    # SINGLE_VOL_GET
    #core.write_msg.put([0xA0, 0x16,0])
    #core.write_msg.put([0xA0, 0x16,1])
    # core.write_msg.put([0xA0, 0x16,2])
    # core.write_msg.put([0xA0, 0x16,3])
    # core.write_msg.put([0xA0, 0x16,4])
    core.write_msg.put([0xA0, 0x15,4,1])
    # core.write_msg.put([0xA0, 0x16,6])
    # core.write_msg.put([0xA0, 0x16,7])
    #time.sleep(2)
    # SINGLE_CUR_GET
    #core.write_msg.put([0xA0, 0x14,1,1,1,1,1,1,1,1])
   # core.write_msg.put([0xA0, 0x15,5,1])
    #time.sleep(2)
    #core.write_msg.put([0xA0, 0x14,1,1,1,1,1,1,1,1])
    # core.write_msg.put([0xA0, 0x14,0,0,0,0,0,0,0,0])
    #time.sleep(2)

    core.run()