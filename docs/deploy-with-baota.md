# 宝塔面板部署指南

本指南使用两个域名指向同一个 Atlas 服务，以隔离管理后台和用户上传的静态内容。

## 1. 准备项目

服务器需要 Python 3.11+ 和 Nginx。在宝塔终端中执行：

```bash
cd /www/wwwroot/static-site-manager
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

这是唯一必需的项目安装步骤；管理员账号在服务启动后的网页向导中创建。

## 2. 设置生产环境

复制示例配置：

```bash
cp .env.example .env
```

编辑 `.env`，至少修改以下值：

```dotenv
SSM_ENV=production
SSM_SESSION_SECRET=替换为随机且足够长的字符串
SSM_ADMIN_HOSTS=admin.yourdomain.com
SSM_SITES_HOSTS=sites.yourdomain.com
SSM_FORCE_SECURE_COOKIES=1
```

可用以下命令生成 Session 密钥：

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

无需配置管理员用户名和密码。首次通过管理域名访问 `/admin` 时，网页会引导创建首位管理员。自动化部署如需跳过向导，才同时设置 `SSM_ADMIN_USERNAME` 与 `SSM_ADMIN_PASSWORD`。

生产模式会在启动时校验 Session 密钥和双域名设置，缺少安全配置时会拒绝启动。

## 3. 配置 Python 项目

在宝塔“Python 项目管理器”中添加项目：

- 项目路径：`/www/wwwroot/static-site-manager`
- Python 环境：项目内 `.venv`
- 启动命令：`.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000`
- 勾选开机启动和进程守护

如果项目管理器支持环境变量，也可直接在那里填写上述 `SSM_*` 配置而不创建 `.env`。

## 4. 配置两个反向代理

在宝塔中分别创建：

- `admin.yourdomain.com`：管理后台。
- `sites.yourdomain.com`：公开静态站点。

两者都反向代理到 `http://127.0.0.1:8000`，并传递这些请求头：

```nginx
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Forwarded-Host $host;
```

为两个域名申请并启用 HTTPS。管理域名可访问管理 API；站点域名只允许 `/sites/*`、`/api/runtime/*` 和健康检查接口。

## 5. 完成网页初始化

1. 打开 `https://admin.yourdomain.com/admin`。
2. 在首次运行向导中填写管理员用户名和强密码。
3. 完成后会自动登录，可直接上传第一个站点。

初始化接口在已有任意用户后立即关闭，不能用来覆盖或创建第二个首位管理员。

## 6. 验证与维护

```bash
curl http://127.0.0.1:8000/api/health/live
curl http://127.0.0.1:8000/api/health/ready
```

更新项目：

```bash
cd /www/wwwroot/static-site-manager
git pull
source .venv/bin/activate
pip install -e .
# 随后在宝塔中重启 Python 项目
```

定期备份整个 `data/` 目录，它同时包含 SQLite 数据库和站点文件。

## 常见问题

| 现象 | 处理方式 |
| --- | --- |
| 生产模式启动失败 | 检查 `.env` 中 Session 密钥、两个域名和 Secure Cookie 配置 |
| 首次打开只显示登录页 | 数据库中已有用户；使用已有账号登录 |
| 登录成功后仍回到登录页 | 确认入口确实使用 HTTPS，且代理传递 `X-Forwarded-Proto` |
| 站点域名访问管理 API 返回 404 | 这是预期的域名隔离行为 |
| 图片或样式不加载 | 站点资源应使用相对路径，不要写死根路径 |
