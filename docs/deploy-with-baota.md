# 宝塔面板部署指南

使用宝塔面板对外提供公开站点托管服务，通过双域名隔离管理后台与被托管站点。

---

## 架构

```
管理员访问 admin.yourdomain.com
用户访问   sites.yourdomain.com/{slug}/
                 │
           宝塔 Nginx 反代
                 │
         FastAPI (端口 8000)
                 │
    ┌────────────┼────────────┐
    │            │            │
  SQLite     站点文件      回收站/锁
```

### 域名隔离原理

| 域名 | Origin | 可访问路由 |
|---|---|---|
| `admin.yourdomain.com` | A | 全部（管理 API、后台、文档） |
| `sites.yourdomain.com` | B | `/sites/*`、`/api/runtime/*`、`/api/health/*` |

Cookie 的 `Domain` 属性为空，浏览器按主机名自然隔离。`sites` 域名上的站点 JavaScript 无法向 `admin` 域名的 API 发送请求。

---

## 第一步：准备服务器

### 安装宝塔

```bash
# CentOS/Ubuntu 官方安装脚本
# 参考 https://www.bt.cn/
```

### 安装运行环境

在宝塔面板的"软件商店"安装：

- **Python 项目部署器**（或自行使用 Supervisor）
- **Nginx**（通常已安装）
- 如使用 HTTPS 安装 **Let's Encrypt**

---

## 第二步：上传代码并安装依赖

```bash
# 上传项目到服务器
# 假设路径 /www/wwwroot/static-site-manager

cd /www/wwwroot/static-site-manager

# 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 安装依赖
pip install -e .
# 或 pip install fastapi uvicorn[standard] python-multipart
```

---

## 第三步：配置环境变量

在项目根目录创建 `.env` 文件（参考 `.env.example`）：

```bash
# 运行环境
SSM_ENV=production

# 管理员账号（必须修改默认密码）
SSM_ADMIN_USERNAME=admin
SSM_ADMIN_PASSWORD=你的强密码

# Session 密钥（必须！生成随机值）
SSM_SESSION_SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")

# 域名配置
SSM_ADMIN_HOSTS=admin.yourdomain.com
SSM_SITES_HOSTS=sites.yourdomain.com

# 启用 Secure Cookie
SSM_FORCE_SECURE_COOKIES=1

# 数据目录（可选）
SSM_DATA_DIR=/www/wwwroot/static-site-manager/data

# 限流：每分钟每位用户最多 5 次登录尝试
SSM_LOGIN_RATE_LIMIT=5

# 每个站点最多保留 20 个版本
SSM_MAX_RELEASES_PER_SITE=20
```

> **重要**：生产环境启动时，程序会自动检查以上配置。如果 `SSM_ADMIN_PASSWORD` 为默认值或未设置 `SSM_SESSION_SECRET`，程序将拒绝启动。

---

## 第四步：配置宝塔站点

### 4.1 创建管理后台网站

1. 进入宝塔面板 → **网站** → **添加站点**
2. 域名：`admin.yourdomain.com`
3. 创建方式：**反向代理**
4. 目标 URL：`http://127.0.0.1:8000`
5. 提交后进入**设置** → **反向代理**：

```nginx
# 确保传递原始 Host
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Forwarded-Host $host;
```

6. 开启 SSL（Let's Encrypt）

### 4.2 创建站点托管网站

1. 宝塔面板 → **网站** → **添加站点**
2. 域名：`sites.yourdomain.com`
3. 创建方式：**反向代理**
4. 目标 URL：`http://127.0.0.1:8000`
5. 反向代理配置同上

> 两个站点指向**同一个** FastAPI 后端。程序通过 `X-Forwarded-Host` 请求头判断来源域名，自动限制路由访问。

---

## 第五步：配置进程守护

### 使用 Supervisor（推荐）

安装 Supervisor：

```bash
apt install supervisor
# 或 yum install supervisor
```

创建配置文件 `/etc/supervisor/conf.d/ssm.conf`：

