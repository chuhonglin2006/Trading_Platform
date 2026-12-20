-- 校园二手交易平台 建表脚本
-- 后端启动时发现数据库里一张业务表都没有，才会自动执行本文件。
-- 注意：
--   1. 本文件不指定库名，表会建在连接所用的库（keys.env 里的 DATABASE_NAME），库需要提前创建好。
--   2. 每张表都显式指定 utf8mb4，不依赖服务器默认字符集（MySQL 5.7 默认不是 utf8mb4）。
--   3. 后端按分号拆分语句，所以注释和字符串里不要出现英文分号。

create table admins
(
    id            bigint unsigned auto_increment
        primary key,
    username      varchar(50)                                             not null,
    password_hash varchar(255)                                            not null,
    role          enum ('super_admin', 'admin') default 'admin'           not null,
    status        enum ('normal', 'banned')     default 'normal'          not null,
    last_login_ip varchar(45)                                             null,
    last_login_at datetime                                                null,
    created_at    datetime                      default CURRENT_TIMESTAMP not null,
    updated_at    datetime                      default CURRENT_TIMESTAMP not null on update CURRENT_TIMESTAMP,
    constraint uk_admin_username
        unique (username)
)
    charset = utf8mb4;

create table announcements
(
    id         bigint unsigned auto_increment comment '公告ID'
        primary key,
    title      varchar(100)                       not null comment '公告标题',
    content    text                               not null comment '公告正文',
    created_at datetime default CURRENT_TIMESTAMP not null comment '发布时间',
    updated_at datetime default CURRENT_TIMESTAMP not null on update CURRENT_TIMESTAMP comment '更新时间'
)
    comment '平台公告表' charset = utf8mb4;

create index idx_created_at
    on announcements (created_at);

create table categories
(
    id         bigint unsigned auto_increment
        primary key,
    `key`      varchar(30)                        not null comment '分类标识，对应前端 category 字段',
    name       varchar(50)                        not null comment '分类名称',
    sort_order int      default 0                 not null,
    created_at datetime default CURRENT_TIMESTAMP not null,
    constraint `key`
        unique (`key`)
)
    comment '商品分类表' charset = utf8mb4;

create table users
(
    id                      bigint unsigned auto_increment
        primary key,
    username                varchar(50)                                         not null comment '用户名，唯一，不可重复',
    email                   varchar(100)                                        not null comment '邮箱',
    password_hash           varchar(255)                                        not null comment '密码哈希',
    student_id              varchar(30)                                         not null comment '学号，注册必填',
    campus                  varchar(50)                                         null comment '所属校区',
    status                  enum ('normal', 'banned') default 'normal'          not null comment '账号状态：正常/封禁',
    banned_until            datetime                                            null comment '封禁截止时间，NULL表示永久封禁',
    credit_score            decimal(7, 1)             default 100.0             not null comment '信用分，默认100，保留一位小数',
    register_ip             varchar(45)                                         null comment '注册IP',
    last_login_ip           varchar(45)                                         null comment '最近登录IP',
    created_at              datetime                  default CURRENT_TIMESTAMP not null,
    updated_at              datetime                  default CURRENT_TIMESTAMP not null on update CURRENT_TIMESTAMP,
    last_login_at           datetime                                            null,
    avatar_url              varchar(255)                                        null comment '头像地址',
    last_device_fingerprint varchar(128)                                        null comment '最近一次信任的设备指纹',
    constraint email
        unique (email),
    constraint username
        unique (username)
)
    comment '用户表' charset = utf8mb4;

create table user_devices
(
    id           bigint unsigned auto_increment
        primary key,
    user_id      bigint unsigned                       not null,
    fingerprint  varchar(128)                          not null comment '设备指纹哈希',
    device_name  varchar(100)                          null comment '设备名称',
    user_agent   varchar(255)                          null,
    last_ip      varchar(45)                           null,
    trusted      tinyint(1) default 1                  not null,
    created_at   datetime   default CURRENT_TIMESTAMP  not null,
    last_seen_at datetime   default CURRENT_TIMESTAMP  not null,
    constraint uk_user_device_fingerprint
        unique (user_id, fingerprint),
    constraint fk_user_devices_user
        foreign key (user_id) references users (id)
            on delete cascade
)
    comment '用户信任设备表' charset = utf8mb4;

