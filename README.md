<div align="center">
  <img src="assets/logo.svg" alt="Gemini Starlight Theme Logo" width="96" height="96" />
  <h1>Gemini Starlight Theme</h1>
  <p>面向 Antigravity 的 Gemini-chan 风格纯声明式动态主题插件</p>
</div>

受 Gemini-chan（四角星与猫耳造型）启发的 Antigravity UI 动态主题包。完全基于 Antigravity 官方主题插件规范构建：**纯声明式、零 CDP 注入、零后台 Hook 或脚本、不修改任何客户端文件**。

内置 5 套可随时切换的明暗预设，每套预设均搭载 60 帧、12 FPS、5 秒无缝循环的动态 WebP 壁纸（均控制在 `4 MiB` 官方上限以内），并在聊天视图中叠加羽化磨砂阅读栏 SVG 遮罩（`chatColumn`），兼顾角色展示与正文/代码可读性（通过 WCAG AA 对比度校验）。

## 内置主题预设

| 预设名称 | 模式 | 首页 / 聊天壁纸 | 风格说明 |
| --- | --- | --- | --- |
| `Gemini Clear Sky` | Light | `assets/sky-light-home.webp` (60f, 12 FPS, 5s) | 晴空蔚蓝基调，悬浮星体与双轨彗星微光、星尘飘动与轻柔发梢微风 |
| `Gemini Sakura Violet` | Light | `assets/sakura-light-home.webp` (60f, 12 FPS, 5s) | 薰衣草粉樱色调，飘落樱花花瓣、双星光芒与柔和微风 |
| `Gemini Golden Dawn` | Light | `assets/dawn-light-home.webp` (60f, 12 FPS, 5s) | 暖金破晓色调，指尖脉冲星辉、棱镜扫光与金色浮尘 |
| `Gemini Clear Sky` | Dark | `assets/sky-dark-home.webp` (60f, 12 FPS, 5s) | 配套深靛夜空，悬浮星体、前后遮挡轨道流光与月下星尘 |
| `Gemini Starlight Prism` | Dark | `assets/prism-dark-home.webp` (60f, 12 FPS, 5s) | 失重星棱暗夜主题，指尖星辉脉冲、折射碎片扫光与月色星尘 |

每套预设在 `assets/` 目录中还保留了对应的静态 WebP 备选图（`*-home-static.webp`）与轻量动态 SVG 壁纸（`*-home.svg`、`*-chat.svg`）。所有壁纸 SVG 均遵循 `@media (prefers-reduced-motion: reduce)` 减动效偏好，并严格低于 `512 KiB` 限制。

## 效果预览

以下界面预览由 `scripts/verify_theme_plugin.py` 按 Antigravity 官方 `object-cover` 裁剪、首页渐隐遮罩与聊天阅读栏羽化遮罩模拟生成。

### Gemini Clear Sky (Light)

| 首页效果 (Home) | 聊天效果 (Chat) |
| --- | --- |
| ![Gemini Clear Sky Light 首页效果](previews/home-clear-sky.png) | ![Gemini Clear Sky Light 聊天效果](previews/chat-clear-sky.png) |

### Gemini Clear Sky (Dark)

| 首页效果 (Home) | 聊天效果 (Chat) |
| --- | --- |
| ![Gemini Clear Sky Dark 首页效果](previews/home-clear-sky-dark.png) | ![Gemini Clear Sky Dark 聊天效果](previews/chat-clear-sky-dark.png) |

### Gemini Sakura Violet (Light)

| 首页效果 (Home) | 聊天效果 (Chat) |
| --- | --- |
| ![Gemini Sakura Violet 首页效果](previews/home-sakura-violet.png) | ![Gemini Sakura Violet 聊天效果](previews/chat-sakura-violet.png) |

### Gemini Golden Dawn (Light)

| 首页效果 (Home) | 聊天效果 (Chat) |
| --- | --- |
| ![Gemini Golden Dawn 首页效果](previews/home-golden-dawn.png) | ![Gemini Golden Dawn 聊天效果](previews/chat-golden-dawn.png) |

### Gemini Starlight Prism (Dark)

