# 校园二手交易平台 · Trading_Platform

> 一个基于 **FastAPI + Vue 3** 的校园二手物品交易与信息展示平台。前后端分离，**MySQL** 持久化主数据，**Redis** 提供缓存、分布式锁、限流与访问统计，支持**设备信任登录**（新设备邮箱验证）与**城市级 IP 归属地**。

[成品展示](https://chuhlblog.top)

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3-42b883?logo=vuedotjs&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-5-646CFF?logo=vite&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.x-4479A1?logo=mysql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-cache%20%26%20rate--limit-DC382D?logo=redis&logoColor=white)
![Nginx](https://img.shields.io/badge/Nginx-HTTPS%20%2F%20HTTP%2F3-009639?logo=nginx&logoColor=white)

---

## 目录

- [项目简介](#项目简介)
- [最近更新](#最近更新)
- [功能特性](#功能特性)
- [整体架构](#整体架构)
- [技术栈](#技术栈)
- [目录结构](#目录结构)
- [数据库设计](#数据库设计)
- [API 概览](#api-概览)
- [认证与设备信任](#认证与设备信任)
- [访问统计与运维监控](#访问统计与运维监控)
- [IP 归属地（城市级）](#ip-归属地城市级)
- [快速开始](#快速开始)
- [环境变量](#环境变量)
- [缓存与并发设计](#缓存与并发设计)
- [部署](#部署)
- [安全说明](#安全说明)
- [常见问题](#常见问题)
- [路线图](#路线图)
- [贡献](#贡献)
- [许可证](#许可证)

---

## 项目简介

随着校园二手物品交易需求不断增加，学生之间经常存在教材、数码产品、生活用品、服装配饰等闲置物品的交易需求。**Trading_Platform** 为此提供一个校园闲置物品展示与交易平台。

项目采用**前后端分离**架构：

- 后端基于 **FastAPI** 提供 RESTful API，使用 **SQLAlchemy（异步）+ aiomysql** 访问 **MySQL**，使用 **Redis** 做缓存、分布式锁、限流、验证码、访问统计与 IP 归属地缓存；
- 前端基于 **Vue 3 + Vite** 构建单页应用，使用 **Pinia** 管理状态、**Vue Router** 管理路由、**Axios** 发起请求；
- 提供独立的 **管理后台**（静态站点，挂载于 FastAPI 的 `/admin`），供管理员审核商品、处理举报、查看数据概览与服务器日志等；
- 登录引入**设备信任机制**：浏览器生成设备指纹，未信任的新设备必须通过注册邮箱验证码才能登录。
- 商品发布地、用户资料与登录设备列表展示**城市级 IP 归属地**：基于本地离线的 ip2region XDB 解析，结果缓存于 Redis。

> 本项目适合作为 FastAPI、Vue 3、SQLAlchemy 异步、Redis 与前后端分离开发的综合学习 / 参考项目。

---

## 最近更新

本次更新在上一版基础上的主要变化（以当前源码为准）：

- 🌍 **IP 归属地升级为城市级**：`tools/ip_region.py` 用 ip2region XDB 解析公网 IPv4 归属地，按「城市 → 省份 → 国家」优先返回城市；`get_ip_city` 取代 `get_ip_province`（保留别名），商品 `publish_province` 与用户资料 `ipProvince` 字段名兼容保留、值升级为城市级。
- 📍 **个人中心「登录设备」管理页**：`ProfileView` 新增「登录设备」标签页，展示设备名、最近 IP、归属地、最近登录 / 首次信任时间，并支持移除设备；`GET /api/users/me/devices` 的每个设备新增 `ip_location` 字段。
- 💾 **归属地缓存**：Redis `ip:region:v3:{ip}`，已知城市缓存 **7 天**、未知缓存 **10 分钟**；仅解析公网 IPv4（内网 / 非法 IP / IPv6 直接返回「未知」）。
- 🔁 **历史数据迁移与回填**：启动时一次性把已有商品的省份级发布地升级为城市级（Redis 标记 `migration:product_publish_city:v1`，TTL 365 天），并异步回填缺失的发布城市（每次最多 100 条），随后清理相关商品缓存。
- ⚠️ **结构检查更严格**：`ensure_product_region_schema` 不再自动改表；若缺少 `products.publish_province` 列会直接报错并提示手工执行 ALTER。

> 上一轮加入的**设备信任登录**、**访问统计**、**Nginx 生产配置**、**日志查看**与**移除 App 下载**仍然有效，详见对应章节。

---

## 功能特性

### 普通用户

| 模块 | 能力 |
| --- | --- |
| 用户系统 | 注册（用户名 / 邮箱 / 学号 + 邮箱验证码 + 图形验证码）、用户名登录（兼容邮箱登录）、**新设备邮箱验证**、JWT 访问令牌 + 刷新令牌、退出登录、头像上传、忘记 / 重置密码 |
| 设备信任 | 首次登录记录设备指纹；新设备需邮箱验证码；个人中心「登录设备」页可查看设备名、最近 IP、归属地、最近登录 / 首次信任时间，并支持移除（`/api/users/me/devices`） |
| 商品系统 | 浏览、分页、详情、搜索、按分类 / 校区筛选、发布、编辑、删除、上架 / 下架、多图上传、浏览量统计、发布地城市级归属 |
| 收藏 | 收藏商品、取消收藏、收藏列表 |
| 订单 | 创建订单、购买 / 出售订单、修改交易时间与地点、确认面交、取消订单、确认收货、完成订单、销售统计 |
| 在线聊天 | 基于订单会话的实时聊天（WebSocket），消息已读回执 |
| 评价 | 交易完成后对卖家进行评价 |
| 举报 | 举报违规用户 / 商品，由管理员处理 |
| 其他 | 信用分体系（评价影响、举报处理扣分）、公告展示、**城市级 IP 归属地**（用户资料 / 商品发布地 / 登录设备） |

### 管理员

| 模块 | 能力 |
| --- | --- |
| 数据概览 | 用户 / 商品 / 订单 / 举报汇总，今日 / 近 7 日 / 近 30 日新增用户、月活跃用户、7 日用户增长、累计与今日成交额、平均每日销售额、今日 UV / PV、当前在线人数、累计访问 |
| 用户管理 | 用户列表、查看信息、封禁 / 恢复（账号状态管理） |
| 商品管理 | 商品列表、审核通过 / 拒绝、上下架、违规商品处理 |
| 订单管理 | 订单列表、订单详情、异常订单处理 |
| 举报管理 | 举报列表、详情、处理 / 拒绝、对用户与商品采取措施（含信用分处罚 `punish_score`） |
| 公告管理 | 发布、编辑、删除公告 |
| 校区管理 | 校区增删改查与启用 / 停用 |
| 系统监控 | 超级管理员查看服务器状态（`/api/admin/system`） |
| 日志查看 | 超级管理员查看应用日志与服务器白名单日志（`/api/admin/logs`、`/api/admin/logs/content`） |
| 管理员账号 | 超级管理员创建 / 管理管理员账号与角色（`super_admin` / `admin`） |

---

## 整体架构

![校园二手交易平台整体架构](docs/architecture.svg)

> 可交互版本（支持明暗主题、动态连线、搜索、引导视图与导出，建议在浏览器中打开）：[docs/architecture.html](docs/architecture.html)

架构要点：

| 层 | 组件 | 说明 |
| --- | --- | --- |
| 接入层 | **Nginx** | TLS / HTTP2 / QUIC 统一入口；托管 Vue 构建产物；反向代理 `/api`、`/images`、`/admin`；为 WebSocket 单独配置 Upgrade 透传 |
| 前端 | **Vue 3 SPA** · **管理后台** | SPA 使用 Vite + Pinia + Vue Router + Axios；`utils/device.js` 负责设备指纹；`/admin` 为 FastAPI 静态挂载的原生 HTML/JS 管理后台 |
| 后端 | **FastAPI 应用** | 单个进程（Uvicorn）内包含业务路由、管理路由、CRUD 业务层、WebSocket 聊天、后台任务、认证与防护；`lifespan` 管理启动与优雅关闭 |
| 位置服务 | **IP 城市解析** | `tools/ip_region.py` 基于本地 `ip2region_v4.xdb`（启动载入内存）解析公网 IPv4：优先城市、回退省份 / 国家；结果缓存 Redis `ip:region:v3:*`，供发布商品、用户资料与设备列表使用 |
| 数据层 | **MySQL** · **Redis** · **图片存储** | MySQL 存主数据（14 张表）；Redis 承担缓存、分布式锁、限流、验证码、布隆过滤器、IP 归属地缓存以及 UV / PV / 在线统计；图片存本地磁盘并经 `/images` 静态挂载 |
| 外部依赖 | **SMTP 邮件服务** | 发送注册 / 重置密码 / 新设备登录验证码与订单通知 |

**主要请求流**：`终端用户 → Nginx → Vue SPA → /api → FastAPI 路由 → CRUD 业务层 → MySQL / Redis`

**新设备登录流**：`POST /api/auth/login`（携带设备指纹）→ 设备未信任返回 `code: 202` + `verify_ticket` → 邮箱验证码（`send-device-code` → `verify-device`）→ 写入 `user_devices` 并信任该设备 → 签发 JWT。

**聊天链路**：Vue SPA 通过 `/api/chat/ws/{conversation_id}` 建立 WebSocket，首帧发送 token 鉴权，`ConnectionManager` 按会话广播消息与已读回执。

**IP 归属地链路**：`ip2region_v4.xdb（启动载入内存）→ get_ip_city → 优先城市 → Redis ip:region:v3:*`；用户资料 `ipProvince`、商品 `publish_province` 与设备列表 `ip_location` 均返回城市。

---

## 技术栈

### 后端

| 技术 | 版本 | 用途 |
| --- | --- | --- |
| Python | 3.10+ | 后端开发语言 |
| FastAPI | 0.162.0 | Web 框架（异步） |
| Uvicorn | 0.53.0 | ASGI 服务器 |
| Pydantic | 2.13.5 | 数据校验（含 email-validator） |
| SQLAlchemy[asyncio] | 2.0.51 | ORM（异步） |
| aiomysql / PyMySQL | 0.3.2 / 1.2.3 | MySQL 异步驱动 |
| Redis[hiredis] | 8.1.0 | 缓存 / 分布式锁 / 限流 / 验证码 / 统计 |
| python-jose | 3.5.0 | JWT 签发与校验 |
| passlib + bcrypt | 1.7.4 / 4.0.1 | 密码哈希 |
| Pillow | ≥ 10.1 | 图形验证码生成 |
| psutil | ≥ 7.0 | 服务器状态采集 |
| pybloom-live | 4.0.0 | 布隆过滤器（缓存穿透保护） |
| py-ip2region | 3.0.6 | IP 归属地解析 |
| cachetools | 7.2.4 | 本地缓存 |
| httpx | 0.28.1 | HTTP 客户端 |

完整依赖见 [`back_end/requirements.txt`](back_end/requirements.txt)。

### 前端

| 技术 | 版本 | 用途 |
| --- | --- | --- |
| Vue | 3.4 | 前端框架 |
| Vite | 5.1 | 构建工具 / 开发服务器 |
| Vue Router | 4.3 | 前端路由（history 模式） |
| Pinia | 2.1 | 状态管理 |
| Axios | 1.6 | HTTP 请求（含 401 自动刷新 Token） |
| JavaScript | — | 开发语言（原生 HTML/JS/CSS 管理后台） |

### 部署与基础设施

`Nginx`（HTTPS / HTTP2 / QUIC + 反向代理 + 静态资源）· `Uvicorn`（ASGI）· `MySQL 8.x` · `Redis 6+` · `SMTP (SSL 465)`

---

## 目录结构

```text
Trading_Platform/
├── back_end/                         # 后端（FastAPI）
│   ├── main.py                       # 应用入口：中间件、访问统计、路由挂载、静态资源
│   ├── routers/                      # 业务 API 路由（7 个）
│   │   ├── user.py                   #   认证 / 用户 / 设备信任
│   │   ├── products.py               #   商品 / 分类 / 收藏
│   │   ├── orders.py                 #   订单 / 面交 / 销售统计
│   │   ├── chat.py                   #   聊天（含 WebSocket）
│   │   ├── reviews.py                #   评价
│   │   ├── reports.py                #   举报
│   │   └── announcements.py          #   公告
│   ├── admin/                        # 管理后台子应用
│   │   ├── routerd_a/                #   管理 API 路由（10 个，含 overview / logs / system）
│   │   ├── curd_a/                   #   管理业务逻辑（含数据概览）
│   │   ├── modles_a/                 #   管理数据模型
│   │   ├── shemas_a/                 #   管理 Pydantic 模型
│   │   └── static/                   #   管理后台静态页面（login.html / index.html / js / css）
│   ├── crud/                         # 业务逻辑层（SQLAlchemy 异步）
│   ├── modles/                       # 数据库模型（含 user_device.py）
│   ├── schemas/                      # Pydantic 数据模型
│   ├── database/                     # MySQL / Redis 连接配置
│   ├── tools/                        # 工具：JWT、设备信任辅助、限流、验证码、邮件、图片、监控、缓存预热、IP 城市解析等
│   ├── migrations/                   # 增量 SQL（002 校区/头像、003 用户信任设备）
│   ├── ip_data/                      # ip2region_v4.xdb（离线 IPv4 地址库，约 11 MB）
│   ├── Log/                          # 应用日志（Python / MySQL / Redis / Image）
│   ├── schema.sql                    # 全量建表脚本（首次启动自动执行）
│   ├── keys.env                      # 环境变量（需自行配置，不要提交）
│   └── requirements.txt
├── front_end_Web/                    # 前端（Vue 3 + Vite）
│   ├── src/
│   │   ├── api/                      # Axios 接口封装（auth.js 等）
│   │   ├── components/               # 通用组件
│   │   ├── views/                    # 页面（首页 / 详情 / 发布 / 订单 / 聊天 / 个人中心 / 认证等）
│   │   ├── stores/                   # Pinia 状态
│   │   ├── router/                   # 路由与守卫
│   │   ├── composables/              # 组合式函数
│   │   └── utils/                    # 工具方法（含 device.js 设备指纹）
│   ├── index.html
│   ├── vite.config.js                # 开发代理 /api（ws）、/images → 127.0.0.1:8000
│   ├── nginx.config                  # 生产 Nginx 配置（HTTPS / HTTP3 / WebSocket / 缓存）
│   └── package.json
├── docs/                             # 架构图
│   ├── architecture.svg
│   └── architecture.html
├── README.md
└── .gitignore
```

---

## 数据库设计

数据库名默认 `hkz_market`，共 **14 张表**（完整建表脚本见 [`back_end/schema.sql`](back_end/schema.sql)）：

| 表 | 说明 |
| --- | --- |
| `users` | 用户（学号、校区、信用分、账号状态、头像、`last_device_fingerprint` 最近信任设备指纹） |
| `user_devices` | 用户信任设备（`user_id` + `fingerprint` 唯一，`device_name`、`user_agent`、`last_ip`、`trusted`、`created_at`、`last_seen_at`） |
| `admins` | 管理员（角色 `super_admin` / `admin`、状态、最近登录） |
| `campuses` | 校区（启用状态、排序） |
| `categories` | 商品分类（`key`、名称、排序） |
| `products` | 商品（标题、价格、分类、校区、`publish_province` 城市级发布地、审核状态 `pending / approved / rejected`、浏览量等） |
| `product_images` | 商品图片（多图，一对多） |
| `favorites` | 收藏（用户 × 商品） |
| `orders` | 订单（订单号、买卖双方、状态、面交时间地点、金额） |
| `chat_conversations` | 聊天会话（与订单关联） |
| `chat_messages` | 聊天消息（发送者、内容、已读状态） |
| `reviews` | 评价（订单完成后对卖家评分与内容） |
| `reports` | 举报（对象类型、原因、处理状态） |
| `announcements` | 平台公告 |

**初始化与迁移**：

- 首次启动时 `lifespan` 调用 `init_database_if_empty()`；数据库无业务表时自动执行 `schema.sql` 建表；
- `tools/ensure_profile_schema.py` 在每次启动时幂等补齐结构：创建 `campuses`、`user_devices` 表，补齐 `users.last_device_fingerprint` / `avatar_url` 列，并在 `campuses` 为空时写入默认校区；
- 手工迁移脚本放在 `back_end/migrations/`（`002_add_avatar_and_campuses.sql`、`003_user_devices.sql`），内容与自动补齐逻辑一致；
- `products.publish_province` 列不会自动新增：缺失时 `ensure_product_region_schema()` 会报错并提示手工执行 `ALTER TABLE products ADD COLUMN publish_province VARCHAR(50) NULL AFTER campus;`；
- 启动时还会执行商品发布地城市迁移 `upgrade_product_publish_regions()` 并异步回填 `backfill_product_publish_provinces()`（详见 [IP 归属地（城市级）](#ip-归属地城市级)）；
- `products.publish_province` 与接口中的 `users.ipProvince` 字段名保留历史命名，但值均为**城市级**（旧数据在启动时迁移 / 回填）；
- 如需手动初始化：`mysql -u root -p < back_end/schema.sql`。

---

## API 概览

所有接口以 `/api` 为前缀，启动后端后可访问 `/docs`（Swagger UI）查看完整参数与响应模型。
除登录 / 注册 / 验证码等公开接口外，请求需带 `Authorization: Bearer <access_token>`。

> `ipProvince`（用户资料）与 `publish_province`（商品）沿用旧字段名，值已为城市级；`GET /api/users/me/devices` 返回每台设备的 `ip_location`。

<details>
<summary><b>用户、认证与设备信任</b></summary>

- `POST /api/auth/register` · `POST /api/auth/login` · `POST /api/auth/refresh` · `POST /api/auth/logout`
- `GET /api/auth/me` · `GET /api/captcha` · `POST /api/auth/send-code`
- `POST /api/auth/forgot-password/send-code` · `POST /api/auth/reset-password`
- `POST /api/auth/login/send-device-code` · `POST /api/auth/login/verify-device` 🆕
- `GET /api/users/me/devices` · `DELETE /api/users/me/devices/{device_id}` 🆕
- `POST /api/users/me/avatar` · `DELETE /api/users/me/avatar` · `GET /api/users/{user_id}`
</details>

<details>
<summary><b>商品 / 分类 / 收藏</b></summary>

- `GET /api/products` · `GET /api/products/search` · `GET /api/products/categories` · `GET /api/products/campuses`
- `GET /api/products/{product_id}` · `GET /api/my` · `GET /api/my/products/{product_id}`
- `POST /api/products` · `PATCH /api/products/{product_id}` · `PATCH /api/products/{product_id}/sold` · `DELETE /api/products/{product_id}`
- `GET /api/users/{other_user_id}/products`
- `POST /api/favorite/{product_id}` · `DELETE /api/favorite/{product_id}` · `GET /api/favorite`
</details>

<details>
<summary><b>订单 / 面交 / 评价</b></summary>

- `POST /api/orders` · `GET /api/orders/my` · `GET /api/orders/{order_id}` · `GET /api/sales/my` · `GET /api/sales-statistics`
- `PATCH /api/orders/{order_id}/cancel` · `PATCH /api/orders/{order_id}/receive` · `PATCH /api/orders/{order_id}/complete`
- `PUT /api/orders/{order_id}/meeting` · `POST /api/orders/{order_id}/meeting/confirm` · `GET /api/orders/{order_id}/meeting`
- `POST /api/orders/{order_id}/review` · `GET /api/orders/{order_id}/review`
</details>

<details>
<summary><b>聊天 / 举报 / 公告</b></summary>

- `POST /api/chat/conversations` · `GET /api/chat/conversations`
- `GET /api/chat/conversations/{conversation_id}/messages` · `POST /api/chat/conversations/{conversation_id}/messages`
- `POST /api/chat/messages/{message_id}/read` · `WS /api/chat/ws/{conversation_id}`
- `POST /api/reports` · `GET /api/announcements`
</details>

<details>
<summary><b>管理端（/api/admin/*）</b></summary>

- 登录与概览：`POST /api/admin/login` · `GET /api/admin/me` · `GET /api/admin/overview`
- 用户：`GET /api/admin/users` · `PATCH /api/admin/users/{user_id}/status`
- 商品：`GET /api/admin/products` · `PATCH /api/admin/products/{product_id}/review` · `PATCH /api/admin/products/{product_id}/status`
- 订单：`GET /api/admin/orders` · `GET /api/admin/orders/{order_id}`
- 举报：`GET /api/admin/reports` · `GET /api/admin/reports/{report_id}` · `PATCH /api/admin/reports/{report_id}/handle` · `PATCH /api/admin/reports/{report_id}/status`
- 公告 / 校区：`/api/admin/announcements`、`/api/admin/campuses`（增删改查）
- 系统 / 日志（超级管理员）：`GET /api/admin/system` · `GET /api/admin/logs` · `GET /api/admin/logs/content`
- 管理员账号（超级管理员）：`GET/POST /api/admin/accounts` · `PATCH /api/admin/accounts/{admin_id}/role` · `PATCH /api/admin/accounts/{admin_id}/status`
</details>

---

## 认证与设备信任

### 设备指纹

前端 [`front_end_Web/src/utils/device.js`](front_end_Web/src/utils/device.js) 在浏览器中采集：

- User-Agent、语言、屏幕分辨率 / 色深 / 设备像素比、时区、CPU 核数、设备内存；
- Canvas 指纹、WebGL 供应商 / 渲染器 / 最大纹理尺寸、AudioContext 指纹。

这些特征拼接后经 `crypto.subtle` 做 **SHA-256**（非 HTTPS 环境退化为轻量哈希），**只上传哈希值**，并附带形如 `Chrome on Windows` 的设备名。

### 登录流程

1. **提交登录**：`POST /api/auth/login`，body 含 `username`（兼容旧客户端的 `user_email`）、`password`、`device_fingerprint`、`device_name`。
2. **服务端校验**：按 IP + 账号做登录失败限流，校验密码与封禁状态，然后查询 `user_devices (user_id, fingerprint)`。
3. **已信任设备**：直接更新 `last_seen_at` / `last_ip` 并返回 `access_token` + `refresh_token`。
4. **未信任设备**：不签发令牌，响应体业务码 `code: 202`（HTTP 状态仍为 200），`data` 含 `need_device_verify: true`、`verify_ticket`、`masked_email`（邮箱打码）。
5. **发送验证码**：`POST /api/auth/login/send-device-code`，body `{verify_ticket, email}`。邮箱必须与账号一致；同一账号 60 秒冷却；同一 IP 30 分钟内最多 20 次。
6. **验证并信任**：`POST /api/auth/login/verify-device`，body `{verify_ticket, email, code}`。验证码 6 位、5 分钟有效；连续错误 5 次后本次验证作废。通过后写入 `user_devices`、更新 `users.last_device_fingerprint` 与最近登录信息，并签发令牌。
7. **注册即信任**：`POST /api/auth/register` 也接受 `device_fingerprint` / `device_name`，注册成功后会信任当前设备。

### 信任设备管理

| 接口 | 说明 |
| --- | --- |
| `GET /api/users/me/devices` | 当前用户已信任设备列表（指纹仅显示前 8 位 + `…`、设备名、最近 IP、`ip_location` 归属地、最近使用时间） |
| `DELETE /api/users/me/devices/{device_id}` | 移除一个信任设备；该设备下次登录需要重新通过邮箱验证 |

前端个人中心（`front_end_Web/src/views/ProfileView.vue`）的「登录设备」标签页调用上述接口，展示设备名、最近 IP、归属地、最近登录 / 首次信任时间，并提供「移除设备」按钮（`src/api/users.js` 的 `devices()` / `removeDevice()`）。

相关 Redis 键：`login:device:ticket:{ticket}`、`login:device:code:{user_id}`、`login:device:fail:{user_id}`、`login:device:cooldown:{user_id}`、`login:device:ip:{ip}`（验证码 / 票据 TTL 均为 300 秒）。

---

## 访问统计与运维监控

### 访问统计（Redis）

- **UV / PV**：`main.py` 的 HTTP 中间件对满足 `GET`、路径以 `/api/` 开头且不是 `/api/admin` 的请求做统计：
  - `stats:visit:YYYYMMDD` 为当日去重 IP 的 Set，新增 IP 时 `INCR stats:visit:total`；
  - `stats:pv:YYYYMMDD` 为当日请求数；
  - 相关键 TTL 为 **40 天**；统计异常会被吞掉，不影响业务请求。
- **在线人数**：登录用户调用需要鉴权的接口时，`mark_user_online` 向有序集合 `stats:online:users` 写入 `user_id → 当前时间戳`，并清理 300 秒前的记录；后台按 **5 分钟滑动窗口** 统计在线人数。

### 管理端数据概览

`GET /api/admin/overview` 返回：`total_users`、`on_sale_products`、`pending_products`、`total_orders`、`pending_reports`、`new_users_today`、`new_users_week`、`new_users_month`、`monthly_active_users`、`user_growth`（近 7 日）、`total_sales`、`avg_daily_sales`、`completed_orders`、`today_sales`、`today_visits`、`today_pv`、`total_visits`、`online_users`。

### 日志查看（超级管理员）

| 接口 | 说明 |
| --- | --- |
| `GET /api/admin/logs` | 列出应用日志（`back_end/Log/*.log`）与白名单服务器日志，包含大小与修改时间 |
| `GET /api/admin/logs/content?key=...&lines=1000` | 读取日志末尾 N 行（最大 5000）；`key` 形如 `app:Python.log` 或 `server:system` |

服务器日志白名单：`/var/log/syslog`、`/var/log/auth.log`、`/var/log/kern.log`、Nginx 错误 / 访问日志（`/www/wwwlogs/chuhlblog.top*.log`）、`/var/log/dpkg.log`。

### 后台任务

`lifespan` 启动时创建并管理以下异步任务，关闭时取消并优雅收尾：

- 订单自动收货 / 自动完成（约 30 秒循环）；
- 商品浏览量从 Redis 批量刷新到 MySQL；
- 磁盘空间监控与告警邮件；
- 服务器状态采样（供 `/api/admin/system` 展示）；
- 缓存预热（Redis 热点数据 + 布隆过滤器初始化）；
- 商品发布地城市级归属地迁移与回填（见下一节）。

---

## IP 归属地（城市级）

后端通过 `back_end/tools/ip_region.py` 提供**城市级** IP 归属地，核心逻辑：

- **离线地址库**：`back_end/ip_data/ip2region_v4.xdb`（约 11 MB）在 `lifespan` 中由 `init_ip_region_searcher()` 一次性载入内存，后续查询直接读内存，不需要外部服务；
- **解析规则**：XDB 返回 `国家|省份|城市|运营商|国家代码`，`_region_from_result` **优先返回城市**，城市无效时回退省份、国家，否则返回「未知」；
- **缓存**：`get_ip_city(redis, ip)` 先读 Redis `ip:region:v3:{ip}`；已知城市缓存 **7 天**，未知结果仅缓存 **10 分钟**；仅接受公网 IPv4（`ipaddress.is_global` 且 IPv4），内网 / 非法 / IPv6 地址直接返回「未知」；
- **兼容别名**：`get_ip_province` 仍保留，但实际返回城市级结果；接口字段 `ipProvince`（用户资料、卖家资料）与 `publish_province`（商品）保留原字段名，值已升级为城市；
- **使用位置**：商品发布 `POST /api/products` 按请求 IP 写入 `products.publish_province`；用户注册 / 登录 / 资料接口按 IP 计算 `ipProvince`；`GET /api/users/me/devices` 返回 `ip_location`（信任设备的最近 IP 归属地）。前端在商品详情、卖家主页、个人中心展示「IP属地」，登录设备页展示「归属地」。

### 迁移与回填

- **城市级迁移**：`lifespan` 在启动时调用 `upgrade_product_publish_regions(redis)` —— 按卖家最近登录 IP / 注册 IP 把已有商品的 `publish_province` 更新为城市，清理 `product:detail:*`、`my_product_info:*`、`my_products:*`、`others_products:*` 等缓存；完成后写入 Redis 标记 `migration:product_publish_city:v1`（TTL 365 天），每个库只执行一次；
- **缺失回填**：`backfill_product_publish_provinces(redis)` 作为异步任务在启动时执行，对 `publish_province` 为空 / NULL 的商品以卖家最近登录 IP 或注册 IP 补齐，**每次最多 100 条**；成功后递增缓存版本；
- **表结构检查**：`ensure_product_region_schema()` 只确认 `products.publish_province` 列存在，不再自动改表；缺失时会抛出错误并提示手工执行：

```sql
ALTER TABLE products ADD COLUMN publish_province VARCHAR(50) NULL AFTER campus;
```

> 升级旧数据库时请先执行上面的 SQL；新库的 `schema.sql` 已包含该列。

---

## 快速开始

### 环境要求

- Python **3.10+**
- Node.js **18+**
- MySQL **8.0+**
- Redis **6.0+**

### 1. 克隆仓库

```bash
git clone https://github.com/chuhonglin2006/Trading_Platform.git
cd Trading_Platform
```

### 2. 启动后端

```bash
cd back_end
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

在 `back_end/keys.env` 中按[环境变量](#环境变量)章节填写配置，然后启动：

```bash
python main.py
```

后端默认运行在 `http://127.0.0.1:8000`，Swagger 文档：`http://127.0.0.1:8000/docs`。
首次启动会自动建库建表、补齐 `user_devices` 等表结构、预热缓存、加载 IP 库并启动后台任务。

> 也可使用：`uvicorn main:app --host 127.0.0.1 --port 8000`

### 3. 启动前端

```bash
cd front_end_Web
npm install
npm run dev
```

开发服务器运行在 `http://127.0.0.1:5173`，并已通过 `vite.config.js` 将 `/api`（含 WebSocket）与 `/images` 代理到 `127.0.0.1:8000`。

生产构建：

```bash
npm run build      # 产物输出到 dist/
```

### 4. 数据库初始化

通常无需手动建表：后端首次启动检测到数据库为空时会自动执行 `back_end/schema.sql`。
已有数据库升级时，启动时的 `ensure_profile_schema()` 会自动补齐 `user_devices`、`users.last_device_fingerprint` 等结构（也可手工执行 `back_end/migrations/003_user_devices.sql`）。

---

## 环境变量

后端配置位于 `back_end/keys.env`（已加入 `.gitignore`，**请勿提交**）。以下值为示例，请替换为你自己的配置：

### 核心配置

| 变量 | 说明 | 示例 |
| --- | --- | --- |
| `DATABASE_HOST` | MySQL 主机 | `127.0.0.1` |
| `DATABASE_PORT` | MySQL 端口 | `3306` |
| `DATABASE_USER` | MySQL 用户名 | `root` |
| `DATABASE_PASSWORD` | MySQL 密码 | `<your-mysql-password>` |
| `DATABASE_NAME` | 数据库名 | `hkz_market` |
| `REDIS_HOST` | Redis 主机 | `127.0.0.1` |
| `REDIS_PORT` | Redis 端口 | `6379` |
| `REDIS_PASSWORD` | Redis 密码（可空） | `<your-redis-password>` |
| `REDIS_USERNAME` | Redis ACL 用户名（可选） | `<redis-user>` |
| `REDIS_MAX_CONNECTIONS` | Redis 连接池上限 | `50` |
| `REDIS_KEY_SECRET` | 邮箱 HMAC 哈希密钥（`tools/email_hash.py` 必需） | `<random-secret>` |
| `ALGORITHM` | JWT 算法 | `HS256` |
| `SECRET_KEY` | JWT 签名密钥（**务必使用足够长的随机串**） | `<long-random-secret>` |
| `EMAIL_HOST` | SMTP 主机 | `smtp.qq.com` |
| `EMAIL_PORT` | SMTP 端口（SSL） | `465` |
| `EMAIL_ADDRESS` | 发件邮箱 | `noreply@example.com` |
| `EMAIL_AUTH_CODE` | 邮箱授权码 | `<smtp-auth-code>` |

### 可选与调优

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `CORS_ALLOWED_ORIGINS` | 允许跨域来源，逗号分隔（含本地与打包客户端来源） | 站点域名 + localhost:5173 等 |
| `ALERT_EMAIL` | 告警接收邮箱 | 空 |
| `ADMIN_EMAIL` | 管理员通知邮箱（`tools/email.py` 预留） | 空 |
| `DISK_ALERT_GB` | 磁盘剩余告警阈值（GB） | `5` |
| `DISK_CHECK_INTERVAL` | 磁盘检查间隔（秒） | `600` |
| `DISK_ALERT_REPEAT_HOURS` | 同类告警重复间隔（小时） | `24` |
| `DISK_CHECK_PATHS` | 额外检查的磁盘路径 | 空 |
| `NET_BANDWIDTH_MBPS` | 网卡带宽，用于监控换算 | `0` |
| `SYSTEM_SAMPLE_INTERVAL` | 服务器采样间隔（秒） | `5` |
| `SLOW_QUERY_MS` | 慢查询日志阈值（毫秒） | `500` |
| `LOG_ALL_SQL` | 是否记录所有 SQL（`1/true/yes`） | 空 |
| `CAPTCHA_FONT` | 图形验证码自定义字体路径 | 内置字体 |

---

## 缓存与并发设计

- **热点缓存**：商品列表、商品详情、热门商品、搜索结果等使用 Redis 缓存，并提供缓存预热；商品详情键形如 `product:detail:{product_id}`。
- **缓存保护**：使用布隆过滤器（`pybloom-live`）抵御缓存穿透，配合缓存版本号降低缓存击穿 / 雪崩影响。
- **分布式锁**：部分高频写操作（如创建订单）使用 Redis 分布式锁，减少重复提交与超卖。
- **接口限流**：基于 Redis 计数的按 IP / 按用户限流（`tools/limit.py`），超限返回 `429` 与 `Retry-After`。
- **数据库行锁**：订单、设备移除等关键路径使用 `SELECT ... FOR UPDATE` 行级锁保证一致性。
- **异步落库**：商品浏览量先累加于 Redis，由后台任务批量刷新到 MySQL，降低写放大。
- **用户缓存**：用户信息使用本地缓存 + Redis 双层缓存，用户状态 / 信用分变化时失效。
- **在线与访问统计**：`stats:visit:{day}`、`stats:pv:{day}`、`stats:visit:total`、`stats:online:users` 均为 Redis 轻量结构。
- **IP 归属地缓存**：Redis `ip:region:v3:{ip}`（已知城市 7 天、未知 10 分钟）；商品发布地城市迁移标记 `migration:product_publish_city:v1` 用于记录“每库只迁移一次”。
- **后台任务**：见[访问统计与运维监控](#访问统计与运维监控)。

---

## 部署

推荐拓扑：

```text
Internet
   │  HTTPS / HTTP2 / QUIC
   ▼
Nginx
 ├── /            →  Vue 静态资源 (front_end_Web/dist)
 ├── /api         →  反向代理 → FastAPI (127.0.0.1:8000)
 ├── /api/chat/ws →  WebSocket 升级代理（关闭缓冲，长超时）
 ├── /images      →  反向代理 → FastAPI（商品/头像图片，缓存 30 天）
 └── /admin       →  反向代理 → FastAPI（管理后台静态页）
                       │
                ┌──────┴──────┐
                ▼             ▼
              MySQL         Redis
```

仓库已包含生产 Nginx 配置：[`front_end_Web/nginx.config`](front_end_Web/nginx.config)。关键点：

- `listen 80; listen 443 ssl; listen 443 quic; http2 on;`，`TLSv1.2 TLSv1.3`，并开启 HSTS 与 `Alt-Svc`；
- HTTP 自动 301 跳转 HTTPS；禁止访问 `.git` / `.env` / `.htaccess` / `README.md` 等敏感文件；
- `/api/` 反向代理到 `127.0.0.1:8000`（透传 `X-Real-IP`、`X-Forwarded-For`、`X-Forwarded-Proto`）；
- `/api/chat/ws/` 单独配置 WebSocket：`Upgrade` / `Connection "upgrade"`、`proxy_buffering off`、`proxy_read_timeout 3600s`；
- `/api/products` 的请求体上限放宽到 **100MB**（发布商品上传图片），全局 `client_max_body_size 2m`；
- `/images/` 代理并缓存 30 天；JS / CSS 缓存 1 年；`index.html` 不缓存；其余走 `try_files $uri $uri/ /index.html` 支持 history 路由。

> 部署时请把 `server_name`、`root`、SSL 证书路径和 `proxy_pass` 地址改成你的实际环境。

**发布步骤**：

1. `cd front_end_Web && npm run build`，将 `dist/` 部署到 Nginx `root` 指向的目录；
2. 启动后端（如用 `systemd` / `supervisor` 守护 `python main.py` 或 `uvicorn main:app --host 127.0.0.1 --port 8000`）；
3. 将 `front_end_Web/nginx.config` 引入 Nginx 站点配置并 `nginx -t && nginx -s reload`；
4. 确认 MySQL、Redis 已启动，`back_end/keys.env` 已配置，且上一步的代理地址与后端监听地址一致。

生产建议：启用 HTTPS（云厂商证书 / certbot）；不要把 `8000` 端口或 `--reload` 直接暴露到公网；为 MySQL / Redis 设置强密码、限制监听地址与防火墙。

---

## 安全说明

- **密码**：使用 `bcrypt` 加盐哈希存储，绝不存明文。
- **JWT**：访问令牌 + 刷新令牌双 Token；刷新令牌可在 Redis 中撤销（退出登录即失效）；前端 401 自动静默刷新。
- **设备信任**：设备指纹只上传哈希；未信任设备必须通过注册邮箱验证码；验证码 60 秒冷却、5 分钟有效、最多 5 次尝试；可随时移除信任设备。
- **限流与验证码**：登录 / 注册 / 找回密码 / 发验证码 / 新设备验证码等接口均按 IP 限流，并配合图形验证码防刷。
- **上传校验**：图片按文件头校验真实格式、限制大小与数量，防止伪造扩展名与路径穿越。
- **响应头**：统一的中间件补充 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy` 等安全响应头，并记录请求 ID 与耗时。
- **CORS**：通过 `CORS_ALLOWED_ORIGINS` 白名单控制允许来源。
- **日志访问**：仅超级管理员可查看日志；服务器日志只读取白名单路径，日志文件名做路径穿越校验。
- **敏感配置**：数据库、Redis、JWT、邮箱等密钥统一放在 `keys.env`，已加入 `.gitignore`。

---

## 常见问题

**Q：访问 `http://127.0.0.1:8000/` 返回 404？**
后端主要提供 API，根路径 404 属正常。请访问 `/docs` 查看接口文档。

**Q：前端页面白屏 / 刷新子路由 404？**
路由使用 history 模式，Nginx 需配置 `try_files $uri $uri/ /index.html`；开发时用 `npm run dev`。

**Q：登录响应 `code: 202`，`need_device_verify` 为 true？**
这说明当前设备指纹不在信任列表中。按返回的 `verify_ticket` 调用 `/api/auth/login/send-device-code`（邮箱填注册邮箱），再调用 `/api/auth/login/verify-device` 完成验证即可。前端「登录」页已内置该流程。

**Q：设备验证码收不到？**
确认 `EMAIL_HOST / EMAIL_PORT / EMAIL_ADDRESS / EMAIL_AUTH_CODE` 配置正确、邮箱与账号一致，并注意 60 秒冷却与 IP 频率限制。

**Q：如何移除某台已信任设备？**
调用 `DELETE /api/users/me/devices/{device_id}`（设备 id 可从 `GET /api/users/me/devices` 获取），移除后该设备再次登录需要重新邮箱验证。

**Q：图片无法显示？**
检查 `/images` 是否正确代理到后端、图片文件是否存在于 `back_end/image_data/images/`、以及跨域设置。

**Q：登录后获取到的 IP 是 `127.0.0.1`？**
位于 Nginx 之后需正确透传 `X-Real-IP` / `X-Forwarded-For`，并在 Uvicorn 配置可信代理。

**Q：Redis 无法连接？**
`redis-cli ping` 应返回 `PONG`，再检查地址、端口、密码与防火墙。

**Q：管理端「数据概览」UV / PV / 在线为 0？**
统计依赖 Redis；确认 Redis 正常、`main.py` 中间件已生效，并注意只统计 `GET /api/*`（不含 `/api/admin`）。在线人数按 5 分钟窗口内有过鉴权请求的登录用户计算。

**Q：IP 属地 / 商品发布地为什么显示城市而不是省份？**
当前版本已升级为城市级：`ip2region_v4.xdb` 的 XDB 结果优先取城市，字段名 `ipProvince` / `publish_province` 仅作兼容保留。旧商品发布地在启动时会自动迁移为城市并回填。

**Q：启动时报错「数据库缺少 products.publish_province 列」？**
从旧版本升级且缺少该列时，请手工执行：

```sql
ALTER TABLE products ADD COLUMN publish_province VARCHAR(50) NULL AFTER campus;
```

再重启后端。

**Q：为什么 IP 属地显示「未知」？**
仅公网 IPv4 会被解析；内网 / 本机 IP（127.0.0.1）、非法 IP 或 IPv6 均返回「未知」。请确认 Nginx 已透传 `X-Real-IP`，以及 `back_end/ip_data/ip2region_v4.xdb` 已随仓库部署。

---

## 路线图

- [ ] 接口自动化测试（注册 / 登录 / 新设备验证 / 发布 / 下单 / 取消 / 聊天 / 举报）
- [ ] IP 地址库定期更新与归属地维度的统计扩展
- [ ] 缓存穿透 / 击穿 / 雪崩的系统化防护与本地多级缓存
- [ ] 图片缩略图、压缩与 WebP 转换、CDN 加速
- [ ] 更完善的商品搜索（价格区间、排序、热门搜索）
- [ ] 监控告警与可观测性（日志聚合、指标看板）

---

## 贡献

欢迎 Issue 与 Pull Request：请在提交前保证代码可运行、不提交 `keys.env` 等敏感配置，并在 PR 中说明改动内容与验证方式。

---

## 许可证

本项目仅用于**学习、开发与技术研究**。如需用于生产环境，请按实际业务需求进一步完善安全机制、权限控制、数据备份、日志系统、接口与并发测试、监控告警与数据库优化。

---

## 作者

- GitHub：[@chuhonglin2006](https://github.com/chuhonglin2006)
- 仓库：[chuhonglin2006/Trading_Platform](https://github.com/chuhonglin2006/Trading_Platform)

如果这个项目对你有帮助，欢迎 Star ⭐