create index idx_user_devices_fingerprint
    on user_devices (fingerprint);

create table campuses
(
    id         bigint unsigned auto_increment
        primary key,
    name       varchar(50)                          not null comment '校区名称',
    is_active  tinyint(1) default 1                 not null comment '是否启用',
    sort_order int        default 0                 not null comment '排序值，越小越靠前',
    created_at datetime   default CURRENT_TIMESTAMP not null,
    updated_at datetime   default CURRENT_TIMESTAMP not null on update CURRENT_TIMESTAMP,
    constraint uk_campuses_name
        unique (name)
)
    comment '校区表' charset = utf8mb4;

insert into campuses (name, sort_order, is_active)
values ('关山校区', 1, 1),
       ('鲁巷校区', 2, 1);

create table products
(
    id               bigint unsigned auto_increment
        primary key,
    seller_id        bigint unsigned                                                not null,
    category_id      bigint unsigned                                                not null,
    name             varchar(100)                                                   not null,
    price            decimal(10, 2)                                                 not null,
    original_price   decimal(10, 2)                                                 null,
    description      text                                                           null,
    status           enum ('on_sale', 'off_sale', 'sold') default 'on_sale'         not null,
    view_count       int unsigned                         default '0'               not null,
    rank_score       decimal(10, 4)                       default 0.0000            not null comment '综合排序分：认证加成 + 信用分加成 + 新鲜度分',
    campus           varchar(50)                                                    null,
    publish_province varchar(50)                                                    null,
    created_at       datetime                             default CURRENT_TIMESTAMP not null,
    updated_at       datetime                             default CURRENT_TIMESTAMP not null on update CURRENT_TIMESTAMP,
    sold_at          datetime                                                       null comment '标记为已售出的时间，用于销售统计',
    review_status    varchar(20)                          default 'pending'         not null comment '审核状态：pending待审核，approved通过，rejected拒绝',
    review_reason    varchar(500)                                                   null comment '审核原因',
    reviewed_at      datetime                                                       null comment '审核时间',
    reviewed_by      bigint unsigned                                                null comment '审核人用户ID',
    constraint fk_products_category
        foreign key (category_id) references categories (id),
    constraint fk_products_seller
        foreign key (seller_id) references users (id)
)
    comment '商品表' charset = utf8mb4;

create table favorites
(
    id         bigint unsigned auto_increment
        primary key,
    user_id    bigint unsigned                    not null,
    product_id bigint unsigned                    not null,
    created_at datetime default CURRENT_TIMESTAMP not null,
    constraint uk_user_product
        unique (user_id, product_id),
    constraint fk_favorites_product
        foreign key (product_id) references products (id),
    constraint fk_favorites_user
        foreign key (user_id) references users (id)
)
    comment '商品收藏表' charset = utf8mb4;

create index idx_product_id
    on favorites (product_id);

create table orders
(
    id                       bigint unsigned auto_increment
        primary key,
    order_no                 varchar(32)                                                                      not null,
    buyer_id                 bigint unsigned                                                                  not null,
    seller_id                bigint unsigned                                                                  not null,
    product_id               bigint unsigned                                                                  not null,
    price                    decimal(10, 2)                                                                   not null,
    status                   enum ('pending', 'received', 'completed', 'cancelled') default 'pending'         not null,
    meeting_location         varchar(100)                                                                     null,
    meeting_time             datetime                                                                         null,
    created_at               datetime                                               default CURRENT_TIMESTAMP not null,
    completed_at             datetime                                                                         null,
    cancelled_at             datetime                                                                         null,
    cancelled_by             bigint unsigned                                                                  null comment '手动取消操作人ID，系统自动取消为空',
    received_at              datetime                                                                         null comment '买家确认收货时间',
    auto_receive_at          datetime                                                                         null comment '自动确认收货截止时间',
    buyer_meeting_confirmed  tinyint(1)                                             default 0                 not null,
    seller_meeting_confirmed tinyint(1)                                             default 0                 not null,
    constraint order_no
        unique (order_no),
    constraint fk_orders_buyer
        foreign key (buyer_id) references users (id),
    constraint fk_orders_cancelled_by
        foreign key (cancelled_by) references users (id),
    constraint fk_orders_product
        foreign key (product_id) references products (id),
    constraint fk_orders_seller
        foreign key (seller_id) references users (id)
)
    comment '订单表' charset = utf8mb4;

