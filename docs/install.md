# 在 Cardputer Zero 上安装 Location Zero

适用 Raspberry Pi CM0 版 Cardputer Zero、Debian 13 Trixie ARM64 和 APPLaunch。安装包只含应用与界面资源。首次打开会自动准备 Python 通信组件。iPhone 开发者镜像另行准备。安装和运行时占用会大于安装包本身。

## 安装软件

将 `locationzero_0.1.0-6_arm64.deb` 复制到 Zero，切换到所在目录。确认第一条命令显示 `arm64` 后继续。

```sh
dpkg --print-architecture
sudo apt install ./locationzero_0.1.0-6_arm64.deb
```

只有安装系统软件这一步需要管理员权限。APT 根据需要安装 Python、[venv](https://packages.debian.org/trixie/python3-venv)、[Pillow](https://packages.debian.org/trixie/python3-pil)、[usbmuxd](https://packages.debian.org/trixie/usbmuxd) 等依赖。包本身没有安装脚本，不会在安装时执行 pip 或设置开机自启。

在 APPLaunch 打开 Location Zero。首次打开时，应用通过当前用户的 `locationzero-setup.service` 从 PyPI 下载并验证 [pymobiledevice3 11.77.0](https://pypi.org/project/pymobiledevice3/11.77.0/) 及依赖。准备期间可以切到选点页，编辑点位或退出应用。服务在用户会话中继续工作，重复打开不会重复安装。准备好后回到首页即可连接手机。

安装失败时，请检查网络和存储空间，在首页按 Enter 重试。通信环境安装在 `~/.local/share/locationzero/venv`，不修改系统 Python。升级时复用已验证的环境。排查问题时可用同一普通账户执行 `locationzero ready` 检查状态，或用 `locationzero setup` 手动重试。卸载软件包时保留用户目录中的环境、设置和缓存。

## 准备 iPhone

1. 停止占用 USB 的手柄桥接等应用，按 [M5Stack 的 USB 说明](https://docs.m5stack.com/zh_CN/compute/cardputerzero/usage) 将开关拨到 Host。用数据线把一部解锁的 iPhone 接到 Zero 左侧 USB-A 或 USB-C1。需要补电时可从右侧 USB-C2 供电。
2. 如果 iPhone 已弹出「信任」，先在手机上完成验证。打开 **Location Zero**，从首页按 Enter 连接。若此时才弹出「信任」，先在手机上完成验证，输入密码期间不要按连接键。完成后再按一次 Enter。首次启用「设置 → 隐私与安全性 → 开发者模式」时，iPhone 可能要求重启并再次确认。再次解锁手机，退出 Location Zero。
3. 保持 Zero 联网，在 Zero 终端或通过 Wi-Fi SSH 执行下面的命令。

   ```sh
   locationzero mount
   ```

   该命令只在检测到一部 USB 设备时调用 [pymobiledevice3 的镜像挂载命令](https://doronz88.github.io/pymobiledevice3/latest/cli/mounter/)。它可能下载开发者磁盘镜像并向 Apple 的签名服务器申请设备专用签名。此步骤可能占用较多存储和内存，建议先关闭其他应用。不会主动替换已挂载的镜像。

4. 回到 APPLaunch 打开 **Location Zero**，从首页连接，再选择预设。iPhone 重启后若开发者服务不可用，可重做第 3 步。请在手机地图应用中核对实际效果。详见 [USB 与定位说明](usb.md)。

若设备无法识别，先核对 USB 角色和数据线。可用普通账户在 Zero 终端运行 `lsusb`（需安装 usbutils）检查是否枚举出 Apple 设备。若设备已识别但应用报告依赖缺失，检查当前账户是否与 APPLaunch 相同，再运行 `locationzero setup`。
