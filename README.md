# Atlas 静态站点管理

Atlas 是一个轻量、可自托管的静态网站发布与管理系统。它提供简洁的管理控制台，可以上传单个 HTML 文件或完整 ZIP 站点包，并通过独立路径对外提供访问。

项目使用 FastAPI、SQLite 和原生 HTML/CSS/JavaScript 构建，无需前端构建流程，适合个人服务器、小型团队、内部文档与轻量展示站点。

## 核心能力

- 上传 ZIP、HTML 或 HTM 文件并立即发布。
- 每个站点使用 /sites/{slug}/ 独立访问路径。
- 原子化版本发布，上传期间不影响当前版本。
- 查看发布历史并一键回滚。
- 站点启停、重命名、描述修改与软删除。
- 删除文件进入回收目录，降低误删风险。
- 多管理员账户、登录限流和最后一个管理员保护。
- 管理域名与站点域名隔离。
- 浅色、深色及跟随系统主题。
- 健康检查、审计日志和运行时站点发现接口。

## 环境要求

- Python 3.11 或更高版本
- Windows、Linux 或 macOS
- 生产环境建议使用 HTTPS 和反向代理

## 快速开始

### 创建虚拟环境

Windows PowerShell：

    python -m venv .venv
    ..venvScriptsActivate.ps1

Linux 或 macOS：

    python3 -m venv .venv
    source .venv/bin/activate

### 安装项目

推荐直接安装项目及其依赖：

    pip install -e .

安装测试和代码检查工具：

    pip install -e ".[dev]"

也可以使用兼容保留的依赖文件：

    pip install -r requirements.txt

### 启动

    uvicorn app.main:app --reload

启动后访问：

- 管理控制台：http://127.0.0.1:8000/admin
- API 文档：http://127.0.0.1:8000/docs
- 存活检查：http://127.0.0.1:8000/api/health/live
- 就绪检查：http://127.0.0.1:8000/api/health/ready

开发环境首次启动会自动创建默认管理员：

- 用户名：admin
- 密码：admin123

默认凭据仅供本地开发使用，生产部署必须修改。

## 发布站点

在控制台的“发布”区域填写站点名称、访问路径和描述，然后选择站点文件。

支持以下格式：

- 单个 HTML 或 HTM 文件：自动保存为站点的 index.html。
- ZIP 文件：压缩包根目录必须包含 index.html。
- 仅有一个顶层目录的 ZIP：该目录包含 index.html 时会被识别为站点根目录。

slug 只能包含小写字母、数字和连字符，长度为 3–64 个字符。未填写时系统会根据站点名称自动生成。

再次发布现有站点会创建完整的新版本。新版本验证成功后才会切换为当前版本，旧版本仍可用于回滚。

## 配置

复制示例配置：

Windows PowerShell：

    Copy-Item .env.example .env

Linux 或 macOS：

    cp .env.example .env

主要环境变量：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| SSM_ENV | development | 运行环境，生产环境使用 production |
| SSM_ADMIN_USERNAME | admin | 首次初始化的管理员用户名 |
| SSM_ADMIN_PASSWORD | admin123 | 首次初始化的管理员密码 |
| SSM_SESSION_SECRET | 开发默认值 | Session 签名密钥 |
| SSM_ADMIN_HOSTS | 不限制 | 管理端域名，多个值用逗号分隔 |
| SSM_SITES_HOSTS | 未配置 | 静态站点内容域名 |
| SSM_FORCE_SECURE_COOKIES | 0 | HTTPS 环境应设为 1 |
| SSM_DATA_DIR | ./data | 数据根目录 |
| SSM_MAX_UPLOAD_BYTES | 52428800 | 单次上传上限，默认 50 MB |
| SSM_MAX_UNZIPPED_BYTES | 209715200 | 解压后上限，默认 200 MB |
| SSM_MAX_FILES_PER_SITE | 5000 | 单站点最大文件数 |
| SSM_MAX_RELEASES_PER_SITE | 20 | 单站点保留版本数 |
| SSM_LOGIN_RATE_LIMIT | 5 | 每分钟登录尝试次数 |
| SSM_LOG_LEVEL | INFO | 日志级别 |

完整配置及注释见 [.env.example](.env.example)。

生产模式会拒绝默认管理员密码、默认 Session 密钥以及未配置管理域名或站点域名等不安全配置。

## 域名隔离

生产环境推荐将管理控制台与用户上传的静态内容部署在不同域名：

    SSM_ADMIN_HOSTS=admin.example.com
    SSM_SITES_HOSTS=sites.example.com
    SSM_FORCE_SECURE_COOKIES=1

这样可以避免上传站点的脚本与管理控制台共享同一浏览器源。访问管理域名下的 /sites/ 路径时，系统会重定向到站点域名。

反向代理示例见 [宝塔部署文档](docs/deploy-with-baota.md)。

## 数据目录

默认运行数据位于 data/：

    data/
    ├── app.db
    ├── locks/
    ├── recycle_bin/
    └── sites/
        └── {slug}/
            ├── current/
            ├── releases/
            └── staging/

运行数据已由 .gitignore 排除。迁移或备份时应同时保存数据库和整个 data/sites/ 目录。

## 公共接口

启用中的站点可以读取运行时配置：

    GET /api/runtime/{slug}.json

该接口返回当前站点、其他启用站点、站点关联信息和平台能力，可用于共享导航或跨站发现。

健康检查：

    GET /api/health/live
    GET /api/health/ready

live 用于确认进程存活；ready 会检查数据库、存储目录和剩余磁盘空间。

## 开发与测试

运行测试：

    pytest -q

运行覆盖率测试：

    pytest --cov=app --cov-report=term-missing

运行静态检查：

    ruff check app tests

检查前端 JavaScript：

    node --check static/admin/app.js

项目不需要安装前端依赖。修改 static/admin/ 下的文件后刷新浏览器即可查看效果。

## 项目结构

    .
    ├── app/
    │   ├── api/             # 认证、站点、用户、版本和健康接口
    │   ├── middleware/      # 安全响应头、域名过滤和请求日志
    │   ├── services/        # 存储、发布、锁与审计服务
    │   ├── auth.py
    │   ├── config.py
    │   ├── database.py
    │   ├── main.py
    │   └── models.py
    ├── data/sites/.gitkeep
    ├── docs/
    ├── static/admin/        # 无构建流程的管理控制台
    ├── tests/
    ├── .env.example
    ├── pyproject.toml
    └── requirements.txt

## 安全建议

- 上线前修改默认管理员密码和 Session 密钥。
- 管理端和静态站点使用不同域名。
- 生产环境启用 HTTPS 和安全 Cookie。
- 不要将 .env、SQLite 数据库或站点文件提交到 Git。
- 定期备份数据库与站点文件。
- 根据服务器容量调整上传、解压和版本数量限制。
- 使用低权限系统账户运行服务。

## License

当前项目尚未声明开源许可证。如需公开分发，请先补充 LICENSE 文件。