create table chat_conversations
(
    id         bigint unsigned auto_increment
        primary key,
    order_id   bigint unsigned                    not null,
    buyer_id   bigint unsigned                    not null,
    seller_id  bigint unsigned                    not null,
    created_at datetime default CURRENT_TIMESTAMP not null,
    updated_at datetime default CURRENT_TIMESTAMP not null on update CURRENT_TIMESTAMP,
    constraint uk_chat_order
        unique (order_id),
    constraint fk_chat_conversation_buyer
        foreign key (buyer_id) references users (id),
    constraint fk_chat_conversation_order
        foreign key (order_id) references orders (id),
    constraint fk_chat_conversation_seller
        foreign key (seller_id) references users (id)
)
    charset = utf8mb4;

create table chat_messages
(
    id              bigint unsigned auto_increment
        primary key,
    conversation_id bigint unsigned                       not null,
    sender_id       bigint unsigned                       not null,
    content         text                                  not null,
    message_type    varchar(20) default 'text'            not null,
    is_read         tinyint(1)  default 0                 not null,
    created_at      datetime    default CURRENT_TIMESTAMP not null,
    constraint fk_chat_message_conversation
        foreign key (conversation_id) references chat_conversations (id),
    constraint fk_chat_message_sender
        foreign key (sender_id) references users (id)
)
    charset = utf8mb4;

create index idx_chat_messages_conversation_created
    on chat_messages (conversation_id, created_at);

create index idx_chat_messages_sender
    on chat_messages (sender_id);

create index idx_buyer_id
    on orders (buyer_id);

create index ix_orders_buyer_created
    on orders (buyer_id, created_at, id);

create index ix_orders_cancelled_by_time
    on orders (cancelled_by, cancelled_at);

create index idx_product_id
    on orders (product_id);

create index idx_seller_id
    on orders (seller_id);

create index ix_orders_seller_created
    on orders (seller_id, created_at, id);

create index idx_status
    on orders (status);

create index ix_orders_status_created
    on orders (status, created_at);

create index ix_orders_auto_complete
    on orders (status, received_at);

create index ix_orders_auto_receive
    on orders (status, auto_receive_at);

create table product_images
(
    id            bigint unsigned auto_increment
        primary key,
    product_id    bigint unsigned                    not null,
    image_url     varchar(500)                       not null comment '商品图片访问地址',
    thumbnail_url varchar(500)                       null comment '缩略图访问地址（旧图片为空，回退使用原图）',
    sort_order    int      default 0                 not null comment '图片排序，0为主图',
    created_at    datetime default CURRENT_TIMESTAMP not null,
    constraint fk_product_images_product
        foreign key (product_id) references products (id)
            on delete cascade
)
    comment '商品图片表' charset = utf8mb4;

create index idx_product_images_product_id
    on product_images (product_id);

create index idx_product_images_sort_order
    on product_images (sort_order);

create index idx_campus
    on products (campus);

create index idx_category_id
    on products (category_id);

create index idx_seller_id
    on products (seller_id);

create index idx_sold_at
    on products (sold_at);

create index idx_status
    on products (status);

create index ix_products_list
    on products (status, review_status, created_at, id);

create index ix_products_ranked_list
    on products (status, review_status, rank_score, id);

create index ix_products_seller_created
    on products (seller_id, created_at);

