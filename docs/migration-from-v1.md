# 从 Atlas v1 迁移

Atlas v2 迁移以“旧数据只读、随时可回滚”为最高原则。迁移器不会更新或删除 v1 的 `app.db`、`sites/`、`recycle_bin/`；发布文件通过硬链接复用，跨文件系统时才复制。

## 迁移内容

- `users` 一比一迁移。旧 salt 和 PBKDF2 哈希封装在新 `password_hash` 中，算法标记为 `pbkdf2_sha256:120000`；首次成功登录后透明升级为 Argon2id。
- `sites` 按 slug upsert。`config_json.entry_file` 优先，其余键归档在报告；`root_dir` 不进入新库。
- `site_releases` 按站点和版本 upsert。新 `rel_path` 为 `releases/{version}`，文件数、体积、manifest、checksum 全部按磁盘重算。
- `status='active'` 的旧版本回填为站点活动版本；没有活动行时选择最大版本。
- 没有 release 行但仍有文件的站点合成版本 1。
- `recycle_bin/` 目录登记为 `kind=legacy` 的回收项，并按目录时间加保留期计算到期时间。
- 审计日志全量迁移，`actor` 进入 `actor_name`，旧详情封装到 `details_json`。
- `site_links` 不迁移；条数和每条明细写入报告。

迁移按 username、slug、站点+版本等自然键执行 upsert，重复运行不会产生重复记录。

## 一、迁移前备份

1. 记录当前 v1 版本和启动命令。
2. 停止 v1 Uvicorn，避免备份时继续写 WAL。
3. 备份整个旧 data 目录，而不只是 `app.db`：

   ```bash
   cp -a /www/wwwroot/atlas/data /www/backup/atlas-data-v1-$(date +%Y%m%d-%H%M%S)
   ```

4. 确认备份包含 `app.db`、可能存在的 `app.db-wal`/`app.db-shm`、`sites/` 与 `recycle_bin/`。
5. 重新启动 v1；后续演练对线上目录只读。

## 二、只读演练

先用全新的输出目录做 dry-run。dry-run 只读取旧库表和配置，生成报告，不创建 `atlas.db`。

```bash
rm -rf /tmp/atlas-v2-drill
ATLAS_ENV=development \
ATLAS_DATA_DIR=/tmp/atlas-v2-drill \
python -m atlas.cli migrate \
  --legacy-data /www/wwwroot/atlas/data \
  --dry-run
```

检查 `/tmp/atlas-v2-drill/migration-report-*.json`：

- `status` 应为 `dry-run`；
- `errors` 应为空；
- `legacy_users`、`legacy_sites`、`legacy_releases` 与线上查询一致；
- `discarded_site_links.count` 和明细符合预期；
- `archived_config` 已记录不再支持的自由配置键。

然后在同一个演练输出目录执行完整迁移：

```bash
ATLAS_ENV=development \
ATLAS_DATA_DIR=/tmp/atlas-v2-drill \
python -m atlas.cli migrate --legacy-data /www/wwwroot/atlas/data
```

再次运行相同命令验证幂等性。两个成功报告都必须满足 `status=success`、`errors=[]`，且用户、站点、版本、审计计数不增长。

## 三、演练校验

迁移器自动执行以下硬校验，任何一项失败都会使整体迁移失败：

- 新旧用户数一致；
- 新旧站点数一致；
- 版本数等于旧 release 行数加合成版本数；
- 每个活动站点存在活动版本，且可在磁盘解析入口文件。

另外建议人工抽查：

```bash
ATLAS_ENV=development ATLAS_DATA_DIR=/tmp/atlas-v2-drill \
uvicorn atlas.main:app --host 127.0.0.1 --port 18000

curl -I http://127.0.0.1:18000/sites/<slug>/
curl http://127.0.0.1:18000/api/runtime/<slug>.json
curl http://127.0.0.1:18000/api/v1/health/ready
```

使用一个 v1 账号登录，确认旧密码仍可用；成功后该账号会自动升级为 Argon2id。确认 `releases.rel_path` 没有绝对路径，`users` 没有 `is_admin`，数据库没有 `site_links`。

## 四、正式切换

1. 在宝塔中停止 v1 Uvicorn。
2. 再次完整备份生产 `data/`。
3. 部署 v2 代码、Python 依赖和 `web/dist`。
4. 保持 `ATLAS_DATA_DIR` 指向原生产 data 目录，并确保：

   ```dotenv
   ATLAS_AUTO_MIGRATE=1
   ATLAS_ADMIN_HOSTS=admin.example.com
   ATLAS_SITES_HOSTS=sites.example.com
   ATLAS_FORCE_SECURE_COOKIES=1
   ```

5. 启动单个 Uvicorn 进程。启动器检测到 `app.db` 且没有 `atlas.db` 时自动迁移；迁移失败会拒绝启动、清除本次新建的不完整 `atlas.db`，保留失败报告以便修复后重试。
6. 检查最新生产报告为 `success` 且零错误，再访问 ready 健康检查、管理端和抽样站点。
7. 切换宝塔 Nginx 双域名配置。

v2 服务端会话不使用 `SSM_SESSION_SECRET`。切换后所有用户都必须重新登录一次，这是预期行为。

## 五、回滚

1. 停止 v2 Uvicorn。
2. 把宝塔 Nginx upstream 切回 v1 端口或部署目录。
3. 启动保留的 v1 代码与原 v1 环境变量。
4. v1 继续读取原 `app.db` 和 `sites/`；它们从未被 v2 修改。
5. 验证 v1 健康检查和抽样站点。

不需要为了回滚删除 `atlas.db` 或 `storage/`。将它们保留作问题分析；若之后重新演练，请使用新的输出目录，或在明确确认目标为 v2 新数据后再归档。绝不要删除原 v1 `app.db`、`sites/` 和迁移前备份。
