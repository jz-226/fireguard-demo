# API 文档

## `GET /health`

检查 API 与 PostgreSQL 连接。

## `POST /api/inspections/analyze`

输入：

```json
{"text":"二楼西侧疏散通道堆放纸箱，室内消火栓前有遮挡。"}
```

输出包括：模型/规则版本、结构化隐患、整改建议、资料引用及“必须人工审核”标记。

## `GET /api/knowledge/search?q=...`

只检索并返回知识库来源片段，不生成整改结论。可用于审核人员先检查资料依据。

## `GET /api/knowledge/ask?q=...`

根据本地知识库返回一段带依据的简短回答；依据不足时会明确提示补充关键词或现场信息。

## `POST /api/knowledge`

新增一条本地演示知识。需要标题、分类、内容和至少一个关键词。新增内容会存入 PostgreSQL，容器重启后仍保留。

## `POST /api/work-orders`

将一次分析中的单条隐患和建议创建为 `draft` 工单。接口拒绝任何绕过人工审核标记的请求。

## `GET /api/work-orders?keyword=...&task_date=YYYY-MM-DD&status=...`

获取本地演示工单列表，可组合筛选：

- `keyword`：匹配现场描述、隐患内容或整改建议；
- `task_date`：按创建日期筛选，例如 `2026-08-29`。
- `status`：按流程状态筛选，可用 `draft`、`approved`、`in_progress`、`rectified`、`closed`、`rejected`。

每条返回数据含 `created_at`，用于追溯任务建立时间。

## `GET /api/work-orders/export.csv`

按与任务列表相同的 `keyword`、`task_date`、`status` 条件导出 CSV 任务台账。文件使用 UTF-8 BOM，便于在常见表格软件中直接打开中文内容。

## 整改闭环接口

- `POST /api/work-orders/{id}/start`：已批准任务开始整改；
- `POST /api/work-orders/{id}/complete`：整改负责人提交完成记录；
- `POST /api/work-orders/{id}/reinspect`：复查人员提交 `passed: true/false`。

三类请求都需要 `actor` 和可选 `note`。每次状态变化均写入审计日志；系统不会自动完成整改或复查。

## `POST /api/work-orders/{id}/review`

请求体：

```json
{"reviewer":"演示审核员","decision":"approved","note":"已现场复核"}
```

只允许审核 `draft` 工单；`decision` 仅支持 `approved` 或 `rejected`。每次审核会写入审计日志。

## `GET /api/work-orders/{id}/audit-logs`

返回工单创建、审核等按时间排序的审计事件。工单不存在时返回 `404`。
