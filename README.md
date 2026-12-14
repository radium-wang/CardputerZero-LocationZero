# Location Zero

在 Cardputer Zero 上用 USB 连接一部 iPhone，从预设列表选择模拟位置。适用于 Raspberry Pi CM0、Debian 13 ARM64 和 APPLaunch，面向 iOS 17.4 及以上系统。

![中文模拟界面。左上为设备首页，右上为预设选点，左下为地图占位页，右下为设置。](docs/zh.png)

[English screens](docs/en.png) · [安装步骤](docs/install.md) · [配对、开发者模式和恢复定位](docs/usb.md)

## 操作

1. 按安装说明准备依赖和开发者镜像。USB Switch 切到 Host，使用左侧 USB 数据口连接解锁的 iPhone。如果手机已弹出「信任」，先在手机上完成验证，再在首页按 Enter 或 6 连接。若按键后才弹出提示，完成验证后再按一次 Enter。
2. 连接后再按 Enter 进入选点页。上下挑选地点，按 Enter 应用并回到首页。首页显示型号、系统版本和本次模拟的地点及坐标，不读取手机的实时 GPS。保持 USB 连接和应用运行。
3. 模拟期间，首页按 **5** 直接请求停止模拟，保持手机连接和预设点不变。请在手机地图中确认，若未恢复则重启手机。正常退出时也会尝试停止本次模拟。
4. 设置页可以清除定位、取消当前手机与 Zero 的配对，或切换中英文。前两项需要二次确认，默认选中「取消」。模拟中需先清除定位才能取消配对。界面语言保存在当前账户的配置目录。

![首页模拟期间按 5 停止，发送请求后仍与手机连接](docs/stop.png)

## 管理预设点

点位可以离线编辑。选点页第二行固定为「＋ 新建点」。按上键选中这一行，再按 Enter，或在列表中按 **4** 直接新建。选中一个地点，按 **5** 编辑。上下移动使用方向键，短按 Esc 返回。

![新建、填写、插入和编辑预设点的模拟器画面](docs/editor.png)

- 名称可输入最多 24 个英文字母、数字、空格或英文标点。自定义名称在中英文界面共用，保留原名时预设的中英文译名都不变。
- 序号从 1 开始。新建默认排在末尾。输入已有序号时，其他地点自动顺移。编辑已有地点的序号可直接调整排序。
- 纬度范围为 -90 到 90，经度范围为 -180 到 180，最多保留八位小数。经纬度输入框内可直接按 J 输入小数点、R 输入负号。数字键在表单内只输入数字。
- 进入已有字段后，直接打字替换原值。左右键移动光标，退格键删除。按 Enter 进入下一项，最后一项按 Enter 保存。Tab 循环切换字段，Esc 放弃本次编辑。
- 保存后光标停在该地点。保存不会改变 iPhone 位置。按 Enter 或 **6** 才应用坐标。修改正在模拟的坐标时，首页仍显示上次实际应用的点位。

选中地点后按 **7** 打开删除确认框，核对序号、名称和坐标。默认选中「取消」，按 Esc 可直接返回。用方向键选「删除」，再按 Enter 确认。弹窗居中显示，背景中的数字快捷键暂停响应。删除后列表自动重排，删完最后一个点时光标停在「＋ 新建点」。删除正在使用的点会保留手机的当前模拟定位。如需停止模拟，按 Esc 回到首页后按 **5**。

![按 7 从选中地点打开删除确认框，默认选中取消](docs/delete.png)

首次使用读取六个[示例地点](device/places.json)。设备上保存后采用当前账户的 `~/.config/locationzero/places.json`，设置了 `XDG_CONFIG_HOME` 时使用该目录。应用升级不覆盖个人地点。模拟器使用内存数据。地图选点页仍只显示文字和小狗图。

## 常用按键

| 物理键 | 数字快捷键 | 操作 |
| --- | --- | --- |
| ← / → 或 Z / C | 3 / 9 | 上一页、下一页 |
| ↑ / ↓ 或 F / X | | 移动焦点，或在确认框内切换选项 |
| 首页 | 5 | 停止模拟。仅在本次模拟进行中显示 |
| 选点页 | 4 / 5 / 7 | 新建点、编辑选中的点、打开删除确认框 |
| Enter | 6 | 执行当前操作。删除弹窗仅接受 Enter 确认 |
| Tab | 8 | 展开、收起右侧标签。展开时用方向键预览页面，Enter 进入 |
| 短按 Esc | | 取消对话框、返回展开前的页面，或回首页 |
| 长按 Esc 约 0.75 秒 | | 退出应用。若正在和手机通信，需等待当前操作收尾 |

底部提示按官方 [Store 快捷键源码](https://github.com/CardputerZero/Store/blob/main/main/ui/appstore_shortcut_bar.cpp#L13-L64) 的 4–8 键坐标对齐。3、9 是两端的额外翻页键。9 的提示在设置页为右侧标签让位，按键仍可用。标签展开时覆盖右侧提示。

## 在 Mac 上试用

Apple Silicon Mac 上双击 [simulator/Run.command](simulator/Run.command)。按三次 Enter 可演示连接、选点和应用。模拟器只用内存中的示例手机，不会连接真机或写入偏好设置。

启动器使用 Xcode Command Line Tools、Homebrew SDL2、Python 3 和 Pillow。可直接复用 Controller Bridge 的模拟器缓存与 Python 依赖。独立使用时请安装 Pillow，并将环境变量 `LZ_EMULATOR_APP` 指向解压后的 [官方模拟器](https://github.com/CardputerZero/Emulator/releases/tag/dev-20260604-143818-b3b5b12) 应用路径。

## 构建和离线验证

在仓库根目录、装有 Pillow 的 Python 3.13 或更高版本环境中执行以下命令。构建包本身只需 Python 标准库。

```sh
python3 -m unittest discover -s tests
python3 simulator/demo.py --gallery
python3 packaging/build-deb.py
```

安装包生成在 `dist/`。首次打开自动在后台安装并验证 USB 通信组件，安装时可以先编辑点位。安装失败时在首页按 Enter 重试。iPhone 的开发者镜像需要在手机连接后单独准备。用 `./simulator/Run.command --test` 在 Mac 模拟器执行按键测试。

显示和模拟器代码复用了 Controller Bridge 的 MIT 授权实现，见 [LICENSE](LICENSE)。小狗图片由用户提供。像素字库来自 [Fusion Pixel 12px proportional](https://github.com/TakWolf/fusion-pixel-font/releases/tag/2026.11.10)，许可见 [font-license.txt](device/font-license.txt)。用装有 fontTools 和 Brotli 的 Python 运行 `python3 simulator/subset.py <官方简繁多语言的 ttf.woff2 压缩包路径>` 可重建字库。
