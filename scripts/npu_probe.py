"""探测 Intel NPU 能不能直接吃 Kokoro 的 ONNX 计算图。

结论预期（写在前面，跑完对照）：
- NPU 插件要求静态 shape，Kokoro 是动态序列长度 → 大概率编译失败；
- 即使编译成功，82M 模型在 NPU 上也不会比 CPU 快多少，NPU 的价值在低功耗。
"""
import time

import openvino as ov

core = ov.Core()
print("可用设备:", core.available_devices)
for d in core.available_devices:
    try:
        print(f"  {d}: {core.get_property(d, 'FULL_DEVICE_NAME')}")
    except Exception as e:
        print(f"  {d}: <{e}>")

path = r"D:\AIDJ\models\kokoro\model.int8.onnx"
model = core.read_model(path)
print("\n输入:", [(i.get_any_name(), str(i.get_partial_shape()), str(i.get_element_type())) for i in model.inputs])
print("输出:", [(o.get_any_name(), str(o.get_partial_shape())) for o in model.outputs[:4]], "...")

for dev in ("CPU", "GPU", "NPU"):
    if dev not in core.available_devices:
        print(f"\n{dev}: 不在可用设备里")
        continue
    t0 = time.monotonic()
    try:
        cm = core.compile_model(model, dev)
        print(f"\n{dev}: 编译成功，用时 {time.monotonic() - t0:.1f}s")
    except Exception as e:
        msg = str(e).replace("\n", " ")[:500]
        print(f"\n{dev}: 编译失败（{time.monotonic() - t0:.1f}s）：{msg}")
