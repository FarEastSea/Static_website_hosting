# Atlas 静态站点管理器

Atlas 是一个轻量、自托管的静态网站发布与管理系统。它使用 FastAPI、SQLite 和原生 HTML/CSS/JavaScript 构建，无需前端构建流程，可在网页中完成管理员初始化、站点发布、版本回滚和成员维护。

## 功能

- 首次访问网页创建管理员，无需在命令行配置默认账号。
- 上传 ZIP、HTML 或 HTM 文件并立即发布。
- 每个站点使用 `/sites/{slug}/` 独立访问路径。
- 原子化发布、历史版本查看和一键回滚。
- 站点启停、名称与描述修改、软删除。
- 多管理员、登录限流和最后一个管理员保护。
- 管理域名与站点域名隔离。
- 健康检查、审计日志和运行时站点发现接口。

## 快速开始

需要 Python 3.11 或更高版本。

```bash
python -m venv .venv
```

激活虚拟环境：

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
source .venv/bin/activate
```

安装并启动：

```bash
pip install -e .
uvicorn app.main:app --reload
```

打开 <http://127.0.0.1:8000/admin>。首次运行会显示初始化向导，在网页中创建首位管理员；之后使用该账号登录。项目不再创建 `admin / admin123` 默认账号。

常用地址：

- 管理控制台：<http://127.0.0.1:8000/admin>
- API 文档：<http://127.0.0.1:8000/docs>
- 存活检查：<http://127.0.0.1:8000/api/health/live>
- 就绪检查：<http://127.0.0.1:8000/api/health/ready>

## 发布站点

登录控制台，在“发布”区域填写名称、可选访问路径和描述，然后选择文件：

- 单个 HTML/HTM 文件会保存为 `index.html`。
- ZIP 根目录必须包含 `index.html`。
- 如果 ZIP 只有一个顶层目录，且该目录含 `index.html`，系统会自动将它识别为站点根目录。

slug 仅支持小写字母、数字和连字符，长度为 3–64 个字符；留空时系统根据站点名称生成。再次发布已有站点会创建新版本，验证成功后才切换当前版本。

## 配置原则

本地使用通常无需创建 `.env`。管理员账号通过首次运行向导创建，其余默认值足以在 `127.0.0.1` 开发和体验。

生产部署仍应通过环境变量设置与进程启动强相关、安全敏感且无法在运行中安全变更的参数：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `SSM_ENV` | `development` | 生产环境设为 `production` |
| `SSM_SESSION_SECRET` | 开发默认值 | 生产环境必须设置随机密钥 |
| `SSM_ADMIN_HOSTS` | 不限制 | 生产环境必须设置管理域名 |
| `SSM_SITES_HOSTS` | 未配置 | 生产环境必须设置站点域名 |
| `SSM_FORCE_SECURE_COOKIES` | `0` | HTTPS 生产环境设为 `1` |
| `SSM_DATA_DIR` | `./data` | 数据根目录 |
| `SSM_MAX_UPLOAD_BYTES` | `52428800` | 单次上传上限，默认 50 MB |
| `SSM_MAX_UNZIPPED_BYTES` | `209715200` | 解压后上限，默认 200 MB |
| `SSM_MAX_FILES_PER_SITE` | `5000` | 单站点最大文件数 |
| `SSM_MAX_RELEASES_PER_SITE` | `20` | 单站点保留版本数 |
| `SSM_LOGIN_RATE_LIMIT` | `5` | 每分钟登录尝试次数 |
| `SSM_LOG_LEVEL` | `INFO` | 日志级别 |

自动化部署如需跳过网页向导，可同时设置 `SSM_ADMIN_USERNAME` 和 `SSM_ADMIN_PASSWORD`。它们仅在数据库没有用户时生效；不设置则进入网页初始化流程。完整示例见 [.env.example](.env.example)。

生产模式会在启动时拒绝默认密码、默认 Session 密钥以及缺少双域名配置等不安全设置。网页向导不会绕过这些检查。

## 生产部署

建议将管理控制台与用户上传内容部署在不同域名：

```dotenv
SSM_ENV=production
SSM_SESSION_SECRET=替换为随机长字符串
SSM_ADMIN_HOSTS=admin.example.com
SSM_SITES_HOSTS=sites.example.com
SSM_FORCE_SECURE_COOKIES=1
```

启动服务后，通过管理域名打开 `/admin` 创建首位管理员。宝塔 Nginx 反向代理、进程守护和 HTTPS 配置参见[宝塔部署指南](docs/deploy-with-baota.md)。

## 数据与备份

默认运行数据位于 `data/`：

```text
data/
├── app.db
├── locks/
├── recycle_bin/
└── sites/
    └── {slug}/
        ├── current/
        ├── releases/
        └── staging/
```

迁移或备份时应同时保存数据库和整个 `data/sites/`。运行数据已由 `.gitignore` 排除。

## 开发与测试

```bash
pip install -e ".[dev]"
pytest -q
ruff check app tests
node --check static/admin/app.js
```

项目无需安装前端依赖，修改 `static/admin/` 后刷新浏览器即可。

## License

本项目使用 [MIT License](LICENSE)。
