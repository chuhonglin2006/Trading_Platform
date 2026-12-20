# 校园二手交易平台 · Trading_Platform

> 一个基于 **FastAPI + Vue 3** 的校园二手物品交易与信息展示平台。前后端分离，**MySQL** 持久化主数据，**Redis** 提供缓存、分布式锁、限流与访问统计，支持**设备信任登录**（新设备邮箱验证）、**城市级 IP 归属地**、**本校学生认证**、**聊天内容安全审核**、**用户反馈**，以及**商品综合排序分**与基于搜索历史的**「猜你喜欢」个性化推荐**。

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
- [本校学生认证](#本校学生认证)
- [聊天内容安全审核](#聊天内容安全审核)
- [用户反馈](#用户反馈)
- [商品排序分与搜索推荐](#商品排序分与搜索推荐)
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
- 登录引入**设备信任机制**：浏览器生成稳定的设备标识，未信任的新设备必须通过注册邮箱验证码才能登录；
- 商品发布地、用户资料与登录设备列表展示**城市级 IP 归属地**：基于本地离线的 ip2region XDB 解析，结果缓存于 Redis；
- 新增**本校学生认证**：上传学生证等材料，经管理员审核通过后发布商品总量上限由 10 件提升至 100 件；认证照片保存在私有目录，仅管理员鉴权接口可读取；
- 新增**聊天内容安全审核**与**意见反馈**：聊天中命中联系方式 / 站外引流规则的消息会被整条掩码，用户可在顶部导航提交反馈。
- 新增**商品综合排序分**：`products.rank_score` 由「学生认证 + 信用分 + 新鲜度」构成，列表与搜索按 `rank_score DESC, id DESC` 排序，后台每 **300 秒**刷新一次新鲜度；
- 新增**搜索历史与「猜你喜欢」**：登录用户的搜索词写入 Redis（去重、最多 20 条、30 天过期），首页据此结合卖家认证 / 信用与商品热度推荐最多 20 件商品，并支持一键清除搜索记录；
- 新增**客户端 IP 统一入口与登录加固**：所有业务统一通过 `get_client_ip(request)` 取 IP；管理员登录增加 IP / 账号失败限流，密码校验改为异步线程池并加入 dummy bcrypt 对齐耗时。

> 本项目适合作为 FastAPI、Vue 3、SQLAlchemy 异步、Redis 与前后端分离开发的综合学习 / 参考项目。

---

## 最近更新

本次更新（2026-12-20 晚）在上一版基础上的主要变化，以当前源码为准：

- 🏆 **商品综合排序分 `rank_score`**：`products` 新增 `DECIMAL(10,4)` 排序分列与复合索引 `ix_products_ranked_list (status, review_status, rank_score, id)`；`tools/product_rank.py` 按「已认证 +30 + 信用分 ×0.5 + 新鲜度 40 × 0.5^(创建秒数 / 604800)」计算（保留 4 位小数，**7 天半衰期**）。商品发布、管理员审核通过、评价影响信用分、举报扣分、学生认证通过后都会重算，另有 `product_rank_refresh_loop` 每 **300 秒**刷新全量排序分并使相关缓存失效；列表与搜索统一按 `rank_score DESC, id DESC` 排序（搜索最多返回 50 条）。
- 🔎 **搜索历史**：`tools/search_history.py` 用 Redis + Lua 原子维护 `search:history:{user_id}`（最多 **20 条**、**30 天**过期、重复搜索计数并置顶）；`calculate_keyword_weight` 按搜索时间近因（7 天半衰期）与搜索次数（最多 9 次加成）计算权重。新增 `DELETE /api/search/history` 清空记录，并递增 `recommend:ver:{user_id}` 使推荐缓存失效。
- ✨ **「猜你喜欢」个性化推荐**：新增 `crud/recommendations.py` 与 `GET /api/products/recommendations`。按最近 10 个加权搜索词匹配标题 / 描述 / 分类，叠加已认证卖家 +1.0、信用分 0.01×（上限 100）与 `0.05 × ln(1 + 浏览量)` 热度分；仅推荐在售且审核通过、非本人的商品，每个卖家最多 3 件、共最多 **20 件**；结果缓存于 Redis（TTL 约 5 分钟）。首页新增「猜你喜欢」区块与「清除搜索记录」按钮。
- 🧱 **结构与接口规模**：数据库仍为 **16 张表**（`products` 增加 `rank_score` 列与一个索引）；共 **94 个路由处理器**（业务 **58** + 管理 36，含 1 个 WebSocket），本轮新增 2 个接口；业务路由 9 个模块、管理路由 12 个模块；`back_end/migrations/` 重新提供 `product_rank_score.sql`。
- 🔐 **安全加固**：新增 `tools/client_ip.py` 的 `get_client_ip(request)` 统一取客户端 IP（仅用 Uvicorn 受信代理解析后的 `request.client.host`，不再直接读请求头），`main.py` 中 Uvicorn 设置 `proxy_headers=True`、`forwarded_allow_ips="127.0.0.1"`；新增管理员登录失败限流（15 分钟内同一 IP / 同一账号各最多 10 次失败）；不存在用户登录也执行 dummy bcrypt 以对齐耗时；密码哈希 / 校验改为线程池异步执行（`asyncio.Semaphore(4)`）；Redis 连接池参数更明确（最大 50 连接、健康检查 30 秒等）。
- ⚠️ **升级注意**：旧库需手工执行 [数据库设计](#数据库设计) 中的「旧库升级 DDL（商品排序分）」；启动**不会**自动补 `rank_score` 列与索引。`student_verifications` 表仍没有启动自动建表逻辑，旧库需手工建表（上轮）。若已按上轮说明为 `/api/student-verifications` 添加 Nginx 上传配置，请保留。

> 上一轮加入的**学生认证**、**聊天内容安全审核**、**意见反馈**、**设备信任登录 v2**、**城市级 IP 归属地**、**访问统计**与**日志查看**仍然有效，详见对应章节。

---

## 功能特性

### 普通用户

| 模块 | 能力 |
| --- | --- |
| 用户系统 | 注册（用户名 / 邮箱 / 学号 + 邮箱验证码 + 图形验证码）、用户名登录（兼容邮箱登录）、**新设备邮箱验证**、JWT 访问令牌 + 刷新令牌、退出登录、头像上传、忘记 / 重置密码 |
| 本校学生认证 | 填写姓名、学号、入学年月，上传学生证封面与学生证第一页（JPG / PNG / WEBP，单张 ≤ 5MB）；等待管理员审核；被驳回可查看原因并重新提交；通过后显示「已认证」，发布商品总量上限提升至 100 件 |
| 设备信任 | 首次登录记录设备指纹；新设备需邮箱验证码；个人中心「登录设备」页可查看设备名、最近 IP、归属地、最近登录 / 首次信任时间，并支持移除（`/api/users/me/devices`） |
| 商品系统 | 浏览（默认按综合排序分倒序）、分页、详情、搜索、按分类 / 校区筛选、发布、编辑、删除、上架 / 下架、多图上传、浏览量统计、发布地城市级归属；未认证最多发布 10 件、已认证最多 100 件，每小时最多发布 20 次 |
| 搜索推荐 | 登录用户搜索词自动写入搜索历史（最多 20 条 / 30 天）；首页「猜你喜欢」基于搜索历史、卖家认证与信用、商品热度推荐最多 20 件（每卖家最多 3 件）；支持一键清除搜索记录 |
| 收藏 | 收藏商品、取消收藏、收藏列表 |
| 订单 | 创建订单、购买 / 出售订单、修改交易时间与地点、确认面交、取消订单、确认收货、完成订单、销售统计 |
| 在线聊天 | 基于订单会话的实时聊天（WebSocket），消息已读回执；命中联系方式 / 站外引流规则的整条消息自动掩码并提示 |
| 评价 | 交易完成后对卖家进行评价 |
| 举报 | 举报违规用户 / 商品，由管理员处理 |
| 意见反馈 | 顶部导航「反馈」入口，提交 1–1000 字意见建议 |
| 其他 | 信用分体系（评价影响、举报处理扣分）、公告展示、**城市级 IP 归属地**（用户资料 / 商品发布地 / 登录设备） |

### 管理员

| 模块 | 能力 |
| --- | --- |
| 数据概览 | 用户 / 商品 / 订单 / 举报汇总，今日 / 近 7 日 / 近 30 日新增用户、月活跃用户、7 日用户增长、累计与今日成交额、平均每日销售额、今日 UV / PV、当前在线人数、累计访问 |
| 用户管理 | 用户列表、查看信息、封禁 / 恢复（账号状态管理）；列表返回 `ip_province`、`ip_city` |
| 商品管理 | 商品列表、审核通过 / 拒绝（通过后重算排序分）、上下架、违规商品处理 |
| 学生认证 | 按待审核 / 已通过 / 已驳回筛选认证申请，查看两张学生证图片，通过或填写原因驳回；结果邮件通知用户并使其用户缓存失效 |
| 订单管理 | 订单列表、订单详情、异常订单处理 |
| 举报管理 | 举报列表、详情、处理 / 拒绝、对用户与商品采取措施（含信用分处罚 `punish_score`） |
| 反馈 | 查看全部用户反馈（含用户名、邮箱），按提交时间倒序；页面支持搜索 / 分页 |
| 公告管理 | 发布、编辑、删除公告 |
| 校区管理 | 校区增删改查与启用 / 停用 |
| 系统监控 | 超级管理员查看服务器状态（`/api/admin/system`） |
| 日志查看 | 超级管理员查看应用日志与服务器白名单日志（`/api/admin/logs`、`/api/admin/logs/content`）；文件优先，缺失或不可读时用 `journalctl` 兜底 |
| 管理员账号 | 超级管理员创建 / 管理管理员账号与角色（`super_admin` / `admin`） |

---

## 整体架构

![校园二手交易平台整体架构](docs/architecture.svg)

> 可交互版本（支持明暗主题、动态连线、搜索、引导视图与导出，建议在浏览器中打开）：[docs/architecture.html](docs/architecture.html)
>
> 交互版内置 5 个引导视图：**主链路**、**搜索与推荐**、**学生认证与内容安全**、**登录与设备信任**、**统计与运维**。

架构要点：

| 层 | 组件 | 说明 |
| --- | --- | --- |
| 接入层 | **Nginx** | TLS / HTTP2 / QUIC 统一入口；托管 Vue 构建产物；反向代理 `/api`、`/images`、`/admin`；为 WebSocket 单独配置 Upgrade 透传 |
| 前端 | **Vue 3 SPA** · **管理后台** | SPA 使用 Vite + Pinia + Vue Router + Axios；`utils/device.js` 负责稳定设备标识与指纹；`/admin` 为 FastAPI 静态挂载的原生 HTML/JS 管理后台 |
| 后端 | **FastAPI 应用** | 单个进程（Uvicorn）内包含业务路由、管理路由、CRUD 业务层、WebSocket 聊天、后台任务、认证与防护；`lifespan` 管理启动与优雅关闭 |
| 内容安全 | **聊天内容审核** | `tools/chat_moderation.py`：NFKC 归一化 + 关键词 / 正则匹配，命中联系方式或站外引流规则时整条消息掩码；仅标准库实现 |
| 搜索与推荐 | **排序分 · 搜索历史 · 猜你喜欢** | `tools/product_rank.py` 计算 `rank_score`，`tools/search_history.py` 维护 Redis 搜索历史与权重，`crud/recommendations.py` 在 MySQL 用窗口函数打分推荐；`product_rank_refresh_loop` 每 300 秒刷新新鲜度 |
| 位置服务 | **IP 城市解析** | `tools/ip_region.py` 基于本地 `ip2region_v4.xdb`（启动载入内存）解析公网 IPv4：优先城市、回退省份 / 国家；结果缓存 Redis `ip:region:full:v1:*`，供发布商品、用户资料、设备列表与管理端用户列表使用 |
| 数据层 | **MySQL** · **Redis** · **图片存储** · **认证材料私有存储** | MySQL 存主数据（16 张表，含 `products.rank_score`）；Redis 承担缓存、分布式锁、限流、验证码、布隆过滤器、IP 归属地缓存、搜索历史 / 推荐缓存以及 UV / PV / 在线统计；商品 / 头像图片存本地磁盘并经 `/images` 静态挂载；学生证照片存 `back_end/private_data/student_verifications/`，不对外静态挂载，仅管理员鉴权接口可读 |
| 外部依赖 | **SMTP 邮件服务** | 发送注册 / 重置密码 / 新设备登录验证码、订单通知与学生认证审核结果 |

**主要请求流**：`终端用户 → Nginx → Vue SPA → /api → FastAPI 路由 → CRUD 业务层 → MySQL / Redis`

**新设备登录流**：`POST /api/auth/login`（携带设备指纹）→ 设备未信任返回 `code: 202` + `verify_ticket` → 邮箱验证码（`send-device-code` → `verify-device`）→ 写入 `user_devices` 并信任该设备 → 签发 JWT。

**本校学生认证流**：`POST /api/student-verifications`（multipart，两张图片）→ 校验格式 / 大小并写入私有目录 → `student_verifications`（pending）→ 管理员 `GET /api/admin/student-verifications` → `POST .../{id}/approve` 或 `.../reject` → 更新状态、清用户缓存、发送邮件 → 登录 / 资料接口返回 `isVerified = true` → 发布额度 100 件。

**聊天安全流**：REST / WebSocket → `crud.chat.send_message()` → `moderate_chat_content()`（命中时整条替换为等长 `*`）→ 写 `chat_messages`（`message_type`）→ 接口 / 广播返回 `is_masked`、`mask_category`、`message_type` → 前端 `ChatView.vue` 显示安全提示。

**聊天链路**：Vue SPA 通过 `/api/chat/ws/{conversation_id}` 建立 WebSocket，首帧发送 token 鉴权，`ConnectionManager` 按会话广播消息与已读回执。

**IP 归属地链路**：`ip2region_v4.xdb（启动载入内存）→ get_ip_region / get_ip_city → 优先城市 → Redis ip:region:full:v1:*`；用户资料 `ipProvince`、商品 `publish_province` 与设备列表 `ip_location` 均返回城市；管理端用户列表返回 `ip_province` 与 `ip_city`。

**搜索推荐流**：`GET /api/products/search?product_name=...` → `BackgroundTasks` 写入 `search:history:{user_id}`（Redis Lua）→ 列表 / 搜索按 `rank_score` 排序 → 首页 `GET /api/products/recommendations` → 读取最近 10 个加权搜索词 → MySQL 窗口函数打分（每卖家最多 3 件）→ 返回最多 20 件 → 缓存 `recommend:list:u{id}:pv{product_version}:v{user_version}`。

**排序分刷新流**：`product_rank_refresh_loop`（每 300 秒）→ `refresh_all_product_ranks()` → 重算 `products.rank_score` → `invalidate_ranked_product_caches()` 清列表 / 搜索缓存并递增商品缓存版本；商品发布、审核通过、评价、举报扣分、学生认证通过也会触发 `refresh_seller_rank_and_invalidate(redis, seller_id)` 单卖家刷新。

**客户端 IP 链路**：`Nginx（proxy_set_header X-Forwarded-For $remote_addr）→ Uvicorn（proxy_headers=True、forwarded_allow_ips="127.0.0.1"）→ request.client.host → get_client_ip(request)`。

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
| 聊天内容审核 | 自研规则模块 | 仅标准库；NFKC 归一化 + 关键词 / 正则，命中后整条掩码 |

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
│   ├── routers/                      # 业务 API 路由（9 个模块）
│   │   ├── user.py                   #   认证 / 用户 / 设备信任
│   │   ├── products.py               #   商品 / 分类 / 收藏 / 搜索推荐
│   │   ├── orders.py                 #   订单 / 面交 / 销售统计
│   │   ├── chat.py                   #   聊天（含 WebSocket）
│   │   ├── reviews.py                #   评价
│   │   ├── reports.py                #   举报
│   │   ├── announcements.py          #   公告
│   │   ├── feedbacks.py              #   意见反馈（新增）
│   │   └── student_verifications.py  #   本校学生认证（新增）
│   ├── admin/                        # 管理后台子应用
│   │   ├── routerd_a/                #   管理 API 路由（12 个模块 + all.py 汇总）
│   │   ├── curd_a/                   #   管理业务逻辑（含数据概览 / 学生认证 / 反馈）
│   │   ├── modles_a/                 #   管理数据模型
│   │   ├── shemas_a/                 #   管理 Pydantic 模型
│   │   └── static/                   #   管理后台静态页面（login.html / index.html / js / css）
│   ├── crud/                         # 业务逻辑层（SQLAlchemy 异步；含 recommendations.py 推荐打分）
│   ├── modles/                       # 数据库模型（16 个模型文件）
│   ├── schemas/                      # Pydantic 数据模型（含 student_verifications.py、feedbacks.py）
│   ├── database/                     # MySQL / Redis 连接配置
│   ├── tools/                        # 工具：JWT、设备信任、限流、验证码、邮件、图片、监控、缓存预热、IP 城市解析、product_rank、search_history、client_ip、password_hash、admin_login_limit、chat_moderation、student_verification_storage 等
│   ├── private_data/
│   │   └── student_verifications/    #   学生认证图片私有存储（不对外静态挂载，新增）
│   ├── image_data/images/            #   商品 / 头像等公开图片
│   ├── ip_data/                      #   ip2region_v4.xdb（离线 IPv4 地址库，约 11 MB）
│   ├── Log/                          #   应用日志（Python / MySQL / Redis / Image）
│   ├── schema.sql                    # 全量建表脚本（首次启动自动执行，16 张表）
│   ├── migrations/
│   │   └── product_rank_score.sql    #   旧库手工迁移：products.rank_score 列 + 索引 + 回填
│   ├── keys.env                      # 环境变量（需自行配置，请勿提交）
│   └── requirements.txt
├── front_end_Web/                    # 前端（Vue 3 + Vite）
│   ├── src/
│   │   ├── api/                      # Axios 接口封装（15 个文件，含 feedbacks.js、studentVerifications.js）
│   │   ├── components/               # 通用组件（含 FeedbackDialog.vue、StudentVerificationDialog.vue）
│   │   ├── views/                    # 页面（首页 / 详情 / 发布 / 订单 / 聊天 / 个人中心 / 认证等）
│   │   ├── stores/                   # Pinia 状态
│   │   ├── router/                   # 路由与守卫
│   │   ├── composables/              # 组合式函数
│   │   └── utils/                    # 工具方法（含 device.js 设备标识）
│   ├── index.html
│   ├── vite.config.js                # 开发代理 /api（ws）、/images → 127.0.0.1:8000
│   ├── nginx.config                  # 生产 Nginx 配置（HTTPS / HTTP3 / WebSocket / 缓存）
│   └── package.json
├── docs/                             # 架构图
│   ├── architecture.svg
│   └── architecture.html
└── README.md
```

> 说明：当前仓库快照**不含 `.git`、`.gitignore`**；`back_end/migrations/` 目前只保留 `product_rank_score.sql`（旧库手工执行，见[数据库设计](#数据库设计)），其余结构由启动时 `ensure_*` 逻辑自动补齐。提交代码时请自行忽略 `keys.env`、`Log/`、上传图片等本地产物。

---

## 数据库设计

数据库名默认 `hkz_market`，共 **16 张表**（完整建表脚本见 [`back_end/schema.sql`](back_end/schema.sql)）：

| 表 | 说明 |
| --- | --- |
| `users` | 用户（学号、校区、信用分、账号状态、头像、`last_device_fingerprint` 最近信任设备指纹） |
| `user_devices` | 用户信任设备（`user_id` + `fingerprint` 唯一，`device_name`、`user_agent`、`last_ip`、`trusted`、`created_at`、`last_seen_at`） |
| `admins` | 管理员（角色 `super_admin` / `admin`、状态、最近登录） |
| `campuses` | 校区（启用状态、排序） |
| `categories` | 商品分类（`key`、名称、排序） |
| `products` | 商品（标题、价格、分类、校区、`publish_province` 城市级发布地、上架状态 `status`（`on_sale / off_sale / sold`）、审核状态 `review_status`（`pending / approved / rejected`）、浏览量、**`rank_score` 综合排序分**等；复合索引 `ix_products_ranked_list (status, review_status, rank_score, id)`） |
| `product_images` | 商品图片（多图，一对多） |
| `favorites` | 收藏（用户 × 商品） |
| `orders` | 订单（订单号、买卖双方、状态、面交时间地点、金额） |
| `chat_conversations` | 聊天会话（与订单关联） |
| `chat_messages` | 聊天消息（发送者、内容、`message_type`、已读状态） |
| `reviews` | 评价（订单完成后对卖家评分与内容） |
| `reports` | 举报（对象类型、原因、处理状态） |
| `announcements` | 平台公告 |
| `feedbacks` | **新增**：用户反馈（`user_id`、`content` ≤ 1000、`created_at`） |
| `student_verifications` | **新增**：本校学生认证申请（姓名、学号、入学年月、两张图片文件名、审核状态、驳回原因、审核人、审核时间） |

**表结构要点**：

- `feedbacks`：`id` 主键；`user_id` → `users.id` 外键；`content VARCHAR(1000) NOT NULL`；`created_at`；索引 `idx_feedbacks_user_id(user_id)`、`idx_feedbacks_created_at(created_at)`。
- `student_verifications`：`id` 主键；`user_id` → `users.id`；`name VARCHAR(50)`；`student_id VARCHAR(30)`；`enrollment_month CHAR(7)`（`YYYY-MM`）；`cover_image` / `first_page_image VARCHAR(255)`（随机文件名，不是 URL）；`status ENUM('pending','approved','rejected')` 默认 `pending`；`reject_reason VARCHAR(500)` 可空；`created_at`；`reviewed_at`；`reviewed_by` → `admins.id`；索引 `(user_id, created_at)` 与 `(status, created_at)`。
- `chat_messages.message_type VARCHAR(20) NOT NULL DEFAULT 'text'` 为已有字段，本轮（2026-12-20）未改表结构，仅沿用上一轮新增的 `masked_contact` / `masked_off_platform` / `masked_mixed` 三种取值（见 [聊天内容安全审核](#聊天内容安全审核)）。
- `products.rank_score DECIMAL(10, 4) NOT NULL DEFAULT 0.0000`（位于 `view_count` 之后）由 `tools/product_rank.py` 维护，默认 0；`ix_products_ranked_list (status, review_status, rank_score, id)` 支撑按排序分倒序的列表与搜索查询。定义见 [`back_end/migrations/product_rank_score.sql`](back_end/migrations/product_rank_score.sql) 与 `schema.sql`，算法见[商品排序分与搜索推荐](#商品排序分与搜索推荐)。

**初始化与迁移**：

- 首次启动时 `lifespan` 调用 `init_database_if_empty()`；数据库无业务表时自动执行 `schema.sql` 建表（当前为 16 张表）；
- `tools/ensure_profile_schema.py` 在每次启动时幂等补齐结构：创建 `campuses`、`user_devices` 表，补齐 `users.last_device_fingerprint` / `avatar_url` 列，并在 `campuses` 为空时写入默认校区；
- `tools/ensure_feedback_schema.py` 在每次启动时执行 `CREATE TABLE IF NOT EXISTS feedbacks (...)`（无库名前缀，沿用当前数据库连接）；
- `tools/ip_region.py` 中的 `ensure_product_region_schema()` 只检查 `products.publish_province` 列是否存在，缺失时**不自动改表**而是报错并提示手工执行：
  `ALTER TABLE products ADD COLUMN publish_province VARCHAR(50) NULL AFTER campus;`
- `ensure_review_schema()` 在启动时幂等补齐评价相关结构；
- 启动时还会执行商品发布地城市迁移 `upgrade_product_publish_regions()` 并异步回填 `backfill_product_publish_provinces()`（详见 [IP 归属地（城市级）](#ip-归属地城市级)）；
- **`student_verifications` 没有启动自动建表**：新库由 `schema.sql` 创建；旧库升级需**手工执行**以下 DDL。`back_end/migrations/` 目前只保留 `product_rank_score.sql`（同样需手工执行），旧的 `002_add_avatar_and_campuses.sql`、`003_user_devices.sql` 不再随仓库提供，其结构由 `ensure_profile_schema()` 自动补齐；
- **`products.rank_score` 列与 `ix_products_ranked_list` 索引也不会由启动逻辑补齐**：旧库请执行 [旧库升级 DDL（商品排序分）](#旧库升级-ddl商品排序分)，否则商品查询会因缺少 `rank_score` 列报错；
- `products.publish_province` 与接口中的 `users.ipProvince` 字段名保留历史命名，但值均为**城市级**（旧数据在启动时迁移 / 回填）；
- 如需手动初始化全库：`mysql -u root -p < back_end/schema.sql`。

### 旧库升级 DDL（学生认证）

> 以下 SQL 以 `schema.sql` 中 `hkz_market` 库名为例；若你的数据库名不同，请替换库名前缀。

```sql
CREATE TABLE IF NOT EXISTS hkz_market.student_verifications (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    name VARCHAR(50) NOT NULL,
    student_id VARCHAR(30) NOT NULL,
    enrollment_month CHAR(7) NOT NULL,
    cover_image VARCHAR(255) NOT NULL,
    first_page_image VARCHAR(255) NOT NULL,
    status ENUM('pending', 'approved', 'rejected') NOT NULL DEFAULT 'pending',
    reject_reason VARCHAR(500) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at DATETIME NULL,
    reviewed_by BIGINT UNSIGNED NULL,
    CONSTRAINT fk_student_verifications_user
        FOREIGN KEY (user_id) REFERENCES hkz_market.users (id),
    CONSTRAINT fk_student_verifications_reviewer
        FOREIGN KEY (reviewed_by) REFERENCES hkz_market.admins (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='本校学生认证申请表';

CREATE INDEX idx_student_verifications_user_created
    ON hkz_market.student_verifications (user_id, created_at);
CREATE INDEX idx_student_verifications_status_created
    ON hkz_market.student_verifications (status, created_at);
```

> `feedbacks` 会在启动时自动创建，无需手工执行；如自动建表失败，请检查数据库账号的 `CREATE` 权限。

### 旧库升级 DDL（商品排序分）

> 对应迁移文件 [`back_end/migrations/product_rank_score.sql`](back_end/migrations/product_rank_score.sql)。仅旧库需要手工执行一次；新库由 `schema.sql` 直接创建。执行前请确认已存在 `student_verifications` 表（回填 SQL 会读取其中的 `approved` 记录）。

```sql
USE hkz_market;

ALTER TABLE products
    ADD COLUMN rank_score DECIMAL(10, 4) NOT NULL DEFAULT 0.0000
        COMMENT '综合排序分：认证加成 + 信用分加成 + 新鲜度分' AFTER view_count;

CREATE INDEX ix_products_ranked_list
    ON products (status, review_status, rank_score, id);

UPDATE products p
JOIN users u ON u.id = p.seller_id
LEFT JOIN (
    SELECT DISTINCT user_id
    FROM student_verifications
    WHERE status = 'approved'
) sv ON sv.user_id = p.seller_id
SET p.rank_score = ROUND(
    IF(sv.user_id IS NULL, 0, 30)
    + 0.5 * GREATEST(COALESCE(u.credit_score, 0), 0)
    + 40 * POW(0.5, GREATEST(TIMESTAMPDIFF(SECOND, p.created_at, NOW()), 0) / 604800),
    4
);
```

> 回填公式与 `tools/product_rank.py` 一致：已认证 +30、信用分 ×0.5、新鲜度 40 × 0.5^(创建秒数 / 604800)。后台每 300 秒的刷新任务会重算在售 / 下架且审核通过的商品，因此不手工回填也会在下一轮刷新补齐；但 **`rank_score` 列与索引必须先手工创建**，否则应用查询会失败。新库直接执行 `schema.sql` 即可，无需再执行本迁移。

---

## API 概览

所有接口以 `/api` 为前缀，启动后端后可访问 `/docs`（Swagger UI）查看完整参数与响应模型。
除登录 / 注册 / 验证码等公开接口外，请求需带 `Authorization: Bearer <access_token>`。

> `ipProvince`（用户资料）与 `publish_province`（商品）沿用旧字段名，值已为城市级；`GET /api/users/me/devices` 返回每台设备的 `ip_location`。
> 当前共 **94 个路由处理器**（业务 58 + 管理 36，含 1 个 WebSocket）。本轮新增 `GET /api/products/recommendations` 与 `DELETE /api/search/history`。

<details>
<summary><b>用户、认证与设备信任</b></summary>

- `POST /api/auth/register` · `POST /api/auth/login` · `POST /api/auth/refresh` · `POST /api/auth/logout`
- `GET /api/auth/me` · `GET /api/captcha` · `POST /api/auth/send-code`
- `POST /api/auth/forgot-password/send-code` · `POST /api/auth/reset-password`
- `POST /api/auth/login/send-device-code` · `POST /api/auth/login/verify-device`
- `GET /api/users/me/devices` · `DELETE /api/users/me/devices/{device_id}`
- `POST /api/users/me/avatar` · `DELETE /api/users/me/avatar` · `GET /api/users/{user_id}`
</details>

<details>
<summary><b>学生认证 / 意见反馈（新增）</b></summary>

- `GET /api/student-verifications/me` — 获取当前用户的认证状态与最近一次申请
- `POST /api/student-verifications` — 提交认证（`multipart/form-data`：`name`、`student_id`、`enrollment_month`、`cover_image`、`first_page_image`）
- `POST /api/feedbacks` — 提交反馈（JSON：`{ "content": "..." }`）
- 管理端：`GET /api/admin/student-verifications`、`GET /api/admin/student-verifications/{id}/images/{cover|first_page}`、`POST /api/admin/student-verifications/{id}/approve`、`POST /api/admin/student-verifications/{id}/reject`、`GET /api/admin/feedbacks`

</details>

<details>
<summary><b>商品 / 分类 / 收藏</b></summary>

- `GET /api/products` · `GET /api/products/search` · `GET /api/products/categories` · `GET /api/products/campuses`
- `GET /api/products/recommendations` — 登录用户的「猜你喜欢」（最多 20 件，每卖家最多 3 件；未登录返回空数组）
- `DELETE /api/search/history` — 清空当前用户的搜索历史（需登录）
- `GET /api/products/{product_id}` · `GET /api/my` · `GET /api/my/products/{product_id}`
- `POST /api/products` · `PATCH /api/products/{product_id}` · `PATCH /api/products/{product_id}/sold` · `DELETE /api/products/{product_id}`
- `GET /api/users/{other_user_id}/products`
- `POST /api/favorite/{product_id}` · `DELETE /api/favorite/{product_id}` · `GET /api/favorite`
</details>

> 登录用户调用 `GET /api/products/search` 时，后台任务会把关键词记入 Redis 搜索历史；商品列表与搜索默认按综合排序分倒序。详见[商品排序分与搜索推荐](#商品排序分与搜索推荐)。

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
- 学生认证：`GET /api/admin/student-verifications?status=pending` · `GET /api/admin/student-verifications/{id}/images/{image_type}` · `POST /api/admin/student-verifications/{id}/approve` · `POST /api/admin/student-verifications/{id}/reject`
- 反馈：`GET /api/admin/feedbacks`
- 订单：`GET /api/admin/orders` · `GET /api/admin/orders/{order_id}`
- 举报：`GET /api/admin/reports` · `GET /api/admin/reports/{report_id}` · `PATCH /api/admin/reports/{report_id}/handle` · `PATCH /api/admin/reports/{report_id}/status`
- 公告 / 校区：`/api/admin/announcements`、`/api/admin/campuses`（增删改查）
- 系统 / 日志（超级管理员）：`GET /api/admin/system` · `GET /api/admin/logs` · `GET /api/admin/logs/content`
- 管理员账号（超级管理员）：`GET/POST /api/admin/accounts` · `PATCH /api/admin/accounts/{admin_id}/role` · `PATCH /api/admin/accounts/{admin_id}/status`
</details>

---

## 认证与设备信任

### 设备标识（v2）

前端 [`front_end_Web/src/utils/device.js`](front_end_Web/src/utils/device.js) 负责生成并持久化设备标识：

- 首次访问时用 `crypto.getRandomValues` 生成 128 位随机数，转成 32 位小写十六进制字符串作为设备 ID，保存在 `localStorage` 的 **`cm_device_id_v1`** 键中（`crypto` 不可用时用 `Date.now + Math.random` 兜底）；
- 每次读取时校验 `/^[0-9a-f]{32}$/`，缺失或非法则重新生成并回读（处理双标签页首次并发写入）；
- 上传的设备指纹是 **`SHA-256("device-id-v1:" + deviceId)`**（`crypto.subtle` 不可用时退化为双 32 位 FNV 风格哈希，输出 16 位 hex）；
- 仅当 `localStorage` 不可用（如部分隐私模式）时，才回退到旧版环境特征指纹：User-Agent、语言、屏幕分辨率 / 色深 / 设备像素比、时区、CPU 核数、设备内存、Canvas、WebGL 供应商 / 渲染器 / 最大纹理尺寸、AudioContext；
- 设备名仍由 UA 解析，形如 `Chrome on Windows`，最长 100 字符。

> 设备 ID 是随机值而非硬件序列号，**只上传哈希**。清理浏览器站点数据、换浏览器或使用无痕窗口会生成新的设备 ID，该设备需要重新通过邮箱验证。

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

## 本校学生认证

学生认证是上一版（2026-12-19）新增的核心功能：学生提交真实姓名、学号、入学年月与学生证照片，经管理员审核通过后成为「已认证」用户，发布商品总量上限从 **10 件** 提高到 **100 件**。

### 认证状态

`GET /api/student-verifications/me`（需登录）返回当前用户的认证状态与最近一次申请（示例字段）：

```json
{
  "code": 200,
  "message": "获取认证状态成功",
  "data": {
    "status": "rejected",
    "is_verified": false,
    "reject_reason": "学生证照片不清晰，请重新上传",
    "application": {
      "id": 12,
      "name": "张三",
      "student_id": "2024010101",
      "enrollment_month": "2024-09",
      "status": "rejected",
      "reject_reason": "学生证照片不清晰，请重新上传",
      "created_at": "2026-12-19 21:10:00",
      "reviewed_at": "2026-12-19 21:30:00"
    }
  }
}
```

| `status` | 含义 | 前端按钮 |
| --- | --- | --- |
| `none` | 从未提交 | 本校学生认证 |
| `pending` | 已提交，待管理员审核（再次提交返回 409） | 审核中（禁用） |
| `approved` | 任一申请已通过（`is_verified = true`，不可再次提交） | 已认证（禁用） |
| `rejected` | 最近一次申请被驳回，可查看原因并重新提交 | 重新提交认证 |

- `is_verified` 为 `true` 当且仅当该用户存在任一 `approved` 记录；
- `status` 优先取 `approved`，否则取最近一次申请的状态，无申请为 `none`；
- `reject_reason` 仅在最近一次申请为 `rejected` 时返回；
- `application` 不包含图片字段（图片由管理员接口单独读取）；
- 提交被驳回后可修改材料重新提交，历史申请记录保留。

### 提交认证

`POST /api/student-verifications`（需登录，`multipart/form-data`，按 IP 限流：`student_verification_submit`，10 次 / 小时）：

| 字段 | 类型 | 校验 |
| --- | --- | --- |
| `name` | 文本 | 非空，去空格后 ≤ 50 字符（错误：「请填写姓名」/「姓名不能超过50个字符」） |
| `student_id` | 文本 | 非空，≤ 30 字符（错误：「请填写学号」/「学号不能超过30个字符」） |
| `enrollment_month` | 文本 | 必须匹配 `^(19|20)\d{2}-(0[1-9]|1[0-2])$`，如 `2024-09`（错误：「请选择入学时间」/「入学时间格式不正确，请选择年月（如 2024-09）」） |
| `cover_image` | 文件 | 学生证封面，必填 |
| `first_page_image` | 文件 | 学生证第一页内容，必填 |

- 两张图片均需满足：大小 ≤ **5MB**，按文件头魔数识别为 **JPG / PNG / WEBP**（不信任扩展名与 Content-Type）；错误文案如「只允许上传 JPG、PNG、WEBP 格式的学生证封面」「学生证封面大小不能超过5MB」；
- 提交时先保存图片，再在事务中 `SELECT ... FOR UPDATE` 锁定用户行并读取该用户的全部申请：
  - 已有 `approved` → `409`「你已经通过本校学生认证，无需重复提交」；
  - 已有 `pending` → `409`「你已有待审核的认证申请，请耐心等待审核结果」；
  - 否则新建一条 `pending` 申请，返回「认证申请已提交，请等待审核」；若中途异常会删除已保存的图片；
- 前端组件 `components/StudentVerificationDialog.vue`：姓名、学号、入学年月（年 / 月两个下拉）、两张图片上传与预览；提交前做格式 / 大小校验，成功提示「认证申请已提交，请等待审核」；被驳回时预填上次填写的信息；
- 个人中心（`views/ProfileView.vue`）头部显示「认证：已认证 / 未认证」，按钮文案随状态变化（见上表），被驳回时显示「驳回原因：…」；提交成功后会刷新用户 `isVerified` 状态。

### 图片私有存储

- 保存目录：`back_end/private_data/student_verifications/`（位于 Web 静态目录之外，**不**通过 `/images` 暴露）；
- 文件名为 `uuid4().hex` + 按魔数识别出的扩展名（如 `a1b2...c3.jpg`），数据库中只保存文件名；
- 写入前读取至多 5MB + 1 字节判断空文件 / 超限，再校验魔数；首张写入失败会回滚，后续失败会删除已写入的文件；
- 读取接口 `GET /api/admin/student-verifications/{id}/images/{image_type}`（`image_type` 为 `cover` 或 `first_page`，需管理员登录）：
  - 校验 `image_type`（错误「图片类型不正确」）、申请存在（404「认证申请不存在」）、文件存在（404「认证材料图片不存在」）；
  - 校验文件名 `basename` 防路径穿越；
  - 通过 `FileResponse` 返回图片，并设置 `Cache-Control: private, no-store`；
- 部署时请确保后端运行用户对该私有目录有读写权限，并将其纳入备份范围；不要把该目录配置为 Nginx 静态目录。

### 管理端审核

| 接口 | 说明 |
| --- | --- |
| `GET /api/admin/student-verifications?status=pending` | 申请列表；`status` 可取 `pending` / `approved` / `rejected`，默认 `pending`；非法值返回 400「审核状态不合法」；按提交时间倒序；返回申请人 `username`、`email`、`name`、`student_id`、`enrollment_month`、`status`、`reject_reason`、`created_at`、`reviewed_at`、`reviewed_by`、`reviewer_name`，以及 `cover_image_url` / `first_page_image_url` |
| `GET /api/admin/student-verifications/{id}/images/{image_type}` | 读取私有学生证图片（见上） |
| `POST /api/admin/student-verifications/{id}/approve` | 审核通过 |
| `POST /api/admin/student-verifications/{id}/reject` | 驳回，body `{ "reason": "驳回原因" }`，`reason` 去空格后非空且 ≤ 500 字 |

审核逻辑（`admin/curd_a/student_verifications.py`）：

- 事务内 `SELECT ... FOR UPDATE` 锁定申请行；申请不存在 → 404；非 `pending` → 409「该认证申请已处理，请刷新列表」；用户不存在 → 404「申请用户不存在」；
- 写入 `status`、`reviewed_by`、`reviewed_at`、`reject_reason`（通过时清空）并提交；
- 提交后调用 `invalidate_user(redis, user_id)` 清除用户缓存，随后通过 `asyncio.to_thread(send_email, ...)` 发送审核结果邮件：
  - 通过主题「本校学生认证审核通过」，正文说明「发布商品数量上限已提升至 100 件」；
  - 驳回主题「本校学生认证审核未通过」，正文包含 `html.escape` 后的驳回原因并提示可修改材料重新提交；
  - 邮件发送失败只记录日志，不回滚审核结果；
- 管理后台左侧导航新增「学生认证」标签页，可按状态查看申请、打开两张图片、执行通过 / 驳回（`admin/static/js/dashboard.js` 的 `loadStudentVerifications` / `showStudentVerificationDetail` / `approveStudentVerification` 等）。

### 发布额度与 `isVerified`

- `back_end/crud/produces.py`：`UNVERIFIED_PUBLISH_LIMIT = 10`，`VERIFIED_PUBLISH_LIMIT = 100`；
- 发布商品时在 Redis 锁 `publish:lock:{user_id}`（`nx`、60 秒过期）内，用数据库 `SELECT ... FOR UPDATE` 锁定用户行，**直接查询** `student_verifications` 是否存在 `approved` 记录，再统计 `products` 中该用户的商品总数（待审核 / 下架 / 已售均计入；商品为物理删除）；
- 超限返回 400：未认证「未认证用户最多发布 10 件商品，通过本校学生认证后可发布 100 件」；已认证「已认证用户最多发布 100 件商品」；
- 原有发布频率限制仍然生效：同一用户每小时最多发布 20 次（`publish:count:{user_id}`，窗口 3600 秒），超限 429「发布过于频繁,请稍后重试」；Redis 锁重复返回 429「正在发布中,请勿重复提交」；单商品最多 9 张图；
- 用户登录 / 注册 / 资料 / 卖家信息接口均返回 `isVerified`（`true` / `false`）；`users` 相关缓存数据包含 `is_verified`，审核通过后会清除用户缓存使新状态尽快生效；
- 商品详情页、卖家主页与个人中心根据 `seller.isVerified` / 当前用户 `isVerified` 显示「认证：已认证 / 未认证」。

---

## 聊天内容安全审核

`back_end/tools/chat_moderation.py` 实现基于规则的聊天内容审核，仅使用 Python 标准库，在**写入数据库之前**执行。

### 处理流程

1. 对消息内容做 `unicodedata.normalize("NFKC", content).lower()`，并压缩为去空白 / 分隔符 / 零宽字符的形式用于匹配（避免用空格、标点、全角字符规避规则）；
2. 检查联系方式类与站外引流类关键词（`CONTACT_KEYWORDS` / `OFF_PLATFORM_KEYWORDS`），以及微信号 / QQ 号、手机号、座机、长数字（排除 `YYYYMMDD` 这类日期）、邮箱、URL、裸域名等正则规则；
3. 命中任意规则后，把**整条消息**替换为等长的 `*`（长度与原内容一致）；原内容不写入数据库、不写入日志，只记录 `is_masked` / `mask_category`；
4. 写入 `chat_messages.message_type`：未命中为 `text`；命中联系方式为 `masked_contact`、站外引流为 `masked_off_platform`、两者都有为 `masked_mixed`；
5. 返回 / 广播消息时附带 `is_masked`（布尔）、`mask_category`（`contact` / `off_platform` / `mixed` / `null`）与 `message_type`。

### 覆盖范围与限制

- REST `POST /api/chat/conversations/{id}/messages` 与 WebSocket `/api/chat/ws/{id}` 发送路径共用 `crud.chat.send_message()`，因此两处都会经过审核；
- 历史消息同样通过 `_message_data()` 返回 `is_masked` / `mask_category`（旧消息 `message_type` 为 `text`，视为未命中）；
- 前端 `views/ChatView.vue` 对 `is_masked` 消息显示安全提示（区分本人发送与他人发送，以及联系方式 / 站外引流 / 混合三类原因），提示内容已自动屏蔽为 `*` 号、请通过平台沟通与交易；
- 消息长度上限仍为 500 字符，发送频率仍为每用户 30 条 / 60 秒（REST 与 WebSocket 共用限流键 `ratelimit:chat:{user_id}`）；
- 规则是启发式关键词 + 正则匹配，**不保证 100% 召回或零误报**；规则集中在 `CONTACT_KEYWORDS` / `OFF_PLATFORM_KEYWORDS` 与相应正则中，可按业务调整；
- 本轮（2026-12-20）未改动 `chat_messages` 表结构：`message_type` 列此前已存在，只是沿用上一轮的掩码类取值。

---

## 用户反馈

- 提交接口：`POST /api/feedbacks`（需登录），JSON body `{ "content": "..." }`；`content` 去掉首尾空白后必须非空且 ≤ 1000 字，否则返回 400；按 IP 限流 `feedback` 10 次 / 小时；成功返回「反馈提交成功」及 `{id, user_id, content, created_at}`；
- 数据表 `feedbacks`：`id`、`user_id`、`content VARCHAR(1000)`、`created_at`；启动时由 `ensure_feedback_schema()` 自动 `CREATE TABLE IF NOT EXISTS`；
- 管理端接口：`GET /api/admin/feedbacks`（需管理员登录），按 `created_at` 倒序返回全部反馈，并 LEFT JOIN `users` 带出 `username`、`email`；前端表格在浏览器侧做搜索 / 分页；
- 前端：`TopBar.vue` 增加「反馈」按钮与 `FeedbackDialog.vue` 弹窗（最多 1000 字，含字数统计与提交状态）；`api/feedbacks.js` 的 `create()` 调用 `POST /feedbacks`；管理后台左侧导航新增「反馈」标签页（`loadFeedbacks`）；
- 相关 Pydantic 模型在 `back_end/schemas/feedbacks.py`，CRUD 在 `back_end/crud/feedbacks.py` 与 `back_end/admin/curd_a/feedbacks.py`。

---

## 商品排序分与搜索推荐

2026-12-20 新增的排序与推荐链路由三个文件协作：`back_end/tools/product_rank.py`（排序分）、`back_end/tools/search_history.py`（搜索历史与权重）、`back_end/crud/recommendations.py`（猜你喜欢）；接口位于 `back_end/routers/products.py`，后台任务由 `back_end/tools/lifespan.py` 启动。

### 商品综合排序分 `rank_score`

- **字段与索引**：`products.rank_score DECIMAL(10, 4) NOT NULL DEFAULT 0.0000`（在 `view_count` 之后），以及 `ix_products_ranked_list (status, review_status, rank_score, id)`。迁移 SQL 见 [`back_end/migrations/product_rank_score.sql`](back_end/migrations/product_rank_score.sql)，`schema.sql` 已同步。
- **公式**（`calculate_rank_score()`，保留 4 位小数）：

  ```text
  rank_score = round(
      (已通过学生认证 ? 30 : 0)
      + 0.5 × max(credit_score, 0)
      + 40 × 0.5 ^ (max(now − created_at, 0) 秒 / 604800),
      4
  )
  ```

  常量：`RANK_WEIGHT_VERIFIED = 30.0`、`RANK_WEIGHT_CREDIT = 0.5`、`RANK_WEIGHT_FRESHNESS = 40.0`、`RANK_FRESHNESS_HALF_LIFE_DAYS = 7.0`、`RANK_SCORE_DECIMALS = 4`；新鲜度分每 7 天减半，认证状态取该卖家是否存在 `approved` 的学生认证记录。
- **写入时机**：
  - 发布商品时计算初始排序分；管理员审核通过时调用 `apply_product_rank_score()`；
  - 评价影响信用分（`crud/reviews.py`）、举报处理扣分（`admin/curd_a/reports.py`，仅 `deduct_score`）、学生认证通过（`admin/curd_a/student_verifications.py`）后，调用 `refresh_seller_rank_and_invalidate(redis, seller_id)` 重算该卖家的商品并失效相关缓存；
  - 后台任务 `product_rank_refresh_loop` 每 **300 秒**（`RANK_REFRESH_INTERVAL_SECONDS`）执行 `refresh_all_product_ranks()`，重算 `review_status = 'approved'` 且 `status IN ('on_sale', 'off_sale')` 的商品；有更新时调用 `invalidate_ranked_product_caches(redis)`。
- **排序**：`get_products_list_from_mysql` 与 `search_product_from_mysql` 均使用 `ORDER BY rank_score DESC, id DESC`；搜索结果最多返回 50 条。
- **缓存**：列表缓存键 `product:list:rank:v{version}:{page}:{page_size}`，搜索缓存键 `product:search:rank:v{version}:{md5(keyword)}`；缓存版本号键为 `product:cache:version:v2`（`tools/product_cache_version.py`），失效时会清理本地列表 / 搜索缓存并递增版本。

### 搜索历史（Redis + Lua）

- 登录用户调用 `GET /api/products/search?product_name=...` 时，服务端通过 `BackgroundTasks` 调用 `record_search_keyword(redis, user_id, keyword)`；未登录不记录。关键词超过 50 字符时接口返回 `code: 400`「搜索关键词过长」（`SEARCH_KEYWORD_MAX_LEN = 50`）；记录前会去空白并归一化，最多保留 30 字符（`SEARCH_KEYWORD_MAX_LENGTH`）。
- Redis 键 `search:history:{user_id}`，值为 JSON 数组，每条 `{keyword, count, last_searched_at}`（毫秒时间戳），旧 → 新排列；Lua 脚本原子完成去重、`count + 1`、移到末尾、截断至最近 **20 条**，并刷新 TTL **30 天**（`SEARCH_HISTORY_MAX_ITEMS = 20`）。
- 版本号键 `recommend:ver:{user_id}`：新增搜索词或清空历史时 `INCR`（TTL 30 天），使推荐缓存键自然变化。
- 推荐权重（`calculate_keyword_weight`，最近 `RECOMMEND_MAX_KEYWORDS = 10` 个关键词）：

  ```text
  weight = 1.0 × (1 + 0.5 × 0.5 ^ (距上次搜索天数 / 7))
              × (1 + 0.15 × min(count − 1, 9))
  ```

  结果保留 6 位小数；近因半衰期 7 天，次数加成最多 9 次（`KEYWORD_WEIGHT_BASE = 1.0`、`RECENCY_BONUS = 0.5`、`FREQ_STEP = 0.15`、`FREQ_MAX_COUNT = 10`）。
- `DELETE /api/search/history`（需登录）调用 `clear_search_history` 删除键并递增推荐版本号，成功返回「搜索记录已清除」；失败返回 500「清除搜索记录失败，请稍后重试」。
- 前端：`HomeView.vue` 监听搜索框输入（400ms 防抖）调用搜索；登录用户可见「清除搜索记录」按钮；首页展示「猜你喜欢」区块（副标题「根据你最近的搜索，为你挑选了一些好物」）。

### 「猜你喜欢」个性化推荐

`crud/recommendations.py` 的 `get_recommendations(redis, user_id)`：

- **输入**：用户最近 10 个加权搜索词；没有搜索历史时直接返回空数组（接口仍返回 `code: 200`、`data: []`）。
- **候选**：仅 `status = 'on_sale'` 且 `review_status = 'approved'`、卖家不是当前用户的商品；每个关键词必须至少命中标题 / 描述 / 分类名称 / 分类 key 之一。
- **打分**（MySQL 8 窗口函数，使用 `FORCE INDEX (ix_products_list)`）：
  - 关键词匹配：`weight × (标题命中 ×10 + 描述命中 ×4 + 分类名称命中 ×3 + 分类 key 命中 ×3)`；
  - 卖家加成：已通过学生认证 +1.0；信用分 `0.01 × min(max(credit_score, 0), 100)`；
  - 热度：`0.05 × ln(1 + min(max(view_count, 0), 1_000_000))`；
  - 汇总 `recommend_score` 倒序排列；
- **限流与去重**：`ROW_NUMBER() OVER (PARTITION BY seller_id ORDER BY 得分 DESC, id DESC)`，每个卖家最多保留 **3 件**；最终最多 **20 件**（`RECOMMEND_MAX_PER_SELLER = 3`、`RECOMMEND_MAX_ITEMS = 20`）；返回时批量加载分类 / 卖家 / 图片并保持得分顺序；
- **缓存**：Redis 键 `recommend:list:u{user_id}:pv{product_version}:v{user_version}`；非空结果 TTL `300 + rand(0, 60)` 秒，空结果 `30 + rand(0, 10)` 秒；商品版本（`product:cache:version:v2`）或搜索历史版本变化都会自然换键；
- **接口**：`GET /api/products/recommendations`（按 IP 限流 `products_recommend` 120 次 / 60 秒；未登录返回空数组，`data: []`）；
- **前端**：`HomeView.vue` 在登录且推荐非空时展示「猜你喜欢」网格，最多 20 个 `ProductCard`。

### 相关接口速查

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/products/recommendations` | 登录用户的个性化推荐（最多 20 件） |
| `DELETE` | `/api/search/history` | 清空当前用户搜索历史并失效推荐缓存 |
| `GET` | `/api/products/search` | 搜索（登录用户自动记录搜索历史；最多返回 50 条） |

> 排序分与推荐计算都基于 MySQL 实时数据；Redis 只缓存搜索历史、版本号与推荐结果。删除 `recommend:ver:{user_id}` 可使该用户推荐立即重算；删除 `recommend:list:*` / `search:history:*` 也可清空对应缓存。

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
| `GET /api/admin/logs` | 列出应用日志（`back_end/Log/*.log`）与白名单服务器日志，包含 `name`、`key`、`source`、`via`（`file` / `journalctl`）、`path`、`size`、`modified_at` |
| `GET /api/admin/logs/content?key=...&lines=1000` | 读取日志末尾 N 行（默认 1000，最大 5000）；`key` 形如 `app:Python.log` 或 `server:system`；兼容旧的 `filename` 参数；返回 `source`、`via`、`name`、`path`、`size`、`modified_at`、`total_lines`、`show_lines`、`content` |

服务器日志白名单（`admin/routerd_a/logs.py`）：

| key | 首选文件（存在则优先） | 备选路径 | `journalctl` 兜底 |
| --- | --- | --- | --- |
| `system` | `/var/log/syslog` | `/var/log/messages` | `journalctl --no-pager -o short-iso -n {lines}` |
| `auth` | `/var/log/auth.log` | `/var/log/secure` | 同上 + `-t sshd -t sudo -t login -t su` |
| `kern` | `/var/log/kern.log` | — | 同上 + `-k` |
| `nginx-error` | `/www/wwwlogs/chuhlblog.top.error.log` | — | — |
| `nginx-access` | `/www/wwwlogs/chuhlblog.top.log` | — | — |
| `dpkg` | `/var/log/dpkg.log` | `/var/log/dnf.log` | — |

- 仅超级管理员可访问（`get_supper_admin_info`）；只读取白名单路径，应用日志文件名校验防止路径穿越；
- 文件优先：取第一个存在且非空的候选路径；文件不存在 / 为空 / 无读权限且 `journalctl` 可用时，自动改用 `journalctl`（10 秒超时），列表项名称会标注「（journalctl）」；
- 若 `journalctl` 也不可用或后端用户无读取系统日志权限，返回 403，并提示把运行后端的用户加入 `adm` 与 `systemd-journal` 组（如 `usermod -aG adm,systemd-journal <后端运行用户>`，然后重启后端服务）；
- Nginx 日志路径以项目实际域名为准，部署到其他域名 / 目录时请修改 `SERVER_LOGS` 配置；
- 兼容 Debian / Ubuntu（`syslog`、`auth.log`、`dpkg.log`）与 Alibaba Cloud Linux / RHEL / CentOS（`messages`、`secure`、`dnf.log`）。

### 后台任务

`lifespan` 启动时创建并管理以下异步任务，关闭时取消并优雅收尾：

- 订单自动收货 / 自动完成（约 30 秒循环）；
- 商品浏览量从 Redis 批量刷新到 MySQL；
- 商品排序分刷新（`product_rank_refresh_loop`，每 300 秒，重算在售 / 下架且审核通过商品的 `rank_score`，有更新时失效相关缓存，见[商品排序分与搜索推荐](#商品排序分与搜索推荐)）；
- 磁盘空间监控与告警邮件；
- 服务器状态采样（供 `/api/admin/system` 展示）；
- 缓存预热（Redis 热点数据 + 布隆过滤器初始化）；
- 商品发布地城市级归属地迁移与回填（见下一节）。

---

## IP 归属地（城市级）

后端通过 `back_end/tools/ip_region.py` 提供**城市级** IP 归属地，核心逻辑：

- **离线地址库**：`back_end/ip_data/ip2region_v4.xdb`（约 11 MB）在 `lifespan` 中由 `init_ip_region_searcher()` 一次性载入内存，后续查询直接读内存，不需要外部服务；
- **统一解析函数**：`get_ip_region(redis, ip)` 返回 `{country, province, city}` 三部分；`get_ip_city(redis, ip)` 调用它并按「城市 → 省份 → 国家」优先展示（`_display_from_parts`），都为空则返回「未知」；`get_ip_province` 保留为 `get_ip_city` 的别名；
- **解析规则**：XDB 返回 `国家|省份|城市|运营商|国家代码`，城市无效时回退省份、国家，否则返回空串；仅接受公网 IPv4（`ipaddress.is_global` 且 IPv4），内网 / 非法 IP / IPv6 直接返回空串；
- **缓存**：Redis 键 **`ip:region:full:v1:{ip}`**（旧 `ip:region:v3:*` 已不再使用）；已知结果缓存 **7 天**，未知结果仅缓存 **10 分钟**；缓存读写异常只记录日志、不抛错；
- **兼容别名**：接口字段 `ipProvince`（用户资料、卖家资料）与 `publish_province`（商品）保留原字段名，值已升级为城市；
- **使用位置**：
  - 商品发布 `POST /api/products` 按请求 IP 写入 `products.publish_province`；
  - 用户注册 / 登录 / 资料接口按 IP 计算 `ipProvince`；
  - `GET /api/users/me/devices` 返回 `ip_location`（信任设备的最近 IP 归属地）；
  - 管理端用户列表 `GET /api/admin/users` 为每个用户计算 `ip_province` 与 `ip_city`（取 `last_login_ip`，缺失时回退 `register_ip`，每个请求内按 IP 复用结果）；
  - 前端在商品详情、卖家主页、个人中心展示「IP属地」，登录设备页展示「归属地」；管理端用户列表展示省 / 市。
- **客户端 IP 统一入口**：所有业务（登录、注册、发布商品、限流、访问统计、管理员登录等）统一调用 `tools/client_ip.py` 的 `get_client_ip(request)`，只取 Uvicorn 处理后的 `request.client.host`（去掉 IPv6 方括号 / scope，把 `::ffff:a.b.c.d` 规范为 IPv4，未知时返回 `"unknown"`），不再直接读取 `X-Forwarded-For` 等请求头。`main.py` 以 `uvicorn.run(..., proxy_headers=True, forwarded_allow_ips="127.0.0.1")` 启动，仅信任本机代理；Nginx 需设置 `proxy_set_header X-Real-IP $remote_addr;` 与 `proxy_set_header X-Forwarded-For $remote_addr;`（仓库 `nginx.config` 已包含）。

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
首次启动会自动建库建表（`schema.sql` 已包含 16 张表及 `products.rank_score`）、补齐 `user_devices` / `feedbacks` 等结构、预热缓存、加载 IP 库并启动后台任务。**旧库**还需手工执行 [旧库升级 DDL（商品排序分）](#旧库升级-ddl商品排序分) 与上轮的学生认证 DDL。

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
已有数据库升级时：

- `ensure_profile_schema()` 会自动补齐 `user_devices`、`users.last_device_fingerprint` 等结构；
- `ensure_feedback_schema()` 会自动创建 `feedbacks` 表；
- **旧库需执行 `back_end/migrations/product_rank_score.sql`**：为 `products` 增加 `rank_score` 列与 `ix_products_ranked_list` 索引并回填排序分（见 [旧库升级 DDL（商品排序分）](#旧库升级-ddl商品排序分)）；否则商品列表 / 搜索会因缺少列而报错；
- **`student_verifications` 表不会被自动创建**：请执行 [数据库设计](#数据库设计) 中的「旧库升级 DDL（学生认证）」；否则学生认证相关接口会因表不存在而报错；
- 缺少 `products.publish_province` 列时请执行上一节的 `ALTER TABLE`；
- 确认 `back_end/private_data/student_verifications/` 目录存在且后端进程可写（首次保存图片时会创建目录）。

---

## 环境变量

后端配置位于 `back_end/keys.env`（**请勿提交**到版本库）。以下值为示例，请替换为你自己的配置：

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

> 本轮（2026-12-20）没有新增环境变量；`REDIS_MAX_CONNECTIONS`、`REDIS_USERNAME` 等沿用上一版。

---

## 缓存与并发设计

- **热点缓存**：商品列表、商品详情、热门商品、搜索结果等使用 Redis 缓存，并提供缓存预热；商品详情键形如 `product:detail:{product_id}`。
- **缓存保护**：使用布隆过滤器（`pybloom-live`）抵御缓存穿透，配合缓存版本号降低缓存击穿 / 雪崩影响。
- **分布式锁**：部分高频写操作（如创建订单、商品发布）使用 Redis 分布式锁，减少重复提交与超卖。商品发布锁为 `publish:lock:{user_id}`（`nx`、60 秒过期），锁内用数据库 `SELECT ... FOR UPDATE` 锁定用户行，再校验认证状态与商品总数。
- **接口限流**：基于 Redis 计数的按 IP / 按用户限流（`tools/limit.py`），超限返回 `429` 与 `Retry-After`。学生认证提交 `student_verification_submit`（10 次 / 小时，按 IP）、反馈 `feedback`（10 次 / 小时，按 IP）、推荐 `products_recommend`（120 次 / 60 秒，按 IP）；聊天发送为 30 条 / 60 秒 / 用户；商品发布为 20 次 / 小时 / 用户。
- **数据库行锁**：订单、设备移除、学生认证提交与审核等关键路径使用 `SELECT ... FOR UPDATE` 行级锁保证一致性（学生认证提交时锁用户行与申请记录，审核时锁申请行）。
- **异步落库**：商品浏览量先累加于 Redis，由后台任务批量刷新到 MySQL，降低写放大。
- **用户缓存**：用户信息使用本地缓存 + Redis 双层缓存，用户状态 / 信用分 / 认证状态变化时失效（审核通过或驳回后调用 `invalidate_user(redis, user_id)`）。
- **在线与访问统计**：`stats:visit:{day}`、`stats:pv:{day}`、`stats:visit:total`、`stats:online:users` 均为 Redis 轻量结构。
- **IP 归属地缓存**：Redis `ip:region:full:v1:{ip}`（已知 7 天、未知 10 分钟）；商品发布地城市迁移标记 `migration:product_publish_city:v1` 用于记录“每库只迁移一次”。
- **排序与推荐缓存**：列表缓存键带版本号 `product:list:rank:v{version}:{page}:{page_size}`（本地 TTLCache 15 秒 / Redis 60 秒左右），搜索缓存 `product:search:rank:v{version}:{md5(keyword)}`（本地 10 秒 / Redis 60 秒左右）；搜索历史 `search:history:{user_id}`（最多 20 条、30 天）、推荐版本 `recommend:ver:{user_id}`、推荐结果 `recommend:list:u{uid}:pv{pv}:v{uv}`（约 5 分钟）。`invalidate_ranked_product_caches()` 在排序分变化后失效本地 / Redis 列表与搜索缓存并递增 `product:cache:version:v2`；后台每 300 秒刷新一次排序分。
- **管理员登录限流**：`tools/admin_login_limit.py` 在 15 分钟窗口内限制同一 IP 与同一账号各 10 次失败（Redis 键 `admin:login:fail:ip:{ip}`、`admin:login:fail:user:{sha256(小写用户名)[:32]}`）；超限返回 429 + `Retry-After`；登录成功清除计数；Redis 不可用时返回 503「登录服务暂时不可用，请稍后重试」。
- **聊天审核**：在写库前完成，原内容不落库、不写日志；无额外缓存结构。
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

> 客户端 IP：后端 `get_client_ip()` 只取 Uvicorn 受信代理解析后的 `request.client.host`；`main.py` 以 `proxy_headers=True`、`forwarded_allow_ips="127.0.0.1"` 启动 Uvicorn。请保持 Nginx 的 `proxy_set_header X-Forwarded-For $remote_addr;`（覆盖而不是追加客户端自带值），并让后端仅监听本机 / 仅允许本机代理访问。

> ⚠️ **学生认证图片上传需要额外调大请求体上限**：学生认证走 `location ^~ /api/`，当前继承全局 `client_max_body_size 2m`，而两张学生证照片各可达 5MB（合计约 10MB），可能被 Nginx 以 **413** 拒绝。请在 `front_end_Web/nginx.config` 的 `/api/` location 之前增加如下配置（与现有 `/api/products` 规则同风格），或把 `/api/` 的 `client_max_body_size` 调大：

```nginx
# ==================== 学生认证材料上传 ====================
location = /api/student-verifications {
    client_max_body_size 15m;

    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;

    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Host $host;

    proxy_connect_timeout 10s;
    proxy_read_timeout 120s;
    proxy_send_timeout 120s;
}
```

> 该配置需由部署者手工添加（仓库当前 `nginx.config` 尚未包含）；前端学生认证提交的超时为 60 秒，所以建议 `proxy_read_timeout` 不低于 60 秒。

> 部署时请把 `server_name`、`root`、SSL 证书路径和 `proxy_pass` 地址改成你的实际环境。

**发布步骤**：

1. `cd front_end_Web && npm run build`，将 `dist/` 部署到 Nginx `root` 指向的目录；
2. 启动后端（如用 `systemd` / `supervisor` 守护 `python main.py` 或 `uvicorn main:app --host 127.0.0.1 --port 8000`）；
3. 将 `front_end_Web/nginx.config` 引入 Nginx 站点配置，按需补充上文的 `/api/student-verifications` 请求体上限配置，然后 `nginx -t && nginx -s reload`；
4. 确认 MySQL、Redis 已启动，`back_end/keys.env` 已配置，且上一步的代理地址与后端监听地址一致；
5. 旧库请确认已执行 `student_verifications` 建表 DDL 与 `back_end/migrations/product_rank_score.sql`（或手工执行[旧库升级 DDL（商品排序分）](#旧库升级-ddl商品排序分)）；确认 `back_end/private_data/student_verifications/` 可写并已纳入备份；若需查看系统日志，确保后端运行用户在 `adm` 与 `systemd-journal` 组。

生产建议：启用 HTTPS（云厂商证书 / certbot）；不要把 `8000` 端口或 `--reload` 直接暴露到公网；为 MySQL / Redis 设置强密码、限制监听地址与防火墙。

---

## 安全说明

- **密码**：使用 `bcrypt` 加盐哈希存储，绝不存明文；注册 / 登录的哈希与校验通过 `tools/password_hash.py` 的 `password_hash_async` / `check_password_async` 在线程池执行（`asyncio.Semaphore(4)` 限制并发，避免阻塞事件循环）。用户名不存在时仍执行 dummy bcrypt（`DUMMY_HASH`），对齐登录耗时、降低账号枚举风险。
- **JWT**：访问令牌 + 刷新令牌双 Token；刷新令牌可在 Redis 中撤销（退出登录即失效）；前端 401 自动静默刷新。
- **客户端 IP 与可信代理**：`tools/client_ip.py::get_client_ip(request)` 只取 `request.client.host`（规范化 IPv4-mapped IPv6、去方括号 / scope），不再直接信任 `X-Forwarded-For` 等请求头；Uvicorn 以 `proxy_headers=True`、`forwarded_allow_ips="127.0.0.1"` 运行，生产环境应保证 Nginx 在本机且以 `proxy_set_header X-Forwarded-For $remote_addr;` 覆盖请求头，防止客户端伪造 IP 绕过按 IP 限流 / 归属地。
- **管理员登录保护**：`tools/admin_login_limit.py` 在 15 分钟窗口内限制同一 IP 与同一账号各 10 次失败（Redis 计数），超限返回 429（带 `Retry-After`），登录成功清除计数；用户名不存在的登录同样执行 dummy bcrypt 校验。相关说明见 [认证与设备信任](#认证与设备信任) 与[常见问题](#常见问题)。
- **设备信任**：设备指纹只上传哈希；未信任设备必须通过注册邮箱验证码；验证码 60 秒冷却、5 分钟有效、最多 5 次尝试；可随时移除信任设备。v2 默认使用随机设备 ID 的哈希，不再默认采集 Canvas / WebGL 等环境特征（仅 `localStorage` 不可用时回退）。
- **学生认证材料**：存放在 `back_end/private_data/student_verifications/`（Web 静态目录之外），只允许管理员通过鉴权接口读取；响应设置 `Cache-Control: private, no-store`；文件名随机且做 `basename` 校验防路径穿越；上传按文件头魔数校验 JPG / PNG / WEBP，单张 ≤ 5MB，两张必填，异常时清理已写入文件；审核记录保留审核人与时间，驳回原因长度 ≤ 500 字并做 HTML 转义后写入邮件。
- **聊天内容安全**：在写库前执行规则审核，命中后整条替换为等长 `*`，原内容不落库、不写日志；规则为启发式匹配，不保证 100% 召回或零误报。
- **反馈**：提交需登录，内容非空且 ≤ 1000 字，按 IP 限流 10 次 / 小时；管理端列表需管理员登录。
- **限流与验证码**：登录 / 注册 / 找回密码 / 发验证码 / 新设备验证码 / 学生认证提交 / 反馈等接口均按 IP 限流，并配合图形验证码防刷。
- **上传校验**：图片按文件头校验真实格式、限制大小与数量，防止伪造扩展名与路径穿越。
- **响应头**：统一的中间件补充 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy` 等安全响应头，并记录请求 ID 与耗时。
- **CORS**：通过 `CORS_ALLOWED_ORIGINS` 白名单控制允许来源。
- **日志访问**：仅超级管理员可查看日志；服务器日志只读取白名单路径，日志文件名做路径穿越校验。
- **敏感配置**：数据库、Redis、JWT、邮箱等密钥统一放在 `keys.env`，请勿提交到版本库。

---

## 常见问题

**Q：访问 `http://127.0.0.1:8000/` 返回 404？**
后端主要提供 API，根路径 404 属正常。请访问 `/docs` 查看接口文档。

**Q：前端页面白屏 / 刷新子路由 404？**
路由使用 history 模式，Nginx 需配置 `try_files $uri $uri/ /index.html`；开发时用 `npm run dev`。

**Q：登录响应 `code: 202`，`need_device_verify` 为 true？**
这说明当前设备指纹不在信任列表中。按返回的 `verify_ticket` 调用 `/api/auth/login/send-device-code`（邮箱填注册邮箱），再调用 `/api/auth/login/verify-device` 完成验证即可。前端「登录」页已内置该流程。

**Q：我明明验证过设备，为什么又被要求验证？**
v2 设备标识保存在浏览器 `localStorage` 的 `cm_device_id_v1` 中。清理站点数据、换浏览器、使用无痕窗口或换设备都会生成新的设备 ID，需要重新邮箱验证；这是预期行为。

**Q：设备验证码收不到？**
确认 `EMAIL_HOST / EMAIL_PORT / EMAIL_ADDRESS / EMAIL_AUTH_CODE` 配置正确、邮箱与账号一致，并注意 60 秒冷却与 IP 频率限制。

**Q：如何移除某台已信任设备？**
调用 `DELETE /api/users/me/devices/{device_id}`（设备 id 可从 `GET /api/users/me/devices` 获取），移除后该设备再次登录需要重新邮箱验证。

**Q：学生认证入口在哪里？怎么提交？**
在「我的」页面（个人中心）顶部，显示「认证：未认证 / 已认证」，点击「本校学生认证」按钮打开弹窗；填写姓名、学号、入学年月，上传学生证封面与第一页（JPG / PNG / WEBP，单张 ≤ 5MB）后提交。审核中按钮显示「审核中」，驳回后显示「重新提交认证」并展示驳回原因。

**Q：学生认证通过后能发布多少件商品？**
未认证用户最多发布 **10 件**，认证通过后最多 **100 件**（按 `products` 中该用户的商品总数计算，含待审核 / 下架 / 已售）；每小时最多发布 20 次、单商品最多 9 张图不变。认证通过后用户缓存会被清除，重新请求资料 / 登录接口即可看到 `isVerified = true`。

**Q：认证被驳回后能马上重新提交吗？**
可以。被驳回后状态为 `rejected`，可修改材料再次提交（弹窗会预填上次填写的信息）；`pending` 期间不能重复提交，已通过（`approved`）后不可再提交。

**Q：启动 / 调用学生认证接口报 `student_verifications` 表不存在？**
旧数据库升级不会自动创建该表，请执行 [数据库设计](#数据库设计) 中的「旧库升级 DDL（学生认证）」后重启后端。`feedbacks` 表会在启动时自动创建。

**Q：上传学生证照片返回 413 Request Entity Too Large？**
仓库默认 Nginx 全局 `client_max_body_size 2m`，仅 `/api/products` 放宽到 100m。请按 [部署](#部署) 的说明为学生认证接口增加 `client_max_body_size 15m;` 的 location，或调大 `/api/` 的限制后重载 Nginx。

**Q：聊天消息为什么整条变成了 `*`？**
消息命中了聊天内容安全审核规则（联系方式 / 站外引流）。命中的整条消息会被替换为等长 `*` 并返回 `is_masked`、`mask_category`、`message_type`，聊天页会显示安全提示；请通过平台内沟通与交易。规则位于 `back_end/tools/chat_moderation.py`，可按需调整。

**Q：如何查看用户反馈？**
管理员登录管理后台，左侧导航进入「反馈」标签页（`GET /api/admin/feedbacks`），可看到反馈内容、用户名、邮箱与提交时间。

**Q：超级管理员看不到系统日志 / 返回 403？**
系统日志读取失败时，把运行后端的用户加入 `adm` 与 `systemd-journal` 组（如 `usermod -aG adm,systemd-journal <后端运行用户>`），然后重启后端服务。日志查看会优先读文件，缺失时用 `journalctl` 兜底。

**Q：图片无法显示？**
检查 `/images` 是否正确代理到后端、图片文件是否存在于 `back_end/image_data/images/`、以及跨域设置。学生证照片不通过 `/images` 访问，只能由管理员通过认证图片接口查看。

**Q：登录后获取到的 IP 是 `127.0.0.1` / IP 属地显示「未知」？**
`tools/client_ip.py` 的 `get_client_ip()` 只使用 Uvicorn 按可信代理设置解析后的 `request.client.host`；`main.py` 中已设置 `proxy_headers=True`、`forwarded_allow_ips="127.0.0.1"`。请确认 Nginx 位于本机、反向代理设置了 `proxy_set_header X-Real-IP $remote_addr;` 与 `proxy_set_header X-Forwarded-For $remote_addr;` 并重启后端；仅公网 IPv4 可解析归属地，内网 / 127.0.0.1 / 非法 IP / IPv6 返回「未知」，请确认 `back_end/ip_data/ip2region_v4.xdb` 已随仓库部署。

**Q：商品列表 / 搜索按什么排序？`rank_score` 怎么算？**
默认按 `rank_score DESC, id DESC`（列表与搜索一致，搜索最多返回 50 条）。`rank_score = 已认证 +30 + 信用分 ×0.5 + 新鲜度 40 × 0.5^(创建秒数 / 604800)`，保留 4 位小数；详见[商品排序分与搜索推荐](#商品排序分与搜索推荐)。管理员审核通过、评价、举报扣分、学生认证通过后会重算该卖家；此外后台每 300 秒刷新一次新鲜度分。

**Q：启动报错 `Unknown column 'products.rank_score'` 或缺少排序索引？**
旧库未执行迁移。请执行 [`back_end/migrations/product_rank_score.sql`](back_end/migrations/product_rank_score.sql)（或 [旧库升级 DDL（商品排序分）](#旧库升级-ddl商品排序分)）后重启后端；新库由 `schema.sql` 自带该列与索引。

**Q：首页「猜你喜欢」为什么没有内容？**
需要登录且 Redis 中有搜索历史，同时存在在售、审核通过且不是本人发布的匹配商品。新搜索后推荐缓存键会随 `recommend:ver:*` 变化；若仍为空，请检查 Redis、`search:history:{user_id}` 与 `recommend:list:*`（TTL 约 5 分钟）。

**Q：搜索历史保存在哪里？怎么清空？**
保存在 Redis `search:history:{user_id}`（去重、最多 20 条、30 天过期）；首页有「清除搜索记录」按钮，调用 `DELETE /api/search/history`（需登录），同时递增推荐版本号。

**Q：管理员登录返回 429「登录失败次数过多」？**
15 分钟内同一 IP 或同一管理员账号累计 10 次失败会被暂时锁定，等待返回的 `Retry-After` 秒后重试即可；可检查 Redis 中的 `admin:login:fail:ip:{ip}` / `admin:login:fail:user:{...}`（确认安全后可删除对应键解除锁定）。

**Q：Redis 无法连接？**
`redis-cli ping` 应返回 `PONG`，再检查地址、端口、密码与防火墙。

**Q：管理端「数据概览」UV / PV / 在线为 0？**
统计依赖 Redis；确认 Redis 正常、`main.py` 中间件已生效，并注意只统计 `GET /api/*`（不含 `/api/admin`）。在线人数按 5 分钟窗口内有过鉴权请求的登录用户计算。

**Q：IP 属地 / 商品发布地为什么显示城市而不是省份？**
当前版本已升级为城市级：`ip2region_v4.xdb` 的 XDB 结果优先取城市，字段名 `ipProvince` / `publish_province` 仅作兼容保留。旧商品发布地在启动时会自动迁移为城市并回填。缓存键为 `ip:region:full:v1:{ip}`（旧 `ip:region:v3:*` 已停用）。

**Q：启动时报错「数据库缺少 products.publish_province 列」？**
从旧版本升级且缺少该列时，请手工执行：

```sql
ALTER TABLE products ADD COLUMN publish_province VARCHAR(50) NULL AFTER campus;
```

再重启后端。

---

## 路线图

- [ ] 接口自动化测试（注册 / 登录 / 新设备验证 / 发布 / 下单 / 取消 / 聊天 / 举报 / 学生认证 / 反馈）
- [ ] IP 地址库定期更新与归属地维度的统计扩展
- [ ] 缓存穿透 / 击穿 / 雪崩的系统化防护与本地多级缓存
- [ ] 图片缩略图、压缩与 WebP 转换、CDN 加速
- [ ] 商品搜索进阶：价格区间、分类内排序切换、热门搜索榜与搜索联想
- [ ] 推荐算法迭代：协同过滤、曝光去重与推荐效果评估
- [ ] 监控告警与可观测性（日志聚合、指标看板）
- [ ] 聊天审核词库可配置化、误报反馈与规则单元测试
- [ ] 学生认证审核记录导出与更细粒度的审核统计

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
