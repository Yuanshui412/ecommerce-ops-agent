# 人工编写的开发样例（不是 Olist 公开数据）

本目录 `data/sample/` 里的八个 CSV 是为继续开发而手工编写的少量样例。
它们**不是** Kaggle Brazilian E-Commerce Public Dataset by Olist，**不适用**把这里的行数或结果当作 AC-1 验收依据。

正式数据仍然只放在 `data/olist/`。正式导入脚本 `scripts/import_olist.py` 只读 `data/olist/`（或显式设置的 `OLIST_CSV_DIR`），并继续按 AC-1 核对八张表行数。缺正式 CSV 时正式导入失败，不会改用本目录。

## 样例覆盖

- 多个卖家：`sample_s1`、`sample_s2`、`sample_s3`
- 一单多卖家：`sample_o2` 同时有 `sample_s1` 和 `sample_s2`
- 取消：`sample_o3`；无法履约且无明细：`sample_o4`
- 同一订单多条评价：`sample_o1` 有 `sample_r1`（较早）和 `sample_r2`（较晚）
- 同一客户不同订单：`sample_c1` 与 `sample_c3` 的 `customer_id` 不同，`customer_unique_id` 都是 `sample_u1`
- 已送达但缺少送达时间：`sample_o5`
- 延迟送达：`sample_o6`

## 导入

`ash
python scripts/import_sample.py
`

样例导入只接受 `data/sample/`。写入 `olist.import_meta` 时，来源记为人工样例，不会写成 Kaggle Olist / CC BY-NC-SA 4.0 的正式导入记录。样例行数本来就对不上 AC-1，这次导入不能记成正式导入成功。