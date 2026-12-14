# iPhone 有线连接

本预览版面向 Raspberry Pi CM0 版 Cardputer Zero、Debian 13 ARM64 和 iOS 17.4 及以上的 iPhone。仅支持 USB 数据线。请用自己的测试设备，避免在导航期间模拟位置。

## 首次使用

1. 安装应用包后，在启动 APPLaunch 的同一普通用户账户下打开终端，联网运行 `locationzero setup`。此命令会在 `~/.local/share/locationzero/venv` 安装 [pymobiledevice3 11.77.0](https://pypi.org/project/pymobiledevice3/11.77.0/) 及其依赖。安装包本身不含这些依赖。
2. 按 [M5Stack 使用指南](https://docs.m5stack.com/zh_CN/compute/cardputerzero/usage) 将 USB Switch 拨到 **Host**。用左侧 USB-A 或主机侧 USB-C 数据口连接一部已解锁的 iPhone。右侧 USB-C2 可给 Zero 供电。之前用过 ADB 或手柄桥接的设备还需确认 Linux 已恢复 USB 主机模式。
3. 在首页连接手机。iPhone 弹出提示后，选择信任并在手机上输入密码。若超时，请解锁后重试。开启「设置 → 隐私与安全性 → 开发者模式」，按 iPhone 提示重启并确认。若开关尚未出现，可先试一次下步命令，或参考 [Apple 开发者模式说明](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device)。
4. 退出应用，在同一账户下运行 `locationzero mount`。首次挂载开发者镜像可能需要联网下载和个性化签名。手机重启或系统更新后若模拟失败，重新执行这一步。
5. 打开 Location Zero，连接手机并选择预设点。在 iPhone 地图中检查定位变化。模拟时保持应用打开、数据线连接。

## 清除模拟与取消配对

- 首页显示本次会话最后一次成功发送并收到应答的模拟坐标。应用不读取手机的实际 GPS 位置，也无法确认其他 App 使用了哪些位置数据。
- 「清除定位」调用 [DVT 的 stopLocationSimulation](https://github.com/doronz88/pymobiledevice3/blob/master/pymobiledevice3/services/dvt/instruments/location_simulation.py)。这个命令不等待 iPhone 回执。**通常可先尝试清除，无需一开始就重启。** 请在手机地图中验证。仍未恢复时可重启 iPhone。
- 正常退出时会尝试通过原会话清除模拟并释放隧道。强制关机、拔线或连接中断时无法保证清除。可重新连接后再次执行「清除定位」。
- 取消配对前先清除模拟。确认后只向当前 USB 连接的手机发送本机的取消配对请求。配对记录由 [pymobiledevice3 与 usbmuxd](https://github.com/doronz88/pymobiledevice3/blob/master/pymobiledevice3/lockdown.py) 管理。同一台 Zero 上共享该配对的其他工具也可能需要重新信任。应用不提供批量删除，连接多部手机或中途更换设备都会停止操作。

## 验证范围

USB 后端使用 [iOS 17.4+ 用户态隧道](https://doronz88.github.io/pymobiledevice3/latest/guides/network-stacks/) 和一个持续运行的 DVT 会话。测试使用模拟传输层，不会连接真实手机。可在项目目录运行 `python3.13 -B tests/test_phone.py`。仍需在 Zero 与目标手机上验证首次安装、挂载、配对、模拟持续性、取消配对和清除效果，特别是 USB 供电与实际峰值内存。
