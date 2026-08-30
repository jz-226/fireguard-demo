# 测试说明

## 容器内单元测试

服务启动后执行：

```bash
docker compose exec api pytest -q
```

## NLP 基线评估

```bash
docker compose exec api python scripts/evaluate_baseline.py
```

该结果只基于 `data/annotations/demo_inspections.json` 中的自建合成样例；不能代表真实消防业务准确率。

## 数据集门禁

```bash
docker compose exec api python scripts/validate_dataset.py
```

校验样例来源标记、标签范围和训练/验证/测试划分是否无重复。

## HTTP 端到端验收

API 健康后执行：

```bash
docker compose exec api python scripts/e2e_verify.py
```

该脚本自动验证分析、检索、工单创建、非法审核拒绝、人工批准和审计日志查询。

## 手工端到端验收

1. 打开 Web 演示页，使用默认巡检文本点击“分析并生成草稿”。
2. 检查响应含 `findings`、`recommendations` 与 `citations`。
3. 检查工单状态为 `draft`。
4. 输入审核人并批准，检查状态变为 `approved`。
5. 重启容器后确认数据库中的演示工单仍可查询。
