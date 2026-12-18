<div align="center">

# Helium 便携版

全自动构建的 [Helium](https://github.com/imputnet/helium) Windows x64 便携版，集成 Chrome++ 便携化组件。

[![最新版本][badge-release]][link-release]
[![总下载量][badge-downloads]][link-release]
[![构建状态][badge-build]][link-actions]
[![许可证][badge-license]][link-license]

**[⬇ 下载最新版本][link-release]** · **[📖 使用说明与常见问题][link-site]**

</div>

> 本仓库是 [Piracola/Helium_Portable](https://github.com/Piracola/Helium_Portable) 的个人自用 fork，按自身需求调整了构建与发布流程，构建产物发布在本仓库的 Releases。
>
> 想了解构建系统或新增浏览器？见 [ChromiumPortable](https://github.com/Piracola/ChromiumPortable)——本仓库仅是其构建配置之一。

## 仓库导航

- [Helium 便携版下载页](https://piracola.github.io/ChromiumPortable/helium/)：安装、更新、校验与常见问题的完整说明。
- [ChromiumPortable（主仓库/构建核心）](https://github.com/Piracola/ChromiumPortable)：Chromium 系便携版构建核心，提供可复用的自动构建、打包和发行流程。

<details>
<summary>同系列其他浏览器便携版</summary>

| 浏览器 | 仓库 |
| --- | --- |
| Google Chrome | [Piracola/Chrome-Portable](https://github.com/Piracola/Chrome-Portable) |
| Microsoft Edge | [Piracola/Edge_Portable](https://github.com/Piracola/Edge_Portable) |
| Brave | [Piracola/Brave_Portable](https://github.com/Piracola/Brave_Portable) |
| Vivaldi | [Piracola/Vivaldi_Portable](https://github.com/Piracola/Vivaldi_Portable) |
| Thorium | [Piracola/Thorium_Portable](https://github.com/Piracola/Thorium_Portable) |
| Opera | [Piracola/Opera_Portable](https://github.com/Piracola/Opera_Portable) |
| 360 极速浏览器 X | [Piracola/CSE360_Portable](https://github.com/Piracola/CSE360_Portable) |

</details>

## 项目简介

本仓库通过 GitHub Actions 定时检查 [imputnet/helium-windows](https://github.com/imputnet/helium-windows) 的 Windows 正式版发布，下载上游 x64 zip 包，由 [ChromiumPortable](https://github.com/Piracola/ChromiumPortable) Rust 构建引擎重组为 `Helium-bin` 布局并注入 Chrome++，再发布为可直接解压使用的便携版。每个新版本都会发布为独立的 GitHub Release（tag 为 `v版本号`）。

## 功能特性

- 用户数据与缓存保存在与 `Helium` 文件夹**同级**的 `Data`、`Cache` 目录，随解压目录整体移动
- 集成 Chrome++，以下功能均已默认启用，可在 `Helium\chrome++.ini` 中调整或关闭：
  - 双击关闭标签页、保留最后一个标签页
  - 悬停标签栏时滚轮切换标签页
  - 新建前台标签页打开地址栏内容或书签
  - 免验证系统登录密码即可查看已保存密码
  - 支持右键关闭标签、老板键、翻译快捷键、按键映射、启动/退出钩子等扩展（默认未启用，详见 `chrome++.ini`）
- 阻断 Helium Windows 的整体自动更新，防止官方安装器在 C 盘创建另一份 Helium；安全组件更新不受影响
- 关闭默认浏览器检查，便携版不会主动要求修改系统默认应用
- 跟随 Helium Windows x64 正式版自动检查和发布
- 每个新版本单独发布一个 Release（tag 为 `v版本号`），历史版本始终保留可下载
- 压缩包名为 `Helium_版本号.7z`，并附带同名 `.sha256` 文件，可用 `sha256sum -c Helium_版本号.7z.sha256` 校验

## 快速开始

**安装**

1. 访问 [Releases](https://github.com/TuringRiff/Helium_Portable/releases/latest) 下载最新压缩包。
2. 解压到任意目录。
3. 运行 `开始.bat` 在解压根目录生成 `Helium.lnk` 快捷方式，或直接启动 `Helium\chrome.exe`。

**更新**

删除旧版 `Helium` 文件夹，把新版压缩包里的 `Helium` 解压到同一位置即可。与它同级的 `Data`、`Cache` 保持原样，不要移进 `Helium` 里面——书签、密码和全部配置都在 `Data`，放错位置浏览器会当成全新配置启动（重要数据建议先备份 `Data`）。

**卸载**

删除 `Helium` 文件夹，以及与它同级的 `Data`、`Cache` 目录。便携版不写注册表，删完即卸载干净；只删 `Helium` 的话，`Data` 里的浏览记录和已保存的密码会留在原地。

<details>
<summary>更改数据目录位置</summary>

打开 `Helium\chrome++.ini`，在 `[general]` 下修改 `data_dir` 与 `cache_dir`（默认值分别为 `%app%\..\Data`、`%app%\..\Cache`，其中 `%app%` 表示 `chrome.exe` 所在目录）：

```ini
[general]
data_dir=D:\HeliumData\Data
cache_dir=D:\HeliumData\Cache
```

注意：`chrome++.ini` 使用 **UTF-16（Unicode）** 编码，用记事本或编辑器保存时请保持原编码不变，修改前请先退出全部 Helium 窗口。

</details>

<details>
<summary>C 盘已出现 Helium 安装版</summary>

Helium Windows 自带的 WinSparkle 更新器会把官方安装器安装到
`%LOCALAPPDATA%\imput\Helium\Application`。安装版和便携版使用同一组浏览器注册名，
所以安装过程会把原本指向便携版的默认浏览器路径覆盖成 C 盘路径。

1. 先关闭所有 Helium 窗口。
2. 在 Windows「设置 > 应用 > 已安装的应用」中卸载 Helium。
3. 下载并双击 [清理Helium安装版注册表.bat](清理Helium安装版注册表.bat)，然后允许管理员权限。它是一个完整的单文件工具，只清理 Helium 的默认应用注册与关联，不会删除浏览器文件、用户数据或注册便携版。
4. 如果卸载后 `%LOCALAPPDATA%\imput\Helium\Application` 仍存在，确认里面没有需要的数据后再删除 `Helium` 文件夹。
5. 启动 Helium 便携版，在浏览器内部点击“设为默认浏览器”。

清理前，脚本会把涉及的注册表项备份到 `%LOCALAPPDATA%\HeliumPortable\RegistryBackups`。它不依赖同目录下的其他文件，可以单独下载到任意位置运行。如需只查看计划清理的项目，可在命令行运行 `清理Helium安装版注册表.bat --dry-run`，演练模式不会修改注册表。

2026-07-28 之后构建的便携版会在 Chrome++ 层和快捷方式层同时把整体更新清单指向保留的无效域名，从而阻断安装器下载。
旧版用户可在 `Helium\chrome++.ini` 的 `command_line=` 末尾追加：

```text
--custom-update-server-url=https://updates.invalid/ --no-default-browser-check
```

</details>

**本地构建**（Windows x64，使用 `Piracola/ChromiumPortable` 预编译的 Rust 构建引擎 `v2.6`）

```powershell
# 下载并解压预编译的构建引擎（内置 setdll / Chrome++）
gh release download v2.6 --repo Piracola/ChromiumPortable --pattern 'portable-builder-windows-x64.zip*' --dir _engine
Expand-Archive _engine\portable-builder-windows-x64.zip -DestinationPath _engine -Force

# 可选：设置 GITHUB_TOKEN 以避免 GitHub API 匿名限流
$env:GITHUB_TOKEN = "<token>"
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . build
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . archive
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . verify
```

版本检查与发布都由独立的 `scripts/release.py` 完成（仅依赖 Python 3 标准库，无需 `pip install`、检出 `ChromiumPortable` 或配置 `PYTHONPATH`）。`check` 直接查询 tag `v版本号` 对应的 release 是否已存在且同时带有压缩包与 `.sha256` 校验文件，以此决定要不要构建；`publish` 先以草稿创建 release，压缩包与 `.sha256` 校验文件上传完成后才转为正式发布（若存在更高版本则显式保留原有 `latest` 标记），因此不会出现能看到却下载不到的 release。同一版本重新构建时会原地更新该 release；可运行 `python -m unittest discover -s tests -v` 执行回归测试，更多细节见 `CLAUDE.md`。

## 致谢

| 项目 | 说明 |
| --- | --- |
| [imputnet/helium](https://github.com/imputnet/helium) | Helium 浏览器源码 |
| [imputnet/helium-windows](https://github.com/imputnet/helium-windows) | Helium Windows 构建发布 |
| [Bush2021/chrome_plus](https://github.com/Bush2021/chrome_plus) | Chrome++ 便携化组件 |
| [Piracola/ChromiumPortable](https://github.com/Piracola/ChromiumPortable) | 通用便携版构建核心 |
| [Piracola/Helium_Portable](https://github.com/Piracola/Helium_Portable) | 本仓库的 fork 来源 |

## 许可证

本仓库构建脚本遵循 MIT 许可证。Helium、Chromium 与 Chrome++ 的版权归各自项目所有。

---

<div align="center">

<sub>原项目由 <b>Piracola</b> 构建与维护 · <a href="https://github.com/Piracola/Helium_Portable">Piracola/Helium_Portable</a></sub>

<sub>本 fork 由 <b>TuringRiff</b> 自用维护</sub>

</div>

<!-- 徽标定义：中文标签需 percent-encode，否则 shields.io 无法解析。 -->
<!-- 修改标签文字时请一并更新编码，例如 最新版本 -> %E6%9C%80%E6%96%B0%E7%89%88%E6%9C%AC -->
[badge-release]: https://img.shields.io/github/v/release/TuringRiff/Helium_Portable?display_name=tag&style=flat-square&color=5b5bd6&label=%E6%9C%80%E6%96%B0%E7%89%88%E6%9C%AC
[badge-downloads]: https://img.shields.io/github/downloads/TuringRiff/Helium_Portable/total?style=flat-square&color=2ea043&label=%E6%80%BB%E4%B8%8B%E8%BD%BD%E9%87%8F
[badge-build]: https://img.shields.io/github/actions/workflow/status/TuringRiff/Helium_Portable/build.yml?branch=main&style=flat-square&label=%E6%9E%84%E5%BB%BA%E7%8A%B6%E6%80%81
[badge-license]: https://img.shields.io/github/license/TuringRiff/Helium_Portable?style=flat-square&color=6e7681&label=%E8%AE%B8%E5%8F%AF%E8%AF%81

[link-release]: https://github.com/TuringRiff/Helium_Portable/releases/latest
[link-site]: https://piracola.github.io/ChromiumPortable/helium/
[link-actions]: https://github.com/TuringRiff/Helium_Portable/actions/workflows/build.yml
[link-license]: https://github.com/TuringRiff/Helium_Portable/blob/main/LICENSE
