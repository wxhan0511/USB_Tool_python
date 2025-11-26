import queue
import time

import hid
import numpy as np
from PySide6.QtCore import QObject, Signal

import algo.cali_func as cf
import common.convert
from device.rm55 import Rm55
from view.burn_tool.fw_config import FirmwarePacket


class GcDevCore(QObject):
    send_data = Signal(list)
    send_cali_data = Signal(list)
    cali_finished = Signal()
    sig_cal_cali_arg = Signal(int, int)
    def __init__(self):
        super().__init__()
        self.gc_dev = hid.device()
        self.gc_dev_pid = 0x3505
        self.gc_dev_vid = 0xc251
        self.write_msg = queue.Queue()
        self.cali_flag = False
        self.async_flag = True
        self.params = None
        self.res_cali_gear_en = None
        self.rm55 = None
        self.run_flag = True
        self.dev_status = False
        self.run_mode = 0
        self.wait_flag = True

    def open_device(self):
        try:
            self.gc_dev.open(self.gc_dev_vid, self.gc_dev_pid)
            self.dev_status = True
        except IOError as e:
            self.dev_status = False
            print("open dev error", e)

    def close_device(self):
        self.gc_dev.close()
        self.dev_status = False

    def debug_mode_exit(self):
        self.write_msg.put([0xff, 0x00])

    def delay(self, num):
        self.write_msg.put([0xff, 0x01, num])

    def cal_cali_arg(self, mode, channel):
        self.write_msg.put([0xff, 0x02, mode, channel])

    def set_res(self, rm55: Rm55, res):
        if self.rm55 is None:
            self.rm55 = rm55
        self.write_msg.put([0xff, 0x03, res])

    def send_command(self, command):
        if command[0] == 0xff and command[1] == 0x00:
            self.run_mode = 0
            self.wait_flag = False
            print("debug mode exit")
            self.cali_finished.emit()
            return
        elif command[0] == 0xff and command[1] == 0x01:
            print("[delay]", command[2])
            self.thread().msleep(command[2])
            self.wait_flag = False
            return
        elif command[0] == 0xff and command[1] == 0x02:
            self.sig_cal_cali_arg.emit(command[2], command[3])
        elif command[0] == 0xff and command[1] == 0x03:
            if self.rm55.status:
                print(f"[rm55] set {command[2]}")
                self.rm55.set_r_value(command[2])
                self.wait_flag = False
            else:
                print("[rm55] disconnect")
            return
        write_buf = [0]
        write_buf += command
        if len(write_buf) != 65:
            write_buf += [0 for _ in range(65 - len(write_buf))]
        try:

            self.gc_dev.write(write_buf)
            a = time.time()
            data = self.gc_dev.read(64)
            b = time.time()
            # print((b - a) * 1000)
            # print(data)
            if len(data) == 64:
                self.send_data.emit(data)
        except Exception as e:
            print("send error", e)
            self.gc_dev.close()
            self.dev_status = False

    # def lcd_write_reg(self,cmd,data):
    #     if self.async_flag:
    #         self.write_msg.put([0x80, 0x01, 0x01])
    #     else:
    #         self.send_command(
    #             [0x30, 0x00, 0x00, 0, g, b, 0x0, 0x0, 0x0, 0x00])

    def send_gamma_image(self, r, g, b):
        if self.async_flag:
            self.write_msg.put([0x80, 0x01, 0x01])
        else:
            self.send_command(
                [0x80, 0x1, 0x1, r, g, b, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0,
                 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0,
                 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0,
                 0x0, 0x0, 0x0])
            # self.send_command([0x80, 0x01, 0x00, 204, 204, 204, 204, 204, 204, 204, 204, 204, 204,204,204])

    def send_gamma_image2(self):
        if self.async_flag:
            self.write_msg.put([0x80, 0x01, 0x01])
        else:
            self.send_command(
                [0x80, 0x1, 0x0, 0x1, 0x18, 0xf6, 0x0, 0x20, 0x0, 0x0, 0x0, 0x0, 0x50, 0x66, 0x1, 0x20, 0x1, 0x0, 0x0,
                 0x0, 0x94, 0x69, 0x0, 0x20, 0x64, 0xf2, 0x0, 0x20, 0x8c, 0x85, 0x0, 0x20, 0x0, 0x0, 0x0, 0x0, 0x64,
                 0xf2, 0x0, 0x20, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x5, 0x7a, 0x12, 0x8, 0x75, 0x5e, 0x12, 0x8,
                 0x98, 0x34, 0x12, 0x8, 0x0, 0x0, 0x0, 0x61])

    def set_power_en(self, en):
        if self.async_flag:
            self.write_msg.put([0x30, 0x00, 0x00, 0x01, en])
        else:
            self.send_command([0x30, 0x00, 0x00, 0x01, en])

    def set_single_power_vol(self, name, voltage):
        if name == "vcc":
            cmd = 0x01
        elif name == "iovcc":
            cmd = 0x02
        elif name == "io":
            cmd = 0x03
        elif name == "vsn":
            cmd = 0x04
        elif name == "vsp":
            cmd = 0x05
        elif name == "vdd":
            cmd = 0x06
        elif name == "led":
            cmd = 0x07
        else:
            cmd = name
        if self.async_flag:
            self.write_msg.put([0x20, 0x06, cmd, voltage >> 8, voltage & 0xff])
        else:
            self.send_command([0x20, 0x06, cmd, voltage >> 8, voltage & 0xff])

    def send_firmware(self, packet: FirmwarePacket):
        temp_data = []
        temp_data[0] = 0x10
        temp_data[1] = 0x14
        temp_data[2] = packet.line_num >> 8
        temp_data[3] = packet.line_num & 0xff
        temp_data[4] = packet.packet_size
        for i in range(len(packet.packet_size)):
            temp_data.append(packet.data[i])

        # TODO crc32
        # uint32_t
        # crc = crc32( & temp_data[3], packet->packet_size);
        # temp_data[60 - 2] = crc >> 24;
        # temp_data[61 - 2] = crc >> 16;
        # temp_data[62 - 2] = crc >> 8;
        # temp_data[63 - 2] = crc & 0xff;

        if self.async_flag:
            self.write_msg.put(temp_data)
        else:
            self.send_command(temp_data)

    def meter_res_cali_func(self, rm55, start_res, step, times, gear):
        rm55.set_r_value(start_res)
        set_res = start_res + step
        real = []
        meter = []
        for i in range(times):
            rm55.set_r_value(set_res)
            real.append(set_res)
            #time.sleep(1)
            val = self.meter_cmd_get_single_res(0, 1, gear, 0)  # channel 0
            meter.append(val)
            set_res += step
        line = cf.CalFunc("poly", start_res, start_res + (1 + times) * step, len(real))
        cali_arg = line.solution(np.array(meter), np.array(real))

        for i in range(times):
            error_a = real[i] / meter[i]
            error_b = real[i] / (meter[i] * cali_arg[0] + cali_arg[1])
            print(error_a, error_b, real[i], meter[i] * meter[i] * cali_arg[0] + meter[i] * cali_arg[1] + cali_arg[2])
        return cali_arg[0], cali_arg[1], cali_arg[2]

    def meter_res_cali_flow(self):
        self.cali_flag = True
        self.async_flag = False

        if self.res_cali_gear_en[0] == 2:
            arg = self.meter_res_cali_func(self.rm55, 10, 40, 5, 6)
            self.send_cali_data.emit(arg)

        if self.res_cali_gear_en[1] == 2:
            arg = self.meter_res_cali_func(self.rm55, 100, 150, 5, 5)
            self.send_cali_data.emit(arg)

        if self.res_cali_gear_en[2] == 2:
            arg = self.meter_res_cali_func(self.rm55, -800, 2000, 5, 4)
            self.send_cali_data.emit(arg)

        if self.res_cali_gear_en[3] == 2:
            arg = self.meter_res_cali_func(self.rm55, -8000, 20000, 5, 3)
            self.send_cali_data.emit(arg)

        if self.res_cali_gear_en[4] == 2:
            arg = self.meter_res_cali_func(self.rm55, -80000, 200000, 5, 2)
            self.send_cali_data.emit(arg)

        if self.res_cali_gear_en[5] == 2:
            arg = self.meter_res_cali_func(self.rm55, -800000, 4000000, 5, 1)
            self.send_cali_data.emit(arg)

        self.cali_finished.emit()
        self.cali_flag = False
        self.async_flag = True
        self.thread().currentThread().exit(0)

    def meter_get_device_sw_id(self):
        if self.async_flag:
            self.write_msg.put([0xf2, 0x00, 0x00])
        else:
            self.send_command([0xf2, 0x00, 0x00])

    def meter_get_device_hw_id(self):
        if self.async_flag:
            self.write_msg.put([0xf2, 0x00, 0x01])
        else:
            self.send_command([0xf2, 0x00, 0x01])

    def meter_get_power_voltage(self, channel, cali_en):
        if self.async_flag:
            self.write_msg.put([0xf2, 0x20, 0x01, channel, cali_en])
        else:
            self.send_command([0xf2, 0x20, 0x01, channel, cali_en])

    def meter_get_single_power_voltage(self, channel, group, gear, cali_en):
        """
        获取单路电压
        :param channel:
        :param group:
        :param gear: 0 small 1 big
        :param cali_en:
        """
        if self.async_flag:
            self.write_msg.put([0xf2, 0x20, 0x06, channel, group, gear, cali_en])
        else:
            self.send_command([0xf2, 0x20, 0x06, channel, group, gear, cali_en])

    def meter_get_cali_arg(self, cali_type, pos):
        """
        读取校准参数
        :param cali_type:
            0 VOL 1 VOL single small 2 VOL single big 3 CUR uA 4 CUR mA small 5 CUR mA big 6 RES 7 DIO
        :param pos: pos
        :return:
        """
        if self.async_flag:
            self.write_msg.put([0xf2, 0x30, 0x01, cali_type, pos])
        else:
            self.send_command([0xf2, 0x30, 0x01, cali_type, pos])

    def meter_set_cali_arg(self, cali_type, pos, arg_a, arg_b, arg_c):
        """
        设定校准参数
        :param cali_type: 0 VOL 1 VOL single small 2 VOL single big 3 CUR uA 4 CUR mA small 5 CUR mA big 6 RES 7 DIO
        :param pos: pos41
        :param arg_a:
        :param arg_b:
        :param arg_c:
        :return:
        """
        list_a = common.convert.double_to_bytes(arg_a)
        list_b = common.convert.double_to_bytes(arg_b)
        list_c = common.convert.double_to_bytes(arg_c)
        write_buf = [0xf2, 0x30, 0x00, cali_type, pos]
        write_buf.extend(list_a)
        write_buf.extend(list_b)
        write_buf.extend(list_c)
        if self.async_flag:
            self.write_msg.put(write_buf)
        else:
            self.send_command(write_buf)

    def meter_cmd_get_single_res(self, pin_p, pin_n, gear, cali_en):
        """
        获取电阻二极管采样数据
        :param cali_en: 0 close 1 open
        :param gear: 1-7
        :param pin_n: 0-63
        :param pin_p: 0-63
        :return dio: mV
        """
        if self.async_flag:
            self.write_msg.put([0xf2, 0x20, 0x07, pin_p, pin_n, 1, gear, cali_en])
        else:
            self.send_command([0xf2, 0x20, 0x07, pin_p, pin_n, 1, gear, cali_en])

    def meter_cmd_get_single_dio(self, pin_p, pin_n, cali_en):
        """
        获取电阻二极管采样数据
        :param cali_en: 0 close 1 open
        :param gear: 1-7
        :param pin_n: 0-63
        :param pin_p: 0-63
        :return dio: mV
        """
        if self.async_flag:
            self.write_msg.put([0xf2, 0x20, 0x07, pin_p, pin_n, 0, 0, cali_en])
        else:
            self.send_command([0xf2, 0x20, 0x07, pin_p, pin_n, 0, 0, cali_en])

    def meter_cmd_set_freq_voltage(self, channel, voltage):
        """
        :param channel: 0-23pin
        :return:
        """
        byte_array = common.convert.float_to_bytes(voltage)
        if self.async_flag:
            self.write_msg.put(
                [0xf2, 0x20, 0x0a, 0x00, channel, byte_array[0], byte_array[1], byte_array[2], byte_array[3]])
        else:
            self.send_command(
                [0xf2, 0x20, 0x0a, 0x00, channel, byte_array[0], byte_array[1], byte_array[2], byte_array[3]])

    def meter_cmd_get_freq(self):
        if self.async_flag:
            self.write_msg.put([0xf2, 0x20, 0x0b])
        else:
            self.send_command([0xf2, 0x20, 0x0b])
        # freq = common.convert.bytes_to_float(bytes([read_buf[4 + j] for j in range(4)]))
        # duty = common.convert.bytes_to_float(bytes([read_buf[8 + j] for j in range(4)]))
        # print(freq,duty)
        # return freq,duty

    def meter_cmd_set_bias_vol(self, group, channel, vol):
        byte_array = common.convert.float_to_bytes(vol)
        if self.async_flag:
            self.write_msg.put([0xf2, 0x20, 0x08,
                                group, channel, byte_array[0], byte_array[1], byte_array[2], byte_array[3]])
        else:
            self.send_command([0xf2, 0x20, 0x08,
                               group, channel, byte_array[0], byte_array[1], byte_array[2], byte_array[3]])

    def meter_cmd_get_bias(self, cali_en, gear):
        if self.async_flag:
            self.write_msg.put([0xf2, 0x20, 0x09, cali_en, gear])
        else:
            self.send_command([0xf2, 0x20, 0x09, cali_en, gear])

    def meter_cmd_get_power_current(self, channel, cali_en, gear):
        if self.async_flag:
            self.write_msg.put([0xf2, 0x20, 0x04, channel, gear, cali_en])
        else:
            self.send_command([0xf2, 0x20, 0x04, channel, gear, cali_en])

    def meter_cmd_set_dac_value(self,channel,value):
        byte_array = common.convert.float_to_bytes(value)
        if self.async_flag:
            self.write_msg.put([0xf2, 0x10, 0x04,
                                channel, byte_array[0], byte_array[1], byte_array[2], byte_array[3]])
        else:
            self.send_command([0xf2, 0x10, 0x04,
                               channel, byte_array[0], byte_array[1], byte_array[2], byte_array[3]])

    def meter_cmd_active_cali_arg(self, active: int):
        """
        更新校准参数
        :param active:0x8e 0x8f
        :return:
        """
        print(active)
        if self.async_flag:
            self.write_msg.put([0xf2, 0x30, 0x03, active])
        else:
            self.send_command([0xf2, 0x30, 0x03, active])

    def meter_cmd_fast_read_vol(self, channel, vol):
        if self.async_flag:
            self.write_msg.put([0xf2, 0x20, 0x0c, channel, 1])
        else:
            self.send_command([0xf2, 0x20, 0x0c, channel, 1])

    def run(self):
        print("normal thread start")
        while self.run_flag:
            if self.run_mode == 0:
                try:
                    msg = self.write_msg.get(timeout=1)
                    if msg is not None:
                        self.send_command(msg)
                except queue.Empty:
                    pass
            elif self.run_mode == 1:
                msg = self.write_msg.get(timeout=1)
                if msg is not None:
                    self.send_command(msg)
                    while self.wait_flag:
                        self.thread().msleep(10)
                    self.wait_flag = True

        print("normal thread stop")
        self.thread().currentThread().exit(0)

    def meter_cmd_update_bin(self, data):
        cmd = [i for i in range(60)]
        self.send_command([0xf2, 0x00, 0x08] + cmd)

def test_download():
    dev = GcDevCore()
    dev.async_flag = False
    dev.open_device()
    start = time.time()
    for i in range(5800):
        dev.meter_cmd_update_bin(0)
        if i % 100 == 0:
            print(i)
    end = time.time()
    print(end - start)

if __name__ == '__main__':
    #test_download()
    dev = GcDevCore()
    dev.async_flag = False
    dev.open_device()
    # for i in range(5800):
    #     dev.meter_cmd_update_bin(0)
    #dev.meter_get_single_power_voltage(6, 1, 0, 1)
    dev.meter_cmd_fast_read_vol(0,0)
    # list_color_name = ["w", "r", "g", "b"]
    # list_color = [[255, 255, 255], [255, 0, 0], [0, 255, 0], [0, 0, 255]]
    # dev.send_gamma_image(0x00, 0x00, 0x00)
    # time.sleep(2)
    # for i in range(200):
    #     num = int(i % 4)
    #     print(i, num, list_color_name[num])
    #     dev.send_gamma_image(list_color[num][0], list_color[num][1], list_color[num][2])
    #     # time.sleep(0.1)
    # dev.send_gamma_image(0xff, 0xff, 0xff)
    # dev.close_device()
