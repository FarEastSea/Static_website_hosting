# Atlas

Atlas 是一个自托管的静态网页托管管理系统。它提供版本化发布、即时回滚、回收站、成员与会话管理、审计日志，以及管理域名和站点域名的强制隔离。v2 使用 FastAPI、SQLAlchemy、Alembic 与 React 重写，并能只读迁移 v1 生产数据。

## 主要能力

- HTML/HTM/ZIP 安全发布：限制上传体积、解压体积、文件数和版本数，拒绝路径穿越与 ZIP 符号链接。
- 每次发布生成不可变版本，线上版本只由 `sites.active_release_id` 决定；服务端不依赖 `current` 符号链接解析文件。
- Argon2id 密码、服务端不透明会话、HttpOnly Cookie，以及 SQLite 落库登录限流。
- 站点删除进入回收站，后台任务按保留期清理；所有管理操作进入审计日志。
- 深色优先的中文 React 控制台，支持键盘导航、命令面板、表格/卡片视图和真实上传进度。
- 保留 `/sites/{slug}/**` 与 `/api/runtime/{slug}.json` 两个 v1 公开 URL。

## 快速开始

需要 Python 3.12、Node.js 和 pnpm。开发环境可以不配置双域名。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --require-hashes -r requirements-dev.lock
python -m pip install --no-deps -e .

cd web
pnpm install --frozen-lockfile
pnpm build
cd ..

cp .env.example .env
# 本地开发时把 ATLAS_ENV 改为 development，并可清空两个 HOSTS
uvicorn atlas.main:app --host 127.0.0.1 --port 8000
```

首次访问管理域名会进入 `/setup` 三步向导。也可在空库首次启动前设置 `ATLAS_BOOTSTRAP_USERNAME` 和 `ATLAS_BOOTSTRAP_PASSWORD`。生产环境只运行一个 Uvicorn 进程，由宝塔 Nginx 负责 HTTPS 与双域名反向代理。

### 开发命令

```bash
# 后端
pytest -q
ruff check atlas tests
black --check atlas tests
mypy atlas

# 前端
cd web
pnpm typecheck
pnpm lint
pnpm test
pnpm build
```

## 配置

配置从 `.env` 和环境变量读取。`ATLAS_` 变量优先；v2 会兼容常用的 `SSM_` 同名变量并记录弃用警告。

| 变量 | 默认值 | 说明 |
| --- | ---: | --- |
| `ATLAS_ENV` | `development` | `production` 会启用生产配置硬校验 |
| `ATLAS_DATA_DIR` | `./data` | 数据库、存储、锁与迁移报告根目录 |
| `ATLAS_ADMIN_HOSTS` | 空 | 管理域名列表；生产环境必填 |
| `ATLAS_SITES_HOSTS` | 空 | 公开站点域名列表；生产环境必填且不能与管理域名重合 |
| `ATLAS_TRUST_FORWARDED_HOST` | `false` | 仅在后端不可直连且代理覆盖转发头时开启；宝塔示例配置设为 `1` |
| `ATLAS_SESSION_HOURS` | `8` | 会话有效小时数 |
| `ATLAS_LOCK_STALE_SECONDS` | `300` | 兼容旧配置，现已不参与锁判断；内核在进程退出时自动释放锁 |
| `ATLAS_FORCE_SECURE_COOKIES` | `false` | HTTPS 环境应设为 `1` |
| `ATLAS_MAX_UPLOAD_BYTES` | `52428800` | 单次上传大小上限 |
| `ATLAS_MAX_UNZIPPED_BYTES` | `209715200` | ZIP 解压后总大小上限 |
| `ATLAS_MAX_FILES_PER_SITE` | `5000` | 单个发布版本文件数上限 |
| `ATLAS_MAX_RELEASES_PER_SITE` | `20` | 单站点版本上限；发布时剪枝最旧非活动版本 |
| `ATLAS_LOGIN_RATE_LIMIT` | `5` | 一分钟内、每个 IP+用户名允许的失败次数 |
| `ATLAS_RECYCLE_RETENTION_DAYS` | `7` | 回收项自动清理保留天数 |
| `ATLAS_AUTO_MIGRATE` | `true` | 无 `atlas.db` 且检测到 `app.db` 时自动迁移 |
| `ATLAS_LOG_LEVEL` | `INFO` | Python 日志级别 |
| `ATLAS_BOOTSTRAP_USERNAME` | 空 | 可选的首次启动管理员用户名 |
| `ATLAS_BOOTSTRAP_PASSWORD` | 空 | 可选的首次启动管理员密码，至少 10 位 |

生产环境启动时会拒绝缺少双域名、两个域名重合或使用常见默认初始化密码的配置。v2 会话不再依赖 `SSM_SESSION_SECRET`；切换后所有用户需要重新登录一次。

## 数据布局

```text
data/
├── atlas.db
├── app.db                         # v1 旧库，仅迁移读取
├── sites/                         # v1 旧站点，仅迁移读取
├── migration-report-*.json
├── migration-report-*.log
├── locks/
│   └── {slug}.lock
└── storage/
    ├── sites/{slug}/
    │   ├── releases/{version}/
    │   └── current -> releases/{version}
    ├── recycle/{uuid}/
    └── tmp/
