# FireGuard 公开演示部署

## 部署前确认

- 这是演示项目，不应直接作为企业生产系统使用。
- 公开访问会让所有拿到演示账号的人都能进入系统；正式上线前需要接入企业账号、权限审计、限流和备份。
- 当前功能包含图片上传。若使用不带持久磁盘的免费实例，服务重启后上传图片会丢失。

## 推荐方案

使用 Render 的 Docker Web Service + Render Postgres，并挂载持久磁盘保存上传图片。

需要在 Render 页面自行确认套餐与费用后，再创建服务；不要把 `.env` 或 DeepSeek 密钥提交到 GitHub。

## Render 环境变量

在 Render 服务的 Environment 页面添加：

| 变量 | 值 |
| --- | --- |
| `DATABASE_URL` | Render Postgres 提供的 Internal Database URL |
| `AUTH_SECRET` | 新生成的至少 32 位随机字符串 |
| `DEEPSEEK_API_KEY` | 你自己的 DeepSeek API Key |
| `DEEPSEEK_MODEL` | `deepseek-v4-flash` |
| `UPLOAD_DIR` | `/var/data/uploads`（仅在已挂载持久磁盘时使用） |
| `APP_ENV` | `production` |

Dockerfile 会自动使用 Render 提供的 `PORT`，健康检查路径填写 `/health`。

## GitHub 发布步骤

1. 在 GitHub 新建一个**空的私有仓库**，建议命名 `fireguard-demo`，不要勾选 README、.gitignore 或 License。
2. 将项目推送到该仓库。`.env` 已被 Git 忽略，仍请在提交前检查其中没有密钥。
3. 在 Render 点击 **New → Blueprint** 或 **Web Service**，连接该仓库。
4. 选择 Docker 部署；创建 Postgres 数据库；在服务中填入上面的环境变量。
5. 若需要保留现场和整改图片，给 Web Service 挂载持久磁盘：挂载路径 `/var/data/uploads`。
6. 首次部署后打开 `https://你的域名/health`，确认返回 `ok`，再访问首页测试登录、巡检、整改、复查和知识库。

## 部署后必测

- 未登录请求知识库接口应被拒绝。
- 四种角色分别登录后，菜单与按钮权限正确。
- 巡检上传、整改上传均能显示；重启服务后图片仍存在（仅持久磁盘方案）。
- DeepSeek 密钥未出现在浏览器代码、Git 提交或日志中。
