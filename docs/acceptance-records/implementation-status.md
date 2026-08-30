# 实现状态与验收记录

更新日期：2026-08-29

| 能力 | 当前状态 | 验收证据/说明 |
| --- | --- | --- |
| 项目目的、数据治理、安全边界 | 已完成 | `docs/project-purpose.md`、`docs/data-governance.md` |
| Docker Compose 架构 | 已通过运行验收 | API 与 PostgreSQL 容器均健康 |
| PostgreSQL 工单与审计 | 已通过容器集成验收 | 创建、审核、整改、复查、API 重启后的持久化均已验证 |
| NLP | 已实现可解释规则基线 | `app/nlp.py`，不是 BERT 微调模型 |
| 检索 | 已实现本地混合检索基线与引用 | `app/retrieval.py`，不是 Milvus/embedding 版本 |
| 辅助决策与人工审核 | 已实现 | 任何建议均标记为人工审核；草稿工单才可审核 |
| Web 工作台 | 已实现本地演示页 | 现场研判、知识问答、任务日期/关键词/状态检索、整改闭环 |
| Vercel | 已提供静态演示入口 | `apps/vercel-demo/`；不部署核心服务 |
| 单元测试与评估脚本 | 已通过容器执行 | `5 passed`；合成样例标签召回率 `1.0` |

## 已解除的构建阻塞

Docker Desktop 经 v2rayN HTTPS 代理配置后成功拉取 `python:3.12-slim`，镜像构建已完成。构建期间发现并修复了容器内执行 pytest 时缺少项目模块路径的问题：Dockerfile 已设置 `PYTHONPATH=/app`。