create table reports
(
    id           bigint unsigned auto_increment
        primary key,
    reporter_id  bigint unsigned                                                    not null comment '举报人ID',
    target_type  enum ('user', 'product')                 default 'user'            not null comment '举报目标类型',
    target_id    bigint unsigned                                                    not null comment '被举报的用户ID或商品ID',
    reason       varchar(500)                                                       not null comment '举报原因',
    status       enum ('pending', 'resolved', 'rejected') default 'pending'         not null comment '处理状态',
    handle_type  enum ('deduct_score', 'ban')                                       null,
    punish_score int                                                                null,
    ban_days     int                                                                null,
    handle_note  varchar(500)                                                       null,
    created_at   datetime                                 default CURRENT_TIMESTAMP not null,
    constraint fk_reports_reporter
        foreign key (reporter_id) references users (id)
)
    comment '举报表' charset = utf8mb4;

create index idx_reporter
    on reports (reporter_id);

create index idx_status
    on reports (status);

create index idx_target
    on reports (target_type, target_id);

create table feedbacks
(
    id         bigint unsigned auto_increment
        primary key,
    user_id    bigint unsigned                    not null comment '反馈人用户ID',
    content    varchar(1000)                      not null comment '反馈内容',
    created_at datetime default CURRENT_TIMESTAMP not null comment '反馈提交时间',
    constraint fk_feedbacks_user
        foreign key (user_id) references users (id)
)
    comment '用户反馈表' charset = utf8mb4;

create index idx_feedbacks_user_id
    on feedbacks (user_id);

create index idx_feedbacks_created_at
    on feedbacks (created_at);

create index idx_campus
    on users (campus);

create index idx_status
    on users (status);

create table reviews
(
    id            bigint unsigned auto_increment
        primary key,
    order_id      bigint unsigned                    not null comment '订单ID，一个订单只能评价一次',
    buyer_id      bigint unsigned                    not null comment '评价人（买家）ID',
    seller_id     bigint unsigned                    not null comment '被评价人（卖家）ID',
    rating        tinyint                            not null comment '星级 1~5',
    comment       varchar(200)                       null comment '评价留言',
    credit_change decimal(4, 1)                      default 0.0 not null comment '这条评价实际给卖家加减的信用分',
    created_at    datetime default CURRENT_TIMESTAMP not null,
    constraint uk_reviews_order
        unique (order_id),
    constraint chk_reviews_rating
        check (rating between 1 and 5),
    constraint fk_reviews_order
        foreign key (order_id) references orders (id),
    constraint fk_reviews_buyer
        foreign key (buyer_id) references users (id),
    constraint fk_reviews_seller
        foreign key (seller_id) references users (id)
)
    comment '订单评价表' charset = utf8mb4;

create index ix_reviews_seller_created
    on reviews (seller_id, created_at);

create table student_verifications
(
    id               bigint unsigned auto_increment
        primary key,
    user_id          bigint unsigned                           not null comment '申请用户ID',
    name             varchar(50)                               not null comment '学生证上的姓名',
    student_id       varchar(30)                               not null comment '申请时填写的学号',
    enrollment_month char(7)                                   not null comment '入学年月，格式 YYYY-MM',
    cover_image      varchar(255)                              not null comment '学生证封面图片的随机文件名',
    first_page_image varchar(255)                              not null comment '学生证第一页整页图片的随机文件名',
    status           enum ('pending', 'approved', 'rejected') default 'pending' not null comment '审核状态',
    reject_reason    varchar(500)                              null comment '驳回原因',
    created_at       datetime default CURRENT_TIMESTAMP        not null comment '提交时间',
    reviewed_at      datetime                                  null comment '审核时间',
    reviewed_by      bigint unsigned                           null comment '审核管理员ID',
    constraint fk_student_verifications_user
        foreign key (user_id) references users (id),
    constraint fk_student_verifications_reviewer
        foreign key (reviewed_by) references admins (id)
)
    comment '本校学生认证申请表' charset = utf8mb4;

create index idx_student_verifications_user_created
    on student_verifications (user_id, created_at);

create index idx_student_verifications_status_created
    on student_verifications (status, created_at);