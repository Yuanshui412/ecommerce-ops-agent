# Olist CSV 放置说明

本目录用于存放 Olist Brazilian E-Commerce 公开数据集的 **8 张 CSV**（第一期不导入 geolocation）。

## 许可

数据许可按 **CC BY-NC-SA 4.0**（以 Kaggle 发布页为准）。
本项目仅用于非商业学习与评测；产物不得用于商业用途。
**不要**将本数据表述为已接入淘宝、天猫或真实线上店铺后台。

## 需要的文件（文件名须一致）

| 文件 | 验收行数（AC-1） |
| --- | ---: |
| olist_orders_dataset.csv | 99,441 |
| olist_order_items_dataset.csv | 112,650 |
| olist_order_payments_dataset.csv | 103,886 |
| olist_order_reviews_dataset.csv | 99,224 |
| olist_products_dataset.csv | 32,951 |
| olist_customers_dataset.csv | 99,441 |
| olist_sellers_dataset.csv | 3,095 |
| product_category_name_translation.csv | 71 |

**不要**放入 olist_geolocation_dataset.csv（第一期不导入）。

## 获取方式

1. 从 Kaggle 数据集 Brazilian E-Commerce Public Dataset by Olist 下载。
2. 将上表 8 个 CSV 复制到本目录（data/olist/）。
3. 配置好 PostgreSQL 后运行：

```bash
python scripts/import_olist.py
```

仓库默认不提交 CSV。若目录为空，导入脚本会报错并退出，不会用假数据顶替。
