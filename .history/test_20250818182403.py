import sys
print(sys.executable)      # 当前 Python 解释器路径
print(sys.path)            # 模块搜索路径列表
sys.path.append('D:\pyproject\USB_Tool\cython-hidapi')  # 添加 hidapi 模块路径
import hid