```

数据库使用 SQLite WAL。`current` 只方便 Nginx 直出；Atlas 处理公开请求时始终通过数据库中的 `active_release_id -> releases.rel_path` 定位文件。版本表只保存相对路径。

## v1 数据迁移

上线前先做演练：

```bash
ATLAS_DATA_DIR=/tmp/atlas-v2-drill \
python -m atlas.cli migrate --legacy-data /www/wwwroot/atlas/data --dry-run

ATLAS_DATA_DIR=/tmp/atlas-v2-drill \
python -m atlas.cli migrate --legacy-data /www/wwwroot/atlas/data
```

迁移会先复制 `app.db`、`app.db-wal`、`app.db-shm` 只读快照；旧数据库、`data/sites/` 与 `data/recycle_bin/` 永远不会被修改或删除。正式切换和回滚步骤见 [从 v1 迁移](docs/migration-from-v1.md)。

## 备份与恢复

同时备份数据库和 `data/storage/`，两者必须来自同一时间点。最稳妥的方式是短暂停止 Uvicorn 后复制整个 `data/`。不停机备份数据库时使用 SQLite 在线备份 API 或 `sqlite3 data/atlas.db ".backup '/backup/atlas.db'"`，不要只复制 WAL 工作中的主数据库文件。

恢复时停止 Uvicorn，恢复 `atlas.db` 与对应的 `storage/`，确认属主和权限，再启动并访问 `/api/v1/health/ready`。v1 原始 `app.db` 与 `sites/` 应至少保留到迁移验收和回滚窗口结束。

## 部署

宝塔部署说明见 [docs/deploy-with-baota.md](docs/deploy-with-baota.md)，Nginx 双域名示例在 [deploy/nginx-atlas.conf](deploy/nginx-atlas.conf)。应用不实现 SSL、证书或自定义域名管理，也不依赖 Docker、Redis、Postgres。

## 许可证

见 [LICENSE](LICENSE)。

## 检查与依赖更新

`/api/v1/health/live` 返回进程存活状态；`/api/v1/health/ready` 在数据库查询失败或存储目录缺失时返回 HTTP 503。它不是全盘文件完整性检查。

Python 依赖范围定义在 `pyproject.toml`，完整解析结果在 `uv.lock`，pip 部署使用带哈希的 `requirements.lock`；开发检查使用 `requirements-dev.lock`。更新依赖后同步导出并运行全部检查：

```bash
uv lock --upgrade
uv export --locked --no-dev --no-emit-project --format requirements-txt --output-file requirements.lock
uv export --locked --extra dev --no-emit-project --format requirements-txt --output-file requirements-dev.lock
```

GitHub Actions 在 Windows 和 Linux 执行后端检查，在 Linux 执行前端严格类型检查、lint、测试及构建。`httpx2` 为当前 Starlette 测试客户端所用依赖，保留此名称。
