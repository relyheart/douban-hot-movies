# 豆瓣热映电影桌面端工具

一款本地运行的 Windows 桌面小工具，数据源为豆瓣电影。打开即展示所选城市「正在热映」电影列表，支持切换城市、搜索电影，点击电影可查看详情（简介、评分、演职员等）。

## 功能

- **正在热映**：启动后自动加载所选城市的热映电影列表（海报 + 片名 + 评分）。
- **城市切换**：内置豆瓣全部支持城市，支持拼音模糊筛选；上次选择会被记住。
- **搜索**：支持按片名搜索豆瓣电影（豆瓣搜索为全国范围，不区分城市）。
- **电影详情**：点击任意电影弹出详情页，展示海报、评分与评价人数、年份/地区/片长、导演/主演、完整简介。
- **离线友好**：海报带磁盘缓存，重复打开不重复下载。

## 技术栈

| 层次 | 选型 |
| --- | --- |
| 语言 | Python 3.10+ |
| GUI | PySide6（Qt for Python） |
| 网络 | requests（Session 复用、重试 + 指数退避） |
| 解析 | 正则 + JSON（豆瓣网页内嵌数据 / 移动端 JSON 接口） |
| 打包 | PyInstaller（`--windowed` 单目录 exe） |

## 目录结构

```
├── src/                  # 完整源代码
│   ├── main.py           # 程序入口
│   └── app/
│       ├── api/          # 豆瓣客户端、HTML/JSON 解析、异常定义
│       ├── models/       # City / Movie / MovieDetail 数据模型
│       ├── ui/           # 主窗口、详情弹窗、后台工作线程
│       └── utils/        # 常量、配置与海报磁盘缓存
├── assets/               # 应用图标
├── build.bat             # Windows 一键打包脚本
├── requirements.txt      # 运行依赖
└── README.md
```

## 本地运行

```bat
git clone <仓库地址>
cd douban-hot-movies
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src\main.py
```

## 打包步骤

方式一（推荐）：双击运行 `build.bat`，完成后产物为单个可执行文件 `dist\DoubanHotMovies.exe`（首次启动解压约需几秒，属正常现象）。

方式二（手动）：

```bat
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --windowed --onefile --name DoubanHotMovies --icon assets\app.ico src\main.py
```

## 发布到 Releases

1. 将代码推送到 GitHub 仓库；
2. 在仓库页选择 **Releases → Draft a new release**，新建标签（如 `v1.0.0`）；
3. 将 `dist\DoubanHotMovies.exe` 作为附件上传并发布。

## 反爬与异常处理方案

- **请求头伪装**：使用真实浏览器 UA / Accept-Language，按需携带 `Referer`（豆瓣移动端接口校验 Referer，缺失返回 403）。
- **重试与退避**：超时、403/418/429/5xx 均自动重试 3 次，间隔按 `1.5s × 次数` 线性退避。
- **解析容错**：所有字段缺失容忍；详情接口优先取移动端 JSON，失败自动回退 PC 详情页 HTML 解析。
- **UI 不阻塞**：所有网络请求放在 `QThread` 工作线程中，配合忙碌光标与状态栏提示。
- **友好降级**：城市列表加载失败时退回默认城市；海报缓存失败不影响主流程；空结果与网络错误均以弹窗 + 状态栏提示。

## 备注

- 豆瓣无公开 API，本项目仅使用其网页端公开数据，仅供学习交流。
- 豆瓣接口与页面结构可能变化，届时需同步更新 `src/app/api/parser.py`。

## 故障排除

- **提示「Read timed out」加载失败**：多为本机代理/VPN 工具（Clash、V2Ray 等）开启系统代理所致。代码已设置 `session.trust_env = False` 强制直连豆瓣（国内站点），正常情况下无需处理；若仍失败，请检查防火墙或公司网络策略。
- **首次启动 exe 较慢**：单文件打包需先解压到临时目录，约 3~10 秒属正常现象。
