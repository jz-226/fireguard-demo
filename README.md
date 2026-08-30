# FireGuard

消防隐患智能审查与辅助决策平台（技术验证原型）。

FireGuard 面向消防巡检文本的结构化识别、法规/预案检索、整改建议草拟与人工审核留痕。它不是报警接警、消防指挥、执法或设备控制系统；所有模型结果均为待审核建议。

## 当前进度

- [x] 阶段 0：项目目的、数据治理、架构与验收基线
- [x] 阶段 1：Docker 化工程骨架
- [x] 阶段 2：NLP 数据集与离线规则基线
- [x] 阶段 3：知识库与可追溯检索基线
- [x] 阶段 4：辅助决策与人工审核闭环
- [x] 阶段 5：Web 工作台与可选在线演示入口
- [x] 阶段 6：Docker 验收、自动测试与项目文档
- [x] v0.6：整改执行、复查与闭环留痕
- [x] v0.7：筛选后的任务台账导出
- [x] v0.8：消防器材损坏/失效识别
- [x] v1.0：AI 待审核知识草稿与管理员入库闭环

## 文档入口

- [项目目的与范围](docs/project-purpose.md)
- [产品定位与适用场景](docs/product-positioning.md)
- [内置知识来源与使用边界](docs/knowledge-sources.md)
- [数据治理与标注规范](docs/data-governance.md)
- [系统架构与阶段路线](docs/architecture.md)
- [阶段 0 验收记录](docs/acceptance-records/phase-0.md)
- [v0.1 验收记录](docs/acceptance-records/v0.1.md)
- [v0.2 验收记录](docs/acceptance-records/v0.2.md)
- [普通用户操作说明](docs/user-guide.md)
- [角色协同演示说明](docs/role-demo-guide.md)
- [v0.3 UI 验收记录](docs/acceptance-records/v0.3-ui.md)
- [v0.4 知识问答验收记录](docs/acceptance-records/v0.4-knowledge.md)
- [v0.5 任务日期与检索验收记录](docs/acceptance-records/v0.5-task-search.md)
- [v0.6 整改闭环验收记录](docs/acceptance-records/v0.6-rectification-closure.md)
- [v0.7 台账导出验收记录](docs/acceptance-records/v0.7-ledger-export.md)
- [v0.8 器材失效识别验收记录](docs/acceptance-records/v0.8-facility-failure.md)
- [v0.9 企业场景知识库验收记录](docs/acceptance-records/v0.9-enterprise-knowledge.md)
- [AI 知识草稿工作流](docs/ai-knowledge-drafts.md)
- [v1.0 AI 草稿验收记录](docs/acceptance-records/v1.0-ai-knowledge-drafts.md)

## 运行状态

当前为 `v1.0` 可运行演示版本。启动后访问 `http://localhost:8000/` 使用演示工作台。BERT 微调、Milvus 向量检索与真实资料准入属于后续升级，不在本版本中虚报为已完成能力。

## AI 知识草稿（可选）

巡检员在知识库没有足够依据时，可请求 AI 生成结构化知识草稿。草稿不会自动发布；只有安全管理员审核通过后才会写入本地知识库，后续相似提问才可检索到它。

1. 复制 `.env.example` 为 `.env`。
2. 在 `.env` 填入 `AUTH_SECRET`（至少 32 位随机字符串）和你自己的 `DEEPSEEK_API_KEY`；不要放到网页、截图或 Git 仓库。
3. 运行 `docker compose up --build -d` 重建服务。

没有配置密钥时，系统不会伪造 AI 回答：问题会自动转为“待补充知识”，由安全管理员人工处理。

## 部署边界

当前 Docker 配置仅用于本机演示，服务只绑定 `127.0.0.1:8000`，不对局域网或公网开放。若要企业上线，还需要企业 SSO、独立账号和密码策略、HTTPS 反向代理、数据库备份、审计策略与安全评审。
