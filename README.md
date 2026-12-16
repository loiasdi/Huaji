# 画迹 Huaji · 把一张插画做成绘画延时视频

画迹是一款 macOS 本地绘画延时工具。拖入一张插画，它会模拟从构图、起稿到上色、细化的过程，导出 30 fps 的 MP4 视频和四张可选的封面图。画迹不会上传或改写原图。

Turn a single illustration into a simulated painting timelapse, locally on macOS.

**还没有原图？** 可以先在 [PromptHub AI 提示词库](https://prompthub.xin/?utm_source=github&utm_medium=referral&utm_campaign=huaji&utm_content=readme_intro) 里找画风和构图灵感，或试试下方的[动漫插画示例](#动漫插画示例)。已有图片可以直接使用画迹，无需注册或联网。

> **仅限个人非商业使用，禁止商用。** [查看完整许可](LICENSE)
>
> Personal, non-commercial use only. No commercial or organizational use.

## 下载安装

[下载画迹 2.2 · Apple 芯片 Mac 版 DMG](https://github.com/loiasdi/Huaji/releases/download/v2.2.0/Huaji-2.2-AppleSilicon.dmg) · [版本说明与校验文件](https://github.com/loiasdi/Huaji/releases/tag/v2.2.0)

需要 macOS 15.2 或更高版本。打开 DMG，将「画迹」拖入「应用程序」。无需安装 Python 或 Homebrew。应用使用本地临时签名，未经 Apple 公证。

## 动漫插画示例

用下面的提示词生成一张雨天街景，再把它做成 30 秒的绘画延时。留意黄雨衣和深蓝色店铺分别在什么时候上色。

```text
日系动漫插画，竖幅 3:4。雨后的蓝调时刻，
一位穿柠檬黄雨衣的短发女孩站在街角，侧身回望，怀里抱着一束白色雏菊。
深蓝色店铺在她身后，橱窗的暖光映在积水里。
半身构图，人物轮廓清晰，赛璐璐平涂，阴影简洁，背景少量细节，无文字。
```

1. **准备插画**：把提示词粘贴到 [PromptHub AI 生图工作台](https://prompthub.xin/ai-image/studio?utm_source=github&utm_medium=referral&utm_campaign=huaji&utm_content=readme_example)，生成并下载一张插画。这一步使用在线服务；已有原图可跳过。
2. **设置镜头**：将图片拖入画迹，选择「动漫平涂」「30 秒」，画布缩放选「自然」，勾选「缩放时允许旋转画布」。
3. **导出视频和封面**：勾选「另存 4 张封面素材」，点击「开始生成」。在输出目录的 `封面素材/` 里，试着把起稿和成图左右拼接，做一张前后对比封面。

**为什么视频里的笔顺和实际作画不同？** 单张成图没有图层和落笔记录，画迹只能推算绘制顺序，不能还原画师的真实笔迹。若原画靠色块和明暗塑造体积，不想看到过多勾线，可以把「动漫平涂」换成「插画厚涂」。

## 命令行快速开始

准备 Python 3.10 和支持 libx264、AAC 的 FFmpeg。以下命令在项目根目录执行。把示例图片路径换成自己的图片，输出目录必须尚不存在。

```sh
python3.10 -m venv .build/buildenv
.build/buildenv/bin/python -m pip install -r src/requirements.txt
.build/buildenv/bin/python src/paint.py ~/Pictures/input.png ~/Movies/huaji-demo \
  --seconds 30 --size 1080 --style auto --zoom auto --cursor
```

生成的视频为 `绘画延时.mp4`，关键帧在 `封面素材/` 中。如果自动识别的绘制顺序不适合原图，可以用 `--style` 手动选择。

| 参数 | 可选值或作用 |
| --- | --- |
| `--style` | `auto` 自动、`cel` 动漫平涂、`paint` 插画厚涂、`real` 写实、`ink` 黑白线稿 |
| `--zoom` | `off` 固定、`soft` 轻柔、`auto` 自然、`close` 特写 |
| `--seconds` | 6–120 秒，默认 30 秒 |
| `--size` | 720、1080、1440、1920，默认 1440 |
| `--cursor` | 显示笔尖 |
| `--no-rotate` | 禁用画布旋转 |
| `--silent` / `--no-stills` | 分别关闭笔触声、封面素材导出 |

命令行无需先构建 App。缺少原生 Vision 辅助程序时，引擎会使用几何分析估计构图，结果可能与 App 略有不同。

## 构建 macOS 应用

目标环境为 Apple 芯片 Mac、macOS 15.2 或更高版本。安装 Xcode 命令行工具和 Homebrew 版 FFmpeg，按上面的步骤创建 Python 环境并安装依赖，然后执行：

```sh
./build.sh
```

默认使用 imageio-ffmpeg 提供的编码器。要使用发布版的精简编码器，请从 Release 下载并解压编码器源码包，使用 `bash encoder-source/build-encoder.sh` 编译（需 pkg-config），再运行 `HUAJI_FFMPEG="/绝对路径/ffmpeg" ./build.sh`。

每次构建都会创建独立的 `.build/run.*` 目录，其中包含 `staging/画迹.app` 和 `画迹-2.2-AppleSilicon.dmg`。应用内置绘图引擎和 FFmpeg，使用本地临时签名，未经 Apple 公证。

打开应用，拖入图片，选择绘画方式、时长和镜头设置，点击「开始生成」。默认输出位置为「影片 → 画迹」。

## 代码与测试

- [src/main.swift](src/main.swift)：SwiftUI 界面、任务管理和 Vision 构图辅助。
- [src/paint.py](src/paint.py)：画风分析、绘制阶段、笔触与镜头调度、音视频导出。
- [src/verify.py](src/verify.py)：检查构图顺序、镜头边界、笔尖位置和最终画面。加上 `--export` 还会测试视频编码、重名保护与取消清理。

```sh
.build/buildenv/bin/python -B src/verify.py ~/Pictures/input.png --size 720 --export
```

## 许可

画迹公开源码，采用自定义的[个人非商业使用许可](LICENSE)，不是允许商用的开源许可证。

- **允许**：个人学习、修改、编译和自用，以及非商业分享自己有权发布的生成作品。
- **禁止**：公司或团队使用、接单、广告推广、制作变现内容、提供在线服务、转售或再分发软件及修改版。

本许可适用于随附该许可的版本，不追溯变更此前已授予的许可。FFmpeg 等第三方组件适用各自的许可证。