```ini
[program:ssm]
command=/www/wwwroot/static-site-manager/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2
directory=/www/wwwroot/static-site-manager
user=www
autostart=true
autorestart=true
stderr_logfile=/var/log/ssm.err.log
stdout_logfile=/var/log/ssm.out.log
environment=
    SSM_ENV="production",
    SSM_ADMIN_USERNAME="admin",
    SSM_ADMIN_PASSWORD="你的强密码",
    SSM_SESSION_SECRET="你的随机密钥",
    SSM_ADMIN_HOSTS="admin.yourdomain.com",
    SSM_SITES_HOSTS="sites.yourdomain.com",
    SSM_FORCE_SECURE_COOKIES="1",
```

启动：

```bash
supervisorctl reread
supervisorctl update
supervisorctl start ssm
```

### 使用宝塔 Python 项目部署器

1. 宝塔面板 → **软件商店** → **Python 项目部署器**
2. 项目路径：`/www/wwwroot/static-site-manager`
3. 启动文件：`app/main.py`
4. 监听：`127.0.0.1:8000`
5. 启动方式：`uvicorn`
6. 勾选"跟随系统启动"
7. 在"环境变量"中填入上述所有 `SSM_*` 变量

---

## 第六步：验证部署

```bash
# 检查服务是否运行
supervisorctl status ssm

# 测试健康检查
curl http://127.0.0.1:8000/api/health/live
# {"status":"ok"}

curl http://127.0.0.1:8000/api/health/ready
# {"status":"ok","checks":{...}}
```

### 测试域名隔离

```bash
# 管理后台域名可以访问管理 API
curl -I https://admin.yourdomain.com/api/sites
# 200 OK

# 站点域名访问管理 API 应返回 404
curl -I https://sites.yourdomain.com/api/sites
# 404 Not Found

# 站点域名可以访问站点和运行时配置
curl -I https://sites.yourdomain.com/sites/
# 200 OK

curl https://sites.yourdomain.com/api/runtime/example.json
# 200 OK（返回站点运行时配置）
```

---

## 升级与维护

### 更新代码

```bash
cd /www/wwwroot/static-site-manager
git pull
supervisorctl restart ssm
```

### 查看日志

```bash
tail -f /var/log/ssm.out.log
tail -f /var/log/ssm.err.log
```

### 备份

建议定期备份 `data/` 目录：

```bash
tar -czf ssm-backup-$(date +%Y%m%d).tar.gz data/
```

### 磁盘空间

健康检查端点会监控磁盘空间。如果磁盘低于 50MB，readiness 检查将返回 `degraded`。

---

## 故障排查

| 现象 | 可能原因 | 解决方法 |
|---|---|---|
| 启动报 `RuntimeError` | 生产环境配置缺失 | 检查 `.env` 中所有 `SSM_*` 变量 |
| 管理后台无法登录 | 密码错误 / Cookie 未发送 | 检查 `SSM_FORCE_SECURE_COOKIES` 是否与 HTTPS 匹配 |
| 部署/回滚失败 | 站点被锁 | 等待当前操作完成，或手动删除 `data/locks/{slug}.lock` |
| 上传站点后访问 404 | 域名隔离 | 确认通过 `sites.yourdomain.com` 访问，而非 `admin.yourdomain.com` |
| 站点图片/样式不加载 | 相对路径问题 | 站点内资源应使用相对路径而非绝对路径 |

---

## 安全要点

1. **域名隔离是核心安全措施** — 务必配置 `SSM_ADMIN_HOSTS` 和 `SSM_SITES_HOSTS`
2. **定期更换管理员密码**
3. **定期更新依赖** — `pip install --upgrade -e .`
4. **监控审计日志** — 定期检查 `audit_logs` 表中异常操作
5. **及时删除不再使用的站点版本** — 节省磁盘空间
6. **回收站定期清理** — `SSM_RECYCLE_BIN_RETENTION_DAYS` 默认 7 天