| 首页效果 (Home) | 聊天效果 (Chat) |
| --- | --- |
| ![Gemini Starlight Prism 首页效果](previews/home-prism-dark.png) | ![Gemini Starlight Prism 聊天效果](previews/chat-prism-dark.png) |

<details>
<summary>展开查看 5 套动态壁纸实时循环效果（60 帧 WebP）</summary>

| 主题 | 动态壁纸原图 |
| --- | --- |
| `Gemini Clear Sky` (Light) | ![Gemini Clear Sky Light 动态壁纸](assets/sky-light-home.webp) |
| `Gemini Clear Sky` (Dark) | ![Gemini Clear Sky Dark 动态壁纸](assets/sky-dark-home.webp) |
| `Gemini Sakura Violet` (Light) | ![Gemini Sakura Violet 动态壁纸](assets/sakura-light-home.webp) |
| `Gemini Golden Dawn` (Light) | ![Gemini Golden Dawn 动态壁纸](assets/dawn-light-home.webp) |
| `Gemini Starlight Prism` (Dark) | ![Gemini Starlight Prism 动态壁纸](assets/prism-dark-home.webp) |

</details>

## 安装方式

### 方式一：直接克隆到 Antigravity 插件目录（推荐）

由于仓库根目录本身就是完整的 Antigravity 插件结构（`plugin.json`、`themes/`、`assets/`），可直接克隆安装。

**Windows (PowerShell)**

```powershell
git clone https://github.com/DoroKnight/Hakimi-theme.git "$env:USERPROFILE\.gemini\config\plugins\gemini-starlight-theme"
```

**macOS / Linux**

```bash
git clone https://github.com/DoroKnight/Hakimi-theme.git ~/.gemini/config/plugins/gemini-starlight-theme
```

### 方式二：先克隆到任意目录，再用安装脚本复制运行时文件

安装脚本会先校验清单、主题 JSON、对比度与资源完整性，并在覆盖旧版本前自动备份到系统临时目录，且仅复制运行时必需文件（`plugin.json`、`README.md`、`themes/`、`assets/`）。

**Windows (PowerShell)**

```powershell
git clone https://github.com/DoroKnight/Hakimi-theme.git
cd Hakimi-theme
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

**macOS / Linux**

```bash
git clone https://github.com/DoroKnight/Hakimi-theme.git
cd Hakimi-theme
bash ./scripts/install.sh
```

安装脚本常用参数：

- PowerShell：`-ValidateOnly`（仅校验不安装）、`-NoBackup`（跳过备份）、`-TargetDir <path>`（指定插件目录）
- Bash：`--validate-only`（仅校验不安装）、`--no-backup`（跳过备份）、`--target <path>`（指定目标目录）

## 启用与切换主题

1. 在 Antigravity 中打开 **Settings > Appearance > Preset**。
2. 选择上述任意一套预设（浅色与深色模式各自独立列示）。
3. 可随时切回 `Default` 或其他内置主题。

## 本地校验

```powershell
# PowerShell 完整结构、对比度、SVG 与 WebP 头校验
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install.ps1 -ValidateOnly
```

```bash
# macOS / Linux 结构与资源引用校验
bash ./scripts/install.sh --validate-only
```

```bash
# Python 对比度、聊天阅读栏最坏对比度与动态 WebP 帧时长/循环校验（需安装 pillow 和 numpy）
python scripts/verify_theme_plugin.py --no-render
```

若需要重新渲染 `previews/` 中的模拟预览图，去掉 `--no-render` 参数即可。

## 仓库结构

```text
Hakimi-theme/
├── plugin.json                 # Antigravity 插件清单
├── themes/                     # 5 套主题配色与壁纸配置 JSON
├── assets/                     # 动态 WebP、静态 WebP 备选、SVG 遮罩与图标
├── previews/                   # 5 套主题的首页（home-*）与聊天（chat-*）模拟预览图
├── scripts/
│   ├── install.ps1             # Windows 校验与安装脚本
│   ├── install.sh              # macOS / Linux 校验与安装脚本
│   └── verify_theme_plugin.py  # 自动化对比度与动态 WebP 校验脚本
├── .gitattributes
├── .gitignore
├── LICENSE
└── README.md
```

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
