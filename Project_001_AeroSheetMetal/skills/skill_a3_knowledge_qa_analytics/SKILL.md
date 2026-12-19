---
name: skill_a3_knowledge_qa_analytics
description: 查询六大离线专业库和工艺知识图谱，按合金族、牌号或设备类型统计覆盖情况并逐条列出来源。
---

按注册表的 dsh_public_name 调用下列工具。全程使用同一版本的库包。禁止改写确定性数值、审计结论或签发状态。遇到 status="unknown" 或 known=false 时明确说明未查到，严禁编造、替换材料或推断缺失数据。

1. 用 validate_knowledge_db 校验所选 db_bundle。校验失败即停止并列出错误。使用默认种子库时由后续工具在查询前执行同一校验。
2. 用 query_process_knowledge 指定集合、关键词或材料、零件、设备条件。逐条引用原始记录对应的 citation 和 db_revision_id，保留库名、记录键、标识和来源。标明合成数据及估算值。
3. 用 summarize_knowledge_stats 在相同过滤范围内统计。核对 knowledge_hash 与 db_revision_id，引用 part_ids、process_ids 和 record_ids。按需回查上述记录，为每项结论附上 citation 和 db_revision_id。两端版本不一致时停止。无历史工艺时平均工序数为空。

本技能只提供检索和统计。工艺方案必须通过四级审计，导出须经 L1 签发门禁，禁止绕过。
