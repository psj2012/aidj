"""NPU 可用性体检：不看纸面参数，直接让它跑一个矩阵乘。"""
import time

import numpy as np
import openvino as ov
import openvino.opset13 as ops

core = ov.Core()
print("可用设备:", core.available_devices)
for d in core.available_devices:
    try:
        print(f"  {d}: {core.get_property(d, 'FULL_DEVICE_NAME')}")
    except Exception as e:
        print(f"  {d}: <{e}>")

# 一个 512x512 的矩阵乘，够小、纯静态，任何设备都该能跑
p = ops.parameter([1, 512], np.float32, name="x")
w = ops.constant(np.random.rand(512, 512).astype(np.float32))
model = ov.Model([ops.matmul(p, w, False, False)], [p], "probe")
x = np.random.rand(1, 512).astype(np.float32)

for dev in core.available_devices:
    try:
        t0 = time.monotonic()
        cm = core.compile_model(model, dev)
        t_compile = time.monotonic() - t0
        infer = cm.create_infer_request()
        infer.infer({0: x})            # 预热
        t0 = time.monotonic()
        n = 200
        for _ in range(n):
            infer.infer({0: x})
        per = (time.monotonic() - t0) / n * 1000
        print(f"  {dev:4s} 编译 {t_compile:6.2f}s   512×512 matmul {per:6.3f} ms/次")
    except Exception as e:
        print(f"  {dev:4s} 不可用：{str(e).replace(chr(10),' ')[:200]}")
