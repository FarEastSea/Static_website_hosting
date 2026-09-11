# 使用宝塔部署 Atlas v2

本文采用单 Uvicorn 进程加宝塔 Nginx 双域名反向代理。HTTPS、证书续期和 HTTP 跳转全部由宝塔管理，Atlas 应用内不处理证书。

## 目录和账号

示例部署目录为 `/www/wwwroot/atlas`，运行账号为 `www`：

```text
/www/wwwroot/atlas/
├── atlas/
├── migrations/
├── web/dist/
├── data/
├── alembic.ini
├── pyproject.toml
└── .env
```

让运行账号拥有 `data/` 的读写权限，代码和 `web/dist` 只需读取权限。

```bash
chown -R www:www /www/wwwroot/atlas/data
chmod -R u+rwX,go-rwx /www/wwwroot/atlas/data
```

## 安装和构建

```bash
cd /www/wwwroot/atlas
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --require-hashes -r requirements.lock
python -m pip install --no-deps .

cd web
pnpm install --frozen-lockfile
pnpm build
cd ..
```

复制 `.env.example` 为 `.env`，至少修改：

```dotenv
ATLAS_ENV=production
ATLAS_DATA_DIR=/www/wwwroot/atlas/data
ATLAS_ADMIN_HOSTS=admin.example.com
ATLAS_SITES_HOSTS=sites.example.com
ATLAS_FORCE_SECURE_COOKIES=1
ATLAS_TRUST_FORWARDED_HOST=1
ATLAS_AUTO_MIGRATE=1
ATLAS_LOG_LEVEL=INFO
```

生产环境缺少双域名或使用常见默认初始化密码时，Atlas 会拒绝启动。原服务器仍可保留 `SSM_` 变量，v2 会兼容读取并打印弃用提示；迁移完成后再逐步改名。`SSM_SESSION_SECRET` 不再使用，切换后所有用户需重新登录。

## Uvicorn 进程

在宝塔“进程守护管理器”创建一个进程：

```bash
/www/wwwroot/atlas/.venv/bin/uvicorn atlas.main:app \
  --host 127.0.0.1 \
  --port 8000 \
  --workers 1 \
  --proxy-headers \
  --forwarded-allow-ips 127.0.0.1
```

工作目录设为 `/www/wwwroot/atlas`，运行用户设为 `www`，开启开机启动和异常重启。不要配置多个 worker；SQLite、文件发布锁和后台回收任务按单进程部署模型设计。

首次启动会执行 `alembic upgrade head`。如果同一 data 目录含 v1 `app.db` 且还没有 `atlas.db`，默认先自动迁移；失败时进程不会监听端口，详情在 `data/migration-report-*.json` 和同名 `.log`。

## 创建两个站点

在宝塔创建：

1. `admin.example.com`：管理控制台和 `/api/v1`；
2. `sites.example.com`：只允许 `/sites/`、`/api/runtime/`、`/api/v1/health/`。

两个站点都不需要 PHP。分别在宝塔申请证书并启用“强制 HTTPS”。然后把 [deploy/nginx-atlas.conf](../deploy/nginx-atlas.conf) 中对应 server 的 location 内容合并到宝塔生成的配置；不要覆盖宝塔维护的证书路径。

反向代理必须保留原始 Host 和协议，否则 Atlas 无法执行双域名隔离和安全 Cookie 策略。管理域名访问 `/sites/` 时，Atlas 会跳转到站点域名；站点域名访问控制台或管理 API 会返回 404。

## 验证

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health/live
curl -fsS http://127.0.0.1:8000/api/v1/health/ready

curl -I https://admin.example.com/
curl -I https://sites.example.com/api/v1/health/ready
curl -I https://sites.example.com/api/v1/sites       # 应为 404
curl -I https://admin.example.com/sites/example/     # 应跳转到站点域名
```

登录控制台后发布一个测试站点，验证 `/sites/{slug}/` 和 `/api/runtime/{slug}.json`。检查公开 HTML 响应带有 sandbox CSP，管理端响应带有严格 CSP 和 `X-Request-ID`。

## 更新与回滚

更新前备份整个 `data/`，然后停止 Uvicorn、更新代码、安装依赖、重新构建 `web/dist`，最后执行：

```bash
.venv/bin/alembic upgrade head
```

再启动 Uvicorn并检查 ready。v1 到 v2 的专项回滚见 [migration-from-v1.md](migration-from-v1.md)。普通 v2 更新回滚时，应同时恢复同一时间点的代码、`atlas.db` 和 `storage/`。

## 本次升级注意事项

停止全部旧 Uvicorn 进程后再升级：锁协议已从删除过期文件改为内核锁，不支持新旧进程共用存储。残留 `.lock` 文件可保留；进程退出自动释放占用。`ATLAS_LOCK_STALE_SECONDS` 仅兼容读取，不再用于抢锁。

代理必须覆盖 `X-Forwarded-Host` 和 `X-Forwarded-Proto`，并将 Uvicorn 绑定在回环地址，之后才设置 `ATLAS_TRUST_FORWARDED_HOST=1`。未开启时应用忽略这些原始头；Uvicorn 对可信代理已处理的协议仍有效。升级后验证管理域名跳转到站点域名仍为 HTTPS。

Nginx 示例顶部的 `map`、`limit_req_zone`、`upstream` 放在 `http` 级别且只定义一次；每个站点再合并其 `server` 配置。管理 API、登录、公开资源分别限流，超限返回 429，健康探针不计入限流。`/assets/` 直接读取构建产物，缺失文件返回 404，仅成功响应长期缓存。HSTS 仅在 HTTPS 响应中发出。

使用 `nginx -t` 校验后再重载；该配置在本地代码检查不能替代目标宝塔 Nginx 的实际验收。限流和响应头作用域依据 [Nginx 限流文档](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html) 与 [响应头文档](https://nginx.org/en/docs/http/ngx_http_headers_module.html)。
