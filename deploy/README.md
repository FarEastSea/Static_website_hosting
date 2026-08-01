# 部署文件

- `nginx-atlas.conf`：管理域名与公开站点域名的 Nginx 示例。
- 完整宝塔步骤见 `docs/deploy-with-baota.md`。

宝塔启用 HTTPS 后会维护 `listen 443 ssl` 和证书路径。合并 location 时保留宝塔生成的 SSL 内容，不要在 Atlas 应用或仓库中存放私钥。
