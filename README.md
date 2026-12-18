# 校园二手交易平台 · Trading_Platform

> 一个基于 **FastAPI + Vue 3** 的校园二手物品交易与信息展示平台，采用前后端分离架构，使用 **MySQL** 持久化数据、**Redis** 提供缓存与高并发优化。

[成品展示](https://chuhlblog.top)

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3-42b883?logo=vuedotjs&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-5-646CFF?logo=vite&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.x-4479A1?logo=mysql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-cache%20%26%20rate--limit-DC382D?logo=redis&logoColor=white)

---

## 目录
[项目简介](#项目简介)、[功能特性](#功能特性)、[整体架构](#整体架构)、[技术栈](#技术栈)、[目录结构](#目录结构)、[数据库设计](#数据库设计)、[API 概览](#api-概览)、[快速开始](#快速开始)、[环境变量](#环境变量)、[缓存与并发设计](#缓存与并发设计)、[部署](#部署)、[安全说明](#安全说明)、[常见问题](#常见问题)、[路线图](#路线图)、[许可证](#许可证)

---

## 项目简介

随着校园二手物品交易需求不断增加，学生之间经常存在教材、数码产品、生活用品、服装配饰等闲置物品的交易需求。**Trading_Platform** 为此提供一个校园闲置物品展示与交易平台。

项目采用**前后端分离**架构：

- 后端基于 **FastAPI** 提供 RESTful API，使用 **SQLAlchemy（异步）+ aiomysql** 访问 **MySQL**，使用 **Redis** 做缓存、分布式锁、限流与验证码；
- 前端基于 **Vue 3 + Vite** 构建单页应用，使用 **Pinia** 管理状态、**Vue Router** 管理路由、**Axios** 发起请求；
- 提供独立的 **管理后台**（静态站点，挂载于 FastAPI 的 `/admin`），供管理员审核商品、处理举报、管理用户与订单等。

> 本项目适合作为 FastAPI、Vue 3、SQLAlchemy 异步、Redis 与前后端分离开发的综合学习 / 参考项目。

---

## 功能特性

### 普通用户

| 模块 | 能力 |
| --- | --- |
| 用户系统 | 注册（邮箱验证码 + 图形验证码）、登录、JWT 认证、刷新 Token、退出登录、头像上传、忘记 / 重置密码 |
| 商品系统 | 浏览、分页、详情、搜索、按分类 / 校区筛选、发布、编辑、删除、上架 / 下架、多图上传、浏览量统计 |
| 收藏 | 收藏商品、取消收藏、收藏列表 |
| 订单 | 创建订单、购买 / 出售订单、修改交易时间与地点、确认面交、取消订单、确认收货、完成订单 |
| 在线聊天 | 基于订单会话的实时聊天（WebSocket），消息已读回执 |
| 评价 | 交易完成后对卖家进行评价 |
| 举报 | 举报违规用户 / 商品，由管理员处理 |
| 其他 | 信用分体系、公告展示 |

### 管理员

| 模块 | 能力 |
| --- | --- |
| 用户管理 | 用户列表、查看信息、封禁 / 恢复、信用分管理 |
| 商品管理 | 商品列表、审核通过 / 拒绝、上下架、违规商品处理 |
| 订单管理 | 订单列表、订单详情、异常订单处理 |
| 举报管理 | 举报列表、详情、处理 / 拒绝、对用户与商品采取措施 |
| 公告管理 | 发布、编辑、删除公告 |
| 校区管理 | 校区增删改查与启用 / 停用 |
| 系统监控 | 超级管理员查看服务器信息、日志内容 |
| 管理员账号 | 超级管理员创建 / 管理管理员账号与角色 |

---

## 整体架构

![校园二手交易平台整体架构](docs/architecture.svg)

> 可交互版本（支持明暗主题、动态连线、搜索与导出，建议在浏览器中打开）：[docs/architecture.html](docs/architecture.html)

架构要点：

- **接入层**：`Nginx` 托管 Vue 3 构建产物（`dist`），并将 `/api`、`/images`、`/downloads`、`/admin` 反向代理到 FastAPI。
- **应用层**：单个 `FastAPI` 进程内包含 **业务 API 路由**、**管理 API 路由**、**CRUD 业务层**、**WebSocket 聊天**、**后台定时任务** 与 **认证 / 限流** 等子系统；`lifespan` 负责启动时的建表、缓存预热与后台任务调度。
- **数据层**：`MySQL` 存储主数据；`Redis` 承担缓存、分布式锁、限流、验证码与布隆过滤器；商品 / 头像图片存储于本地磁盘并通过 `/images` 静态挂载。
- **外部依赖**：`SMTP` 邮件服务用于发送注册 / 重置验证码与订单通知。

主要请求流：`终端用户 → Nginx → Vue SPA → /api → FastAPI 路由 → CRUD 业务层 → MySQL / Redis`；聊天走 `WebSocket`，图片与下载走静态挂载。

---

## 技术栈

### 后端

| 技术 | 版本 | 用途 |
| --- | --- | --- |
| Python | 3.10+ | 后端开发语言 |
| FastAPI | 0.162 | Web 框架（异步） |
| Uvicorn | 0.53 | ASGI 服务器 |
| Pydantic | 2.x | 数据校验 |
| SQLAlchemy[asyncio] | 2.0 | ORM（异步） |
| aiomysql / PyMySQL | — | MySQL 异步驱动 |
| Redis[hiredis] | 8.x | 缓存 / 分布式锁 / 限流 / 验证码 |
| python-jose | 3.5 | JWT 签发与校验 |
| passlib + bcrypt | — | 密码哈希 |
| Pillow | 10+ | 图形验证码生成 |
| psutil | 7+ | 服务器状态采集 |
| pybloom-live | 4.0 | 布隆过滤器（缓存穿透保护） |
| py-ip2region | 3.0 | IP 归属地解析 |

完整依赖见 [`back_end/requirements.txt`](back_end/requirements.txt)。

### 前端

| 技术 | 版本 | 用途 |
| --- | --- | --- |
| Vue | 3.4 | 前端框架 |
| Vite | 5.1 | 构建工具 / 开发服务器 |
| Vue Router | 4.3 | 前端路由（history 模式） |
| Pinia | 2.1 | 状态管理 |
| Axios | 1.6 | HTTP 请求（含 401 自动刷新 Token） |
| JavaScript | — | 开发语言 |

### 部署

`Nginx`（静态资源 + 反向代理） · `Uvicorn`（ASGI） · `MySQL 8.x` · `Redis 6+` · HTTPS

---

## 目录结构

```text
Trading_Platform/
├── back_end/                     # 后端（FastAPI）
│   ├── main.py                   # 应用入口：中间件、路由挂载、静态资源
│   ├── routers/                  # 业务 API 路由
│   │   ├── user.py               #   认证 / 用户
│   │   ├── products.py           #   商品 / 分类 / 收藏
│   │   ├── orders.py             #   订单 / 面交 / 销售统计
│   │   ├── chat.py               #   聊天（含 WebSocket）
│   │   ├── reviews.py            #   评价
│   │   ├── reports.py            #   举报
│   │   └── announcements.py      #   公告
│   ├── admin/                    # 管理后台子应用
│   │   ├── routerd_a/            #   管理 API 路由（用户/商品/订单/举报/公告/校区/系统/日志/账号）
│   │   ├── curd_a/               #   管理业务逻辑
│   │   ├── modles_a/             #   管理数据模型
│   │   ├── shemas_a/             #   管理 Pydantic 模型
│   │   └── static/               #   管理后台静态页面（login.html / index.html）
│   ├── crud/                     # 业务逻辑层（SQLAlchemy 异步）
│   ├── modles/                   # 数据库模型
│   ├── schemas/                  # Pydantic 数据模型
│   ├── database/                 # MySQL / Redis 连接配置
│   ├── tools/                    # 工具：JWT、限流、验证码、邮件、图片、监控、缓存预热等
│   ├── migrations/               # 增量 SQL 迁移脚本
│   ├── schema.sql                # 建表脚本（首次启动自动执行）
│   ├── keys.env                  # 环境变量（需自行配置，勿提交）
│   └── requirements.txt
├── front_end_Web/                # 前端（Vue 3 + Vite）
│   ├── src/
│   │   ├── api/                  # Axios 接口封装
│   │   ├── components/           # 通用组件
│   │   ├── views/                # 页面（首页/详情/发布/订单/聊天/个人中心等）
│   │   ├── stores/               # Pinia 状态
│   │   ├── router/               # 路由与守卫
│   │   ├── composables/          # 组合式函数
│   │   └── utils/                # 工具方法
│   ├── index.html
│   ├── vite.config.js            # 开发代理 /api /images /downloads → :8000
│   └── package.json
├── docs/                         # 架构图
│   ├── architecture.svg
│   └── architecture.html
├── README.md
└── .gitignore
```

---

## 数据库设计

数据库名默认 `hkz_market`，共 **13 张表**（建表脚本见 [`back_end/schema.sql`](back_end/schema.sql)）：

| 表 | 说明 |
| --- | --- |
| `users` | 用户（学号、校区、信用分、账号状态、头像） |
| `admins` | 管理员（角色 `super_admin` / `admin`、状态、最近登录） |
| `campuses` | 校区（启用状态、排序） |
| `categories` | 商品分类（`key`、名称、排序） |
| `products` | 商品（标题、价格、分类、校区、审核状态 `pending/approved/rejected`、浏览量等） |
| `product_images` | 商品图片（多图，一对多） |
| `favorites` | 收藏（用户 × 商品） |
| `orders` | 订单（订单号、买卖双方、状态、面交时间地点、金额） |
| `chat_conversations` | 聊天会话（与订单关联） |
| `chat_messages` | 聊天消息（发送者、内容、已读状态） |
| `reviews` | 评价（订单完成后对卖家评分与内容） |
| `reports` | 举报（对象类型、原因、处理状态） |
| `announcements` | 平台公告 |

> 数据库与表在首次启动时由 `lifespan` 调用 `init_database_if_empty()` 自动创建；也可手动导入 `schema.sql`。

---

## API 概览

所有接口以 `/api` 为前缀，启动后端后可访问 `/docs`（Swagger UI）查看完整文档。

<details>
<summary>用户与认证</summary>

- `POST /api/auth/register` · `POST /api/auth/login` · `POST /api/auth/refresh` · `POST /api/auth/logout`
- `GET /api/auth/me` · `GET /api/captcha` · `POST /api/auth/send-code`
- `POST /api/auth/forgot-password/send-code` · `POST /api/auth/reset-password`
- `POST /api/users/me/avatar` · `DELETE /api/users/me/avatar` · `GET /api/users/{user_id}`
</details>

<details>
<summary>商品 / 分类 / 收藏</summary>

- `GET /api/products` · `GET /api/products/search` · `GET /api/products/categories` · `GET /api/products/campuses`
- `GET /api/products/{product_id}` · `GET /api/my` · `GET /api/my/products/{product_id}`
- `POST /api/products` · `PATCH /api/products/{product_id}` · `PATCH /api/products/{product_id}/sold` · `DELETE /api/products/{product_id}`
- `GET /api/users/{other_user_id}/products`
- `POST /api/favorite/{product_id}` · `DELETE /api/favorite/{product_id}` · `GET /api/favorite`
</details>

<details>
<summary>订单 / 面交 / 评价</summary>

- `POST /api/orders` · `GET /api/orders/my` · `GET /api/orders/{order_id}` · `GET /api/sales/my` · `GET /api/sales-statistics`
- `PATCH /api/orders/{order_id}/cancel` · `PATCH /api/orders/{order_id}/receive` · `PATCH /api/orders/{order_id}/complete`
- `PUT /api/orders/{order_id}/meeting` · `POST /api/orders/{order_id}/meeting/confirm` · `GET /api/orders/{order_id}/meeting`
- `POST /api/orders/{order_id}/review` · `GET /api/orders/{order_id}/review`
</details>

<details>
<summary>聊天 / 举报 / 公告</summary>

- `POST /api/chat/conversations` · `GET /api/chat/conversations`
- `GET /api/chat/conversations/{conversation_id}/messages` · `POST /api/chat/conversations/{conversation_id}/messages`
- `POST /api/chat/messages/{message_id}/read` · `WS /api/chat/ws/{conversation_id}`
- `POST /api/reports` · `GET /api/announcements`
</details>

<details>
<summary>管理端（/api/admin/*）</summary>

- 登录与概览：`POST /api/admin/login` · `GET /api/admin/me` · `GET /api/admin/overview`
- 用户：`GET /api/admin/users` · `PATCH /api/admin/users/{user_id}/status`
- 商品：`GET /api/admin/products` · `PATCH /api/admin/products/{product_id}/review` · `PATCH /api/admin/products/{product_id}/status`
- 订单：`GET /api/admin/orders` · `GET /api/admin/orders/{order_id}`
- 举报：`GET /api/admin/reports` · `GET /api/admin/reports/{report_id}` · `PATCH /api/admin/reports/{report_id}/handle` · `PATCH /api/admin/reports/{report_id}/status`
- 公告 / 校区：`/api/admin/announcements`、`/api/admin/campuses`（增删改查）
- 系统 / 日志：`GET /api/admin/system` · `GET /api/admin/logs` · `GET /api/admin/logs/content`
- 管理员账号（超级管理员）：`GET/POST /api/admin/accounts` · `PATCH /api/admin/accounts/{admin_id}/role` · `PATCH /api/admin/accounts/{admin_id}/status`
</details>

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
首次启动会自动建库建表、预热缓存、加载 IP 库并启动后台任务。

> 也可使用：`uvicorn main:app --host 127.0.0.1 --port 8000`

### 3. 启动前端

```bash
cd front_end_Web
npm install
npm run dev
```

开发服务器运行在 `http://127.0.0.1:5173`，并已通过 `vite.config.js` 将 `/api`、`/images`、`/downloads` 代理到 `127.0.0.1:8000`。

生产构建：

```bash
npm run build      # 产物输出到 dist/
```

### 4. 数据库初始化

无需手动建表：后端首次启动检测到数据库为空时会自动执行 `back_end/schema.sql`。
如需手动初始化，可直接将 `schema.sql` 导入 MySQL：

```bash
mysql -u root -p < back_end/schema.sql
```

---

## 环境变量

后端配置位于 `back_end/keys.env`（已加入 `.gitignore`，**请勿提交**）。以 `keys.env.example` 或下表为模板填写（值为示例，请替换为你自己的配置）：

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
| `REDIS_MAX_CONNECTIONS` | Redis 连接池上限 | `50` |
| `REDIS_KEY_SECRET` | Redis key 命名空间 / 混淆密钥 | `<random-string>` |
| `ALGORITHM` | JWT 算法 | `HS256` |
| `SECRET_KEY` | JWT 签名密钥（**务必使用足够长的随机串**） | `<long-random-secret>` |
| `EMAIL_HOST` | SMTP 主机 | `smtp.qq.com` |
| `EMAIL_PORT` | SMTP 端口（SSL） | `465` |
| `EMAIL_ADDRESS` | 发件邮箱 | `noreply@example.com` |
| `EMAIL_AUTH_CODE` | 邮箱授权码 | `<smtp-auth-code>` |
| `ALERT_EMAIL` | 告警接收邮箱 | `admin@example.com` |
| `DISK_ALERT_GB` | 磁盘剩余告警阈值（GB） | `5` |
| `DISK_CHECK_INTERVAL` | 磁盘检查间隔（秒） | `300` |
| `NET_BANDWIDTH_MBPS` | 网卡带宽（用于监控换算） | `100` |

> 前端 `API_BASE_URL` 默认为 `/api`（见 `front_end_Web/src/api/request.js`），部署时由 Nginx 统一反向代理，无需额外配置跨域。

---

## 缓存与并发设计

- **热点缓存**：商品列表、商品详情、热门商品、搜索结果等使用 Redis 缓存，并提供缓存预热；商品详情键形如 `product:detail:{product_id}`。
- **缓存保护**：使用布隆过滤器（`pybloom-live`）抵御缓存穿透，配合缓存版本号降低缓存击穿 / 雪崩影响。
- **分布式锁**：部分高频写操作（如创建订单）使用 Redis 分布式锁，减少重复提交与超卖。
- **接口限流**：基于 Redis 计数的按 IP / 按用户限流（`tools/limit.py`），超限返回 `429` 与 `Retry-After`。
- **数据库行锁**：订单等关键路径使用行级锁保证一致性。
- **异步落库**：商品浏览量先累加于 Redis，由后台任务批量刷新到 MySQL，降低写放大。
- **后台任务**：`lifespan` 启动订单自动收货 / 自动完成、浏览量刷新、磁盘监控、服务器状态采样、缓存预热、IP 归属地回填等定时任务，并在关闭时优雅停止。

---

## 部署

推荐拓扑：

```text
Internet
   │  HTTPS
   ▼
Nginx
 ├── /            →  Vue 静态资源 (front_end_Web/dist)
 ├── /api         →  反向代理 → FastAPI (127.0.0.1:8000)
 ├── /images      →  反向代理 → FastAPI（商品/头像图片）
 ├── /downloads   →  反向代理 → FastAPI（App 下载）
 └── /admin       →  反向代理 → FastAPI（管理后台静态页）
                       │
                ┌──────┴──────┐
                ▼             ▼
              MySQL         Redis
```

Nginx 配置示例：

```nginx
worker_processes 1;
events { worker_connections 1024; }

http {
    include       mime.types;
    default_type  application/octet-stream;
    sendfile      on;
    keepalive_timeout 65;

    map $http_upgrade $connection_upgrade {
        default upgrade;
        ''      close;
    }

    server {
        listen 80;
        server_name your-domain.com;
        client_max_body_size 100m;

        # FastAPI 接口
        location /api/ {
            proxy_pass http://127.0.0.1:8000;
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }

        # 图片 / 下载 / 管理后台
        location /images/    { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; }
        location /downloads/ { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; }
        location /admin      { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; }

        # Vue 前端（history 路由回退到 index.html）
        location / {
            root /path/to/front_end_Web/dist;
            index index.html;
            try_files $uri $uri/ /index.html;
        }
    }
}
```

生产建议：

- 启用 HTTPS（`certbot` / 云厂商证书），并让 API 也走 HTTPS；
- 不要把 `8xxx` 端口或 `--reload` 直接暴露到公网；
- 为 MySQL / Redis 设置强密码、限制监听地址与防火墙；
- 使用 `systemd` / `supervisor` 守护 Uvicorn 进程。

> 反向代理后如需正确获取客户端真实 IP，请透传 `X-Real-IP` / `X-Forwarded-For` 并在 Uvicorn 配置 `proxy_headers`、`forwarded_allow_ips`（项目 `main.py` 已内置）。

---

## 安全说明

- **密码**：使用 `bcrypt` 加盐哈希存储，绝不存明文。
- **JWT**：访问令牌 + 刷新令牌双 Token；刷新令牌可在 Redis 中撤销（退出登录即失效）；前端 401 自动静默刷新。
- **限流与验证码**：登录 / 注册 / 找回密码 / 发验证码等接口均按 IP 限流，并配合图形验证码防刷。
- **上传校验**：图片按文件头校验真实格式、限制大小与数量，防止伪造扩展名与路径穿越。
- **响应头**：统一的中间件补充 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy` 等安全响应头，并记录请求 ID 与耗时。
- **CORS**：通过 `CORS_ALLOWED_ORIGINS` 白名单控制允许来源。
- **敏感配置**：数据库、Redis、JWT、邮箱等密钥统一放在 `keys.env`，已加入 `.gitignore`。

---

## 常见问题

**Q：访问 `http://127.0.0.1:8000/` 返回 404？**
后端主要提供 API，根路径 404 属正常。请访问 `/docs` 查看接口文档。

**Q：前端页面白屏 / 刷新子路由 404？**
路由使用 history 模式，Nginx 需配置 `try_files $uri $uri/ /index.html`；开发时用 `npm run dev`。

**Q：图片无法显示？**
检查 `/images` 是否正确代理到后端、图片文件是否存在于 `back_end/image_data/images/`、以及跨域设置。

**Q：登录后获取到的 IP 是 `127.0.0.1`？**
位于 Nginx 之后需正确透传 `X-Real-IP` / `X-Forwarded-For`，并在 Uvicorn 配置可信代理。

**Q：Redis 无法连接？**
`redis-cli ping` 应返回 `PONG`，再检查地址、端口、密码与防火墙。

---

## 路线图

- [ ] 接口自动化测试（注册 / 登录 / 发布 / 下单 / 取消 / 聊天 / 举报）
- [ ] 缓存穿透 / 击穿 / 雪崩的系统化防护与本地多级缓存
- [ ] 图片缩略图、压缩与 WebP 转换、CDN 加速
- [ ] 更完善的商品搜索（价格区间、排序、热门搜索）
- [ ] 监控告警与可观测性（日志聚合、指标看板）

---

## 许可证

本项目仅用于**学习、开发与技术研究**。如需用于生产环境，请按实际业务需求进一步完善安全机制、权限控制、数据备份、日志系统、接口与并发测试、监控告警与数据库优化。

---

## 作者

- GitHub：[@chuhonglin2006](https://github.com/chuhonglin2006)
- 仓库：[chuhonglin2006/Trading_Platform](https://github.com/chuhonglin2006/Trading_Platform)

如果这个项目对你有帮助，欢迎 Star ⭐
