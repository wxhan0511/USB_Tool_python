import sys
print(sys.executable)      # 当前 Python 解释器路径
print(sys.path)            # 模块搜索路径列表
sys.path.append(r'D:\pyproject\USB_Tool\cython-hidapi')
import hid