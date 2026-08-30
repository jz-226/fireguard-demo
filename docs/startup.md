# 启动文档

## 前置条件

- Docker Desktop（开启 Docker Compose）
- 可用端口：`8000` 和 PostgreSQL 的内部容器端口

## 本地启动

在 `fireguard` 目录执行：

```bash
docker compose up --build
```

启动完成后访问：

- Web 演示：`http://localhost:8000/`
- 健康检查：`http://localhost:8000/health`
- OpenAPI：`http://localhost:8000/docs`

停止服务：

```bash
docker compose down
```

如需同时删除演示数据库卷（会清除全部本地演示工单），执行：

```bash
docker compose down -v
```

## 环境变量

复制 `.env.example` 为 `.env` 后可修改 PostgreSQL 演示账号。不要把真实密码或真实业务数据提交到仓库。
