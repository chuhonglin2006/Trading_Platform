(() => {
    'use strict';

    // CSP 不允许内联事件处理器：图片加载失败时统一用 data-fallback 文案回退。
    document.addEventListener('error', (event) => {
        const target = event.target;

        if (!(target instanceof HTMLImageElement)) return;

        const fallback = target.getAttribute('data-fallback');
        if (fallback === null) return;

        target.style.display = 'none';
        if (target.parentElement) {
            target.parentElement.textContent = fallback;
        }
    }, true);

    const API = {
        me: '/api/admin/me',
        overview: '/api/admin/overview',
        system: '/api/admin/system',
        logs: '/api/admin/logs',
        logContent: '/api/admin/logs/content',
        admins: '/api/admin/accounts',
        users: '/api/admin/users',
        products: '/api/admin/products',
        orders: '/api/admin/orders',
        reports: '/api/admin/reports',
        feedbacks: '/api/admin/feedbacks',
        studentVerifications: '/api/admin/student-verifications',
        announcements: '/api/admin/announcements',
        campuses: '/api/admin/campuses'
    };

    const MODULES = {
        overview: { title: '数据概览', icon: '▦' },
        users: { title: '用户管理', icon: '♙' },
        products: { title: '商品审核', icon: '▣' },
        verifications: { title: '学生认证', icon: '✓' },
        orders: { title: '订单管理', icon: '▤' },
        reports: { title: '举报管理', icon: '⚑' },
        feedbacks: { title: '反馈', icon: '✉' },
        announcements: { title: '公告管理', icon: '◈' },
        campuses: { title: '校区管理', icon: '⌂' },
        system: { title: '服务器状态', icon: '◉' },
        logs: { title: '日志查看', icon: '▤' },
        admins: { title: '管理员管理', icon: '♛' }
    };

    const state = {
        admin: null,
        view: 'overview',
        page: 1,
        pageSize: 20,
        total: 0,
        keyword: '',
        status: '',
        rows: [],
        loading: false,
        requestId: 0
    };

    const $ = selector => document.querySelector(selector);
    const $$ = selector => [...document.querySelectorAll(selector)];

    /* ==================== 通用工具 ==================== */

    function escapeHTML(value) {
        return String(value ?? '')
            .replaceAll('&', '&amp;')
            .replaceAll('<', '&lt;')
            .replaceAll('>', '&gt;')
            .replaceAll('"', '&quot;')
            .replaceAll("'", '&#39;');
    }

    function formatDate(value) {
        if (!value) return '—';

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return escapeHTML(value);
        }

        return date.toLocaleString('zh-CN', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit'
        });
    }

    function formatMoney(value) {
        const number = Number(value);

        return Number.isFinite(number)
            ? `¥${number.toFixed(2)}`
            : '—';
    }

    function showMessage(message, type = 'success') {
        let container = $('#admin-toast-container');

        if (!container) {
            container = document.createElement('div');
            container.id = 'admin-toast-container';
            document.body.appendChild(container);
        }

        const toast = document.createElement('div');
        toast.className = `admin-toast ${type}`;
        toast.textContent = message;

        container.appendChild(toast);

        setTimeout(() => {
            toast.remove();
        }, 3500);
    }

    function statusBadge(value) {
        const labels = {
            normal: '正常',
            banned: '已封禁',
            pending: '待审核',
            approved: '已通过',
            rejected: '已拒绝',
            on_sale: '出售中',
            off_sale: '已下架',
            sold: '已售出',
            completed: '已完成',
            cancelled: '已取消',
            paid: '已支付',
            unpaid: '待支付',
            resolved: '已处理',
            dismissed: '已驳回',
            super_admin: '超级管理员',
            admin: '普通管理员'
        };

        const safeValue = String(value ?? 'unknown');

        return `
            <span class="dash-badge"
                  data-status="${escapeHTML(safeValue)}">
                ${escapeHTML(labels[safeValue] ?? safeValue)}
            </span>
        `;
    }

    function buildQuery(params = {}) {
        const search = new URLSearchParams();

        Object.entries(params).forEach(([key, value]) => {
            if (
                value !== null &&
                value !== undefined &&
                value !== ''
            ) {
                search.set(key, String(value));
            }
        });

        const query = search.toString();

        return query ? `?${query}` : '';
    }

    function getToken() {
        return sessionStorage.getItem('admin_token');
    }

    function logout() {
        sessionStorage.removeItem('admin_token');
        sessionStorage.removeItem('admin_profile');

        window.location.replace('/admin/login.html');
    }

    async function request(url, options = {}) {
        const token = getToken();

        if (!token) {
            logout();
            throw new Error('请先登录');
        }

        const headers = {
            Authorization: `Bearer ${token}`,
            ...options.headers
        };

        if (
            options.body !== undefined &&
            !(options.body instanceof FormData)
        ) {
            headers['Content-Type'] = 'application/json';
        }

        let response;

        try {
            response = await fetch(url, {
                ...options,
                headers
            });
        } catch {
            throw new Error('网络连接失败，请检查服务器');
        }

        if (response.status === 401) {
            logout();
            throw new Error('登录已过期');
        }

        let result;

        try {
            result = await response.json();
        } catch {
            throw new Error(`服务器返回异常：HTTP ${response.status}`);
        }

        if (!response.ok || (result.code && result.code !== 200)) {
            const detail = result.detail;
            const message =
                result.message ||
                (typeof detail === 'string' ? detail : null) ||
                `请求失败：HTTP ${response.status}`;

            throw new Error(message);
        }

        return result;
    }

    const get = url => request(url);

    const post = (url, data) => request(url, {
        method: 'POST',
        body: JSON.stringify(data)
    });

    const patch = (url, data) => request(url, {
        method: 'PATCH',
        body: JSON.stringify(data)
    });

    const del = url => request(url, {
        method: 'DELETE'
    });

    // 通过管理员鉴权接口读取私有图片，返回图片 Blob（调用方用 URL.createObjectURL 生成临时地址）
    async function fetchAdminImage(url) {
        const token = getToken();

        if (!token) {
            logout();
            throw new Error('请先登录');
        }

        let response;

        try {
            response = await fetch(url, {
                headers: {
                    Authorization: `Bearer ${token}`
                },
                cache: 'no-store'
            });
        } catch {
            throw new Error('网络连接失败，请检查服务器');
        }

        if (response.status === 401) {
            logout();
            throw new Error('登录已过期');
        }

        if (!response.ok) {
            let message = `图片加载失败：HTTP ${response.status}`;

            try {
                const result = await response.json();
                const detail = result?.detail;

                if (typeof detail === 'string' && detail) {
                    message = detail;
                } else if (typeof result?.message === 'string' && result.message) {
                    message = result.message;
                }
            } catch {
                // 非 JSON 错误响应，保留默认提示
            }

            throw new Error(message);
        }

        return response.blob();
    }

    /* ==================== 图片处理 ==================== */

    /**
     * 商品图片支持：
     * 1. https://example.com/xxx.jpg
     * 2. /uploads/xxx.jpg
     * 3. uploads/xxx.jpg
     *
     * 相对图片路径使用当前后台同源地址；
     * 主服务会挂载 /images，生产环境也可由 Nginx 代理到图片服务。
     */
    function productImageUrl(image) {
        let url = '';

        if (typeof image === 'string') {
            url = image;
        } else if (image && typeof image === 'object') {
            url =
                image.url ||
                image.image_url ||
                image.imageUrl ||
                image.path ||
                '';
        }

        if (!url) return '';

        url = String(url).trim();

        // 禁止 javascript: 等不安全协议
        if (/^https?:\/\//i.test(url)) {
            return url;
        }

        if (url.startsWith('//')) {
            return `${window.location.protocol}${url}`;
        }

        if (/^[a-z][a-z\d+.-]*:/i.test(url)) {
            return '';
        }

        try {
            return new URL(
                url.startsWith('/') ? url : `/${url}`,
                window.location.origin
            ).href;
        } catch {
            return '';
        }
    }

    function getProductImages(product) {
        const images = product.images;

        if (!Array.isArray(images)) {
            return [];
        }

        return images
            .map(productImageUrl)
            .filter(Boolean);
    }

    // 用户头像缩略图：没有头像时显示“无”，加载失败也不影响表格其它内容
    function userAvatarImage(avatarUrl, size = 36) {
        const url = productImageUrl(avatarUrl);
        const wrapperStyle = [
            'display:inline-flex',
            `width:${size}px`,
            `height:${size}px`,
            'align-items:center',
            'justify-content:center',
            'border-radius:8px',
            'border:1px solid #e5e7eb',
            'overflow:hidden',
            'background:#f3f4f6',
            'vertical-align:middle'
        ].join(';');

        if (!url) {
            return `<span style="${wrapperStyle};color:#9ca3af;font-size:12px;">无</span>`;
        }

        return `<span style="${wrapperStyle}"><img src="${escapeHTML(url)}" alt="用户头像" loading="lazy" style="width:100%;height:100%;object-fit:cover;" data-fallback="无"></span>`;
    }

    function productThumbnail(product) {
        const image = getProductImages(product)[0];

        if (!image) {
            return `
                <div class="product-no-image">
                    暂无图片
                </div>
            `;
        }

        return `
            <button
                type="button"
                class="product-image-button"
                data-action="product-detail"
                data-id="${escapeHTML(product.id)}"
                title="查看商品全部图片"
            >
                <img
                    src="${escapeHTML(image)}"
                    class="product-thumbnail"
                    alt="商品主图"
                    loading="lazy"
                    data-fallback="图片加载失败"
                >
            </button>
        `;
    }

    /* ==================== 弹窗 ==================== */

    let modalCleanup = null;

    function closeModal() {
        const cleanup = modalCleanup;
        modalCleanup = null;

        if (typeof cleanup === 'function') {
            try {
                cleanup();
            } catch {
                // 清理失败不影响弹窗关闭
            }
        }

        $('#admin-modal-mask')?.remove();
    }

    function openModal({
        title,
        content,
        confirmText = '',
        onConfirm = null,
        width = '680px',
        onClose = null
    }) {
        closeModal();
        modalCleanup = typeof onClose === 'function' ? onClose : null;

        const mask = document.createElement('div');

        mask.id = 'admin-modal-mask';
        mask.className = 'admin-modal-mask';

        mask.innerHTML = `
            <div class="admin-modal"
                 style="max-width:${escapeHTML(width)}">
                <div class="admin-modal-header">
                    <h3>${escapeHTML(title)}</h3>
                    <button
                        type="button"
                        class="admin-modal-close"
                        aria-label="关闭"
                    >×</button>
                </div>

                <div class="admin-modal-body">
                    ${content}
                </div>

                <div class="admin-modal-footer">
                    <button
                        type="button"
                        class="dash-btn secondary"
                        data-modal-close
                    >关闭</button>

                    ${onConfirm
                ? `
                                <button
                                    type="button"
                                    class="dash-btn primary"
                                    id="admin-modal-confirm"
                                >
                                    ${escapeHTML(confirmText || '确定')}
                                </button>
                            `
                : ''
            }
                </div>
            </div>
        `;

        document.body.appendChild(mask);

        mask.querySelector('.admin-modal-close')
            .addEventListener('click', closeModal);

        mask.querySelector('[data-modal-close]')
            .addEventListener('click', closeModal);

        mask.addEventListener('click', event => {
            if (event.target === mask) {
                closeModal();
            }
        });

        if (onConfirm) {
            const button = mask.querySelector('#admin-modal-confirm');

            button.addEventListener('click', async () => {
                if (button.disabled) return;

                button.disabled = true;
                button.textContent = '处理中...';

                try {
                    const shouldClose = await onConfirm(mask);

                    if (shouldClose !== false) {
                        closeModal();
                    }
                } catch (error) {
                    showMessage(error.message, 'error');
                } finally {
                    if (button.isConnected) {
                        button.disabled = false;
                        button.textContent = confirmText || '确定';
                    }
                }
            });
        }

        return mask;
    }

    function detailRows(data) {
        return `
            <dl class="admin-detail-list">
                ${Object.entries(data).map(([key, value]) => `
                        <dt>${escapeHTML(key)}</dt>
                        <dd>${escapeHTML(value ?? '—')}</dd>
                    `).join('')
            }
            </dl>
        `;
    }

    /* ==================== 商品详情和图片预览 ==================== */

    function showProductDetail(product) {
        const images = getProductImages(product);

        const gallery = images.length
            ? `
                <div class="product-detail-gallery">
                    ${images.map((url, index) => `
                            <button
                                type="button"
                                class="product-gallery-item"
                                data-preview-index="${index}"
                                title="点击放大图片"
                            >
                                <img
                                    src="${escapeHTML(url)}"
                                    alt="商品图片 ${index + 1}"
                                    loading="lazy"
                                >
                            </button>
                        `).join('')
            }
                </div>
            `
            : `
                <div class="product-empty-gallery">
                    该商品暂无图片
                </div>
            `;

        const mask = openModal({
            title: `商品详情 #${product.id}`,
            width: '900px',
            content: `
                <h4 class="product-section-title">
                    商品图片（${images.length}）
                </h4>

                ${gallery}

                <h4 class="product-section-title">
                    商品信息
                </h4>

                ${detailRows({
                商品ID: product.id,
                商品名称: product.name ?? product.product_name,
                商品价格: formatMoney(product.price),
                原价: product.original_price == null
                    ? '—'
                    : formatMoney(product.original_price),
                卖家: product.seller?.username ??
                    product.seller_username,
                商品分类: product.category?.name,
                所属校区: product.campus,
                商品描述: product.description,
                商品状态: product.status,
                审核状态: product.review_status,
                发布时间: formatDate(product.created_at)
            })}
            `
        });

        mask.querySelectorAll('[data-preview-index]')
            .forEach(button => {
                button.addEventListener('click', () => {
                    const index = Number(button.dataset.previewIndex);

                    showImagePreview(images, index);
                });
            });
    }

    function showImagePreview(images, startIndex = 0) {
        if (!images.length) return;

        let index = startIndex;

        const preview = document.createElement('div');
        preview.className = 'product-image-preview';

        preview.innerHTML = `
            <button
                type="button"
                class="preview-close"
                aria-label="关闭图片预览"
            >×</button>

            <button
                type="button"
                class="preview-arrow"
                data-direction="-1"
                aria-label="上一张"
            >‹</button>

            <div class="preview-main">
                <img alt="商品大图">
                <div class="preview-counter"></div>
                <a
                    class="preview-original"
                    target="_blank"
                    rel="noopener noreferrer"
                >在新窗口打开原图</a>
            </div>

            <button
                type="button"
                class="preview-arrow"
                data-direction="1"
                aria-label="下一张"
            >›</button>
        `;

        function update() {
            const url = images[index];

            preview.querySelector('img').src = url;

            preview.querySelector('.preview-counter').textContent =
                `${index + 1} / ${images.length}`;

            preview.querySelector('.preview-original').href = url;

            preview.querySelectorAll('[data-direction]')
                .forEach(button => {
                    button.hidden = images.length <= 1;
                });
        }

        function close() {
            document.removeEventListener('keydown', onKeydown);
            preview.remove();
        }

        function onKeydown(event) {
            if (event.key === 'Escape') close();

            if (event.key === 'ArrowLeft') {
                index = (index - 1 + images.length) % images.length;
                update();
            }

            if (event.key === 'ArrowRight') {
                index = (index + 1) % images.length;
                update();
            }
        }

        preview.querySelector('.preview-close')
            .addEventListener('click', close);

        preview.querySelectorAll('[data-direction]')
            .forEach(button => {
                button.addEventListener('click', () => {
                    index = (
                        index +
                        Number(button.dataset.direction) +
                        images.length
                    ) % images.length;

                    update();
                });
            });

        preview.addEventListener('click', event => {
            if (event.target === preview) close();
        });

        document.addEventListener('keydown', onKeydown);
        document.body.appendChild(preview);

        update();
    }

    /* ==================== 表格 ==================== */

    function renderTable(columns, rows, actions = null) {
        if (!rows.length) {
            return `
                <div class="dash-empty">
                    暂无符合条件的数据
                </div>
            `;
        }

        return `
            <div class="dash-table-wrap">
                <table class="dash-table">
                    <thead>
                        <tr>
                            ${columns.map(column => `
                                    <th>${escapeHTML(column.title)}</th>
                                `).join('')
            }
                            ${actions ? '<th>操作</th>' : ''}
                        </tr>
                    </thead>

                    <tbody>
                        ${rows.map(row => `
                                <tr>
                                    ${columns.map(column => `
                                            <td>
                                                ${column.render
                    ? column.render(row)
                    : escapeHTML(
                        row[column.key] ?? '—'
                    )
                }
                                            </td>
                                        `).join('')
                }

                                    ${actions
                    ? `
                                                <td>
                                                    <div class="dash-actions">
                                                        ${actions(row)}
                                                    </div>
                                                </td>
                                            `
                    : ''
                }
                                </tr>
                            `).join('')
            }
                    </tbody>
                </table>
            </div>
        `;
    }

    function actionButton(label, action, id, variant = '') {
        return `
            <button
                type="button"
                class="dash-btn small ${escapeHTML(variant)}"
                data-action="${escapeHTML(action)}"
                data-id="${escapeHTML(id)}"
            >
                ${escapeHTML(label)}
            </button>
        `;
    }

    function renderPagination() {
        const totalPages = Math.max(
            1,
            Math.ceil(state.total / state.pageSize)
        );

        return `
            <div class="dash-pagination">
                <span>
                    共 ${state.total} 条，
                    第 ${state.page} / ${totalPages} 页
                </span>

                <div>
                    <button
                        type="button"
                        class="dash-btn secondary"
                        data-page="${state.page - 1}"
                        ${state.page <= 1 ? 'disabled' : ''}
                    >上一页</button>

                    <button
                        type="button"
                        class="dash-btn secondary"
                        data-page="${state.page + 1}"
                        ${state.page >= totalPages ? 'disabled' : ''}
                    >下一页</button>
                </div>
            </div>
        `;
    }

    function normalizeList(data, key) {
        if (Array.isArray(data)) {
            return {
                rows: data,
                total: data.length
            };
        }

        const rows =
            data?.[key] ??
            data?.items ??
            data?.list ??
            [];

        return {
            rows: Array.isArray(rows) ? rows : [],
            total: Number(data?.total ?? rows.length ?? 0)
        };
    }

    /* ==================== 页面框架 ==================== */

    function renderModuleShell({
        title,
        placeholder = '输入关键词搜索',
        filters = [],
        createLabel = ''
    }) {
        const container = $('#dashboard-content');

        if (!container) return;

        container.innerHTML = `
            <div class="dash-panel">
                <div class="dash-panel-header">
                    <h3>${escapeHTML(title)}</h3>
                </div>

                <div class="dash-toolbar">
                    <input
                        type="search"
                        id="dash-keyword"
                        class="dash-input"
                        placeholder="${escapeHTML(placeholder)}"
                        value="${escapeHTML(state.keyword)}"
                    >

                    ${filters.length
                ? `
                                <select
                                    id="dash-status"
                                    class="dash-select"
                                >
                                    ${filters.map(item => `
                                            <option
                                                value="${escapeHTML(item.value)}"
                                                ${state.status === item.value
                        ? 'selected'
                        : ''
                    }
                                            >
                                                ${escapeHTML(item.label)}
                                            </option>
                                        `).join('')
                }
                                </select>
                            `
                : ''
            }

                    <button
                        type="button"
                        class="dash-btn primary"
                        id="dash-search"
                    >搜索</button>

                    <button
                        type="button"
                        class="dash-btn secondary"
                        id="dash-refresh"
                    >刷新</button>

                    ${createLabel
                ? `
                                <button
                                    type="button"
                                    class="dash-btn primary"
                                    id="dash-create"
                                >
                                    ${escapeHTML(createLabel)}
                                </button>
                            `
                : ''
            }
                </div>

                <div id="dash-list">
                    <div class="dash-empty">正在加载...</div>
                </div>

                <div id="dash-pagination"></div>
            </div>
        `;

        $('#dash-search')?.addEventListener('click', () => {
            state.keyword = $('#dash-keyword').value.trim();
            state.status = $('#dash-status')?.value ?? '';
            state.page = 1;

            loadModule();
        });

        $('#dash-keyword')?.addEventListener('keydown', event => {
            if (event.key === 'Enter') {
                $('#dash-search').click();
            }
        });

        $('#dash-status')?.addEventListener('change', () => {
            state.status = $('#dash-status').value;
            state.keyword = $('#dash-keyword').value.trim();
            state.page = 1;

            loadModule();
        });

        $('#dash-refresh')?.addEventListener('click', () => {
            loadModule();
        });

        $('#dash-create')?.addEventListener('click', () => {
            if (state.view === 'admins') {
                showCreateAdminModal();
            } else if (state.view === 'announcements') {
                showAnnouncementModal();
            } else if (state.view === 'campuses') {
                showCampusModal();
            }
        });

        $('#dash-list')?.addEventListener(
            'click',
            handleModuleAction
        );

        $('#dash-pagination')?.addEventListener(
            'click',
            event => {
                const button = event.target.closest('[data-page]');

                if (!button || button.disabled) return;

                state.page = Number(button.dataset.page);

                loadModule();
            }
        );
    }

    function setTable(html, paginated = true) {
        const list = $('#dash-list');
        const pagination = $('#dash-pagination');

        if (list) list.innerHTML = html;

        if (pagination) {
            pagination.innerHTML = paginated
                ? renderPagination()
                : '';
        }
    }

    /* ==================== 管理员验证 ==================== */

    async function verifyAdmin() {
        if (!getToken()) {
            logout();
            return false;
        }

        try {
            const result = await get(API.me);

            state.admin = result.data;

            sessionStorage.setItem(
                'admin_profile',
                JSON.stringify(state.admin)
            );

            const username = state.admin.username || '管理员';
            const isSuper = state.admin.role === 'super_admin';

            if ($('#admin-name')) {
                $('#admin-name').textContent = username;
            }

            if ($('#welcome-name')) {
                $('#welcome-name').textContent = username;
            }

            if ($('#avatar')) {
                $('#avatar').textContent = username[0].toUpperCase();
            }

            if ($('#admin-role')) {
                $('#admin-role').textContent =
                    isSuper ? '超级管理员' : '普通管理员';
            }

            $$('.super-only').forEach(element => {
                element.hidden = !isSuper;
            });

            return true;
        } catch (error) {
            showMessage(error.message, 'error');
            return false;
        }
    }

    /* ==================== 数据概览 ==================== */

    async function loadOverview() {
        const container = $('#dashboard-overview-extra');

        if (!container) return;

        container.innerHTML = `
            <div class="dash-empty">
                正在加载平台统计数据...
            </div>
        `;

        try {
            const result = await get(API.overview);
            const data = result.data ?? {};

            const userCards = [
                ['今日访问量（UV）', data.today_visits ?? 0],
                ['今日请求数（PV）', data.today_pv ?? 0],
                ['当前在线人数', data.online_users ?? 0],
                ['月活跃用户', data.monthly_active_users ?? 0],
                ['用户总数', data.total_users ?? 0],
                ['今日新增用户', data.new_users_today ?? 0],
                ['近 7 日新增', data.new_users_week ?? 0],
                ['近 30 日新增', data.new_users_month ?? 0],
            ];

            const tradeCards = [
                ['总销售额', formatMoney(data.total_sales ?? 0)],
                ['平均每日销售额', formatMoney(data.avg_daily_sales ?? 0)],
                ['已完成订单', data.completed_orders ?? 0],
                ['今日销售额', formatMoney(data.today_sales ?? 0)],
            ];

            const platformCards = [
                ['在售商品', data.on_sale_products ?? 0],
                ['待审核商品', data.pending_products ?? 0],
                ['订单总数', data.total_orders ?? 0],
                ['待处理举报', data.pending_reports ?? 0],
                ['累计访问（去重 IP）', data.total_visits ?? 0],
            ];

            const growth = Array.isArray(data.user_growth)
                ? data.user_growth
                : [];
            const growthMax = Math.max(
                1,
                ...growth.map(item => Number(item.count) || 0)
            );

            const growthBars = growth.map(item => {
                const count = Number(item.count) || 0;
                const height = Math.max(2, Math.round(count / growthMax * 100));
                return `
                    <div class="notion-growth-col">
                        <div class="notion-growth-bar-wrap">
                            <div class="notion-growth-bar" style="height:${height}%"></div>
                        </div>
                        <b>${escapeHTML(count)}</b>
                        <span>${escapeHTML(item.label ?? '')}</span>
                    </div>
                `;
            }).join('');

            const cardGrid = (title, subtitle, cards) => `
                <section class="notion-section">
                    <div class="notion-section-head">
                        <h3>${escapeHTML(title)}</h3>
                        ${subtitle ? `<p>${escapeHTML(subtitle)}</p>` : ''}
                    </div>
                    <div class="notion-card-grid">
                        ${cards.map(([label, value]) => `
                            <div class="notion-card">
                                <span>${escapeHTML(label)}</span>
                                <strong>${escapeHTML(value)}</strong>
                            </div>
                        `).join('')}
                    </div>
                </section>
            `;

            container.innerHTML = `
                ${cardGrid(
                    '用户数据',
                    '访问、在线与增长情况',
                    userCards
                )}

                <section class="notion-section">
                    <div class="notion-section-head">
                        <h3>用户增长</h3>
                        <p>最近 7 天每日新增注册</p>
                    </div>
                    <div class="notion-growth">
                        ${growthBars || '<div class="dash-empty">暂无增长数据</div>'}
                    </div>
                </section>

                ${cardGrid(
                    '交易数据',
                    '销售额按已完成订单统计',
                    tradeCards
                )}

                ${cardGrid(
                    '平台概览',
                    '商品、订单与举报',
                    platformCards
                )}
            `;
        } catch (error) {
            container.innerHTML = `
                <div class="dash-empty">
                    统计接口暂不可用：
                    ${escapeHTML(error.message)}
                </div>
            `;
        }
    }

    /* ==================== 服务器状态 ==================== */

    const sysState = {
        minutes: 15,
        auto: true,
        timer: null,
        loading: false,
        data: null
    };

    const SYS_REFRESH_MS = 5000;

    function stopSystemTimer() {
        if (sysState.timer) {
            clearInterval(sysState.timer);
            sysState.timer = null;
        }
    }

    function startSystemTimer() {
        stopSystemTimer();

        if (!sysState.auto) return;

        sysState.timer = setInterval(() => {
            if (!document.hidden) refreshSystem(false);
        }, SYS_REFRESH_MS);
    }

    function sysBytes(value) {
        const n = Number(value);

        if (!Number.isFinite(n) || n < 0) return '—';

        const units = ['B', 'KB', 'MB', 'GB', 'TB'];
        let v = n;
        let i = 0;

        while (v >= 1024 && i < units.length - 1) {
            v /= 1024;
            i++;
        }

        return `${v.toFixed(v >= 100 || i === 0 ? 0 : 1)} ${units[i]}`;
    }

    // 带宽按“比特/秒”显示，和云厂商的带宽口径一致
    function sysBits(bytesPerSecond) {
        const n = Number(bytesPerSecond) * 8;

        if (!Number.isFinite(n) || n < 0) return '—';

        const units = ['bps', 'Kbps', 'Mbps', 'Gbps'];
        let v = n;
        let i = 0;

        while (v >= 1000 && i < units.length - 1) {
            v /= 1000;
            i++;
        }

        return `${v.toFixed(v >= 100 || i === 0 ? 0 : 1)} ${units[i]}`;
    }

    function sysRate(bytesPerSecond) {
        return `${sysBytes(bytesPerSecond)}/s`;
    }

    function sysDuration(seconds) {
        let s = Math.max(0, Math.floor(Number(seconds) || 0));
        const days = Math.floor(s / 86400);
        s %= 86400;
        const hours = Math.floor(s / 3600);
        s %= 3600;
        const minutes = Math.floor(s / 60);

        if (days) return `${days} 天 ${hours} 小时 ${minutes} 分`;
        if (hours) return `${hours} 小时 ${minutes} 分`;

        return `${minutes} 分 ${s % 60} 秒`;
    }

    function sysPercent(value) {
        const n = Number(value);

        return Number.isFinite(n) ? `${n.toFixed(1)}%` : '—';
    }

    function sysText(value, formatter) {
        if (value === null || value === undefined || value === '') {
            return '—';
        }

        return formatter ? formatter(value) : String(value);
    }

    function sysLevel(percent) {
        if (percent >= 90) return 'danger';
        if (percent >= 70) return 'warn';

        return 'ok';
    }

    function sysBar(percent) {
        const p = Math.min(100, Math.max(0, Number(percent) || 0));

        return `
            <div class="sys-bar">
                <span class="sys-bar-fill ${sysLevel(p)}" style="width:${p}%"></span>
            </div>
        `;
    }

    function sysRows(rows) {
        return `
            <dl class="sys-kv">
                ${rows.map(([key, value]) => `
                    <div>
                        <dt>${escapeHTML(key)}</dt>
                        <dd>${escapeHTML(value)}</dd>
                    </div>
                `).join('')}
            </dl>
        `;
    }

    function sysPanel(title, body) {
        return `
            <section class="sys-panel">
                <h4>${escapeHTML(title)}</h4>
                ${body}
            </section>
        `;
    }

    function sysCard({ label, value, sub, percent }) {
        return `
            <div class="sys-card">
                <span>${escapeHTML(label)}</span>
                <strong>${escapeHTML(value)}</strong>
                <small>${escapeHTML(sub ?? '')}</small>
                ${percent === undefined || percent === null ? '' : sysBar(percent)}
            </div>
        `;
    }

    function sysChart({ title, points, series, max, format, interval }) {
        const head = `
            <div class="sys-chart-head">
                <strong>${escapeHTML(title)}</strong>
            </div>
        `;

        if (points.length < 2) {
            return `
                <section class="sys-panel">
                    ${head}
                    <div class="dash-empty">
                        采样数据积累中（每 ${escapeHTML(interval)} 秒采样一次）...
                    </div>
                </section>
            `;
        }

        const W = 640;
        const H = 190;
        const left = 58;
        const right = 12;
        const top = 12;
        const bottom = 24;
        const innerW = W - left - right;
        const innerH = H - top - bottom;

        const values = series.flatMap(item =>
            points.map(point => Number(point[item.key]) || 0)
        );
        const yMax = max ?? Math.max(1, Math.max(...values) * 1.2);

        const t0 = points[0].ts;
        const t1 = points[points.length - 1].ts;
        const span = Math.max(1, t1 - t0);

        const x = ts => left + ((ts - t0) / span) * innerW;
        const y = v => top + innerH -
            Math.min(1, Math.max(0, v / yMax)) * innerH;

        const grid = [0, 0.25, 0.5, 0.75, 1].map(fraction => {
            const yy = y(yMax * fraction);

            return `
                <line class="sys-grid" x1="${left}" x2="${W - right}"
                      y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}"/>
                <text class="sys-axis" x="${left - 6}" y="${(yy + 4).toFixed(1)}"
                      text-anchor="end">${escapeHTML(format(yMax * fraction))}</text>
            `;
        }).join('');

        const clock = ts => new Date(ts * 1000).toLocaleTimeString('zh-CN', {
            hour12: false,
            hour: '2-digit',
            minute: '2-digit'
        });

        const paths = series.map(item => {
            const d = points.map((point, index) => {
                const px = x(point.ts).toFixed(1);
                const py = y(Number(point[item.key]) || 0).toFixed(1);

                return `${index ? 'L' : 'M'}${px},${py}`;
            }).join('');

            return `
                <path d="${d}" fill="none" stroke="${item.color}"
                      stroke-width="2" stroke-linejoin="round"/>
            `;
        }).join('');

        const legend = series.map(item => {
            const list = points.map(point => Number(point[item.key]) || 0);
            const current = list[list.length - 1];
            const peak = Math.max(...list);
            const average = list.reduce((a, b) => a + b, 0) / list.length;

            return `
                <span class="sys-legend">
                    <i style="background:${item.color}"></i>
                    ${escapeHTML(item.name)}
                    <b>${escapeHTML(format(current))}</b>
                    <small>均值 ${escapeHTML(format(average))} · 峰值 ${escapeHTML(format(peak))}</small>
                </span>
            `;
        }).join('');

        return `
            <section class="sys-panel">
                ${head}
                <div class="sys-legends">${legend}</div>
                <svg viewBox="0 0 ${W} ${H}" class="sys-svg" role="img"
                     aria-label="${escapeHTML(title)}">
                    ${grid}
                    ${paths}
                    <text class="sys-axis" x="${left}" y="${H - 6}">${escapeHTML(clock(t0))}</text>
                    <text class="sys-axis" x="${W - right}" y="${H - 6}"
                          text-anchor="end">${escapeHTML(clock(t1))}</text>
                </svg>
            </section>
        `;
    }

    function renderSystem(data) {
        const now = data.current ?? {};
        const host = now.host ?? {};
        const cpu = now.cpu ?? {};
        const memory = now.memory ?? {};
        const network = now.network ?? {};
        const disk = now.disk ?? {};
        const proc = now.process ?? {};
        const redis = now.redis ?? {};
        const mysql = now.mysql ?? {};
        const history = data.history ?? [];
        const interval = host.interval ?? 5;

        const partitions = disk.partitions ?? [];
        const busiestDisk = partitions.reduce(
            (best, item) => (!best || item.percent > best.percent ? item : best),
            null
        );

        const limitText = network.limit_mbps
            ? `${network.limit_mbps} Mbps（${network.limit_source === 'configured' ? '已配置' : '网卡速率'}）`
            : '未知（可在 keys.env 配置 NET_BANDWIDTH_MBPS）';

        const cards = [
            sysCard({
                label: 'CPU 使用率',
                value: sysPercent(cpu.percent),
                sub: `${host.cpu_logical ?? '—'} 核 · 负载 ${host.load ? host.load[0] : '—'}`,
                percent: cpu.percent
            }),
            sysCard({
                label: '内存使用率',
                value: sysPercent(memory.percent),
                sub: `${sysBytes(memory.used)} / ${sysBytes(memory.total)}`,
                percent: memory.percent
            }),
            sysCard({
                label: '出站带宽（上行）',
                value: sysBits(network.tx_rate),
                sub: network.tx_percent === null || network.tx_percent === undefined
                    ? sysRate(network.tx_rate)
                    : `${sysRate(network.tx_rate)} · 占用 ${sysPercent(network.tx_percent)}`,
                percent: network.tx_percent
            }),
            sysCard({
                label: '入站带宽（下行）',
                value: sysBits(network.rx_rate),
                sub: network.rx_percent === null || network.rx_percent === undefined
                    ? sysRate(network.rx_rate)
                    : `${sysRate(network.rx_rate)} · 占用 ${sysPercent(network.rx_percent)}`,
                percent: network.rx_percent
            }),
            sysCard({
                label: '磁盘占用',
                value: busiestDisk ? sysPercent(busiestDisk.percent) : '—',
                sub: busiestDisk
                    ? `剩余 ${sysBytes(busiestDisk.free)}`
                    : '无法读取磁盘信息',
                percent: busiestDisk ? busiestDisk.percent : null
            }),
            sysCard({
                label: '后端服务进程内存',
                value: sysBytes(proc.rss),
                sub: `CPU ${sysPercent(proc.cpu_percent)} · ${proc.threads ?? '—'} 线程`
            })
        ].join('');

        const charts = [
            sysChart({
                title: 'CPU 使用率',
                points: history,
                interval,
                max: 100,
                format: sysPercent,
                series: [
                    { key: 'cpu', name: '整机', color: '#3577f8' },
                    { key: 'pc', name: '后端进程', color: '#f59e0b' }
                ]
            }),
            sysChart({
                title: '内存使用率',
                points: history,
                interval,
                max: 100,
                format: sysPercent,
                series: [
                    { key: 'mem', name: '整机', color: '#22c55e' }
                ]
            }),
            sysChart({
                title: '网络带宽',
                points: history,
                interval,
                format: sysBits,
                series: [
                    { key: 'tx', name: '出站', color: '#7658ea' },
                    { key: 'rx', name: '入站', color: '#06b6d4' }
                ]
            }),
            sysChart({
                title: '磁盘读写',
                points: history,
                interval,
                format: sysRate,
                series: [
                    { key: 'dr', name: '读', color: '#ef4444' },
                    { key: 'dw', name: '写', color: '#14b8a6' }
                ]
            })
        ].join('');

        const cores = (cpu.cores ?? []).map((value, index) => `
            <div class="sys-core">
                <b>核心 ${index} · ${escapeHTML(sysPercent(value))}</b>
                ${sysBar(value)}
            </div>
        `).join('');

        const container = memory.container;

        const memoryRows = [
            ['总内存', sysBytes(memory.total)],
            ['已用', `${sysBytes(memory.used)}（${sysPercent(memory.percent)}）`],
            ['可用', sysBytes(memory.available)],
            [
                'Swap',
                memory.swap_total
                    ? `${sysBytes(memory.swap_used)} / ${sysBytes(memory.swap_total)}（${sysPercent(memory.swap_percent)}）`
                    : '未启用'
            ]
        ];

        if (container) {
            memoryRows.push([
                '容器内存限额',
                `${sysBytes(container.used)} / ${sysBytes(container.limit)}（${sysPercent(container.percent)}）`
            ]);
        }

        const networkRows = [
            ['当前出站', `${sysBits(network.tx_rate)}（${sysRate(network.tx_rate)}）`],
            ['当前入站', `${sysBits(network.rx_rate)}（${sysRate(network.rx_rate)}）`],
            ['带宽上限', limitText],
            ['累计发送', `${sysBytes(network.tx_total)} · ${sysText(network.tx_packets)} 包`],
            ['累计接收', `${sysBytes(network.rx_total)} · ${sysText(network.rx_packets)} 包`]
        ];

        const diskBody = partitions.length
            ? partitions.map(item => `
                <div class="sys-disk">
                    <div class="sys-disk-head">
                        <span>${escapeHTML(item.path)}</span>
                        <b>${escapeHTML(sysPercent(item.percent))}</b>
                    </div>
                    ${sysBar(item.percent)}
                    <small>
                        已用 ${escapeHTML(sysBytes(item.used))} /
                        共 ${escapeHTML(sysBytes(item.total))}，
                        剩余 ${escapeHTML(sysBytes(item.free))}
                    </small>
                </div>
            `).join('') + sysRows([
                ['当前读取', sysRate(disk.read_rate)],
                ['当前写入', sysRate(disk.write_rate)]
            ])
            : '<div class="dash-empty">无法读取磁盘信息</div>';

        const topRows = (proc.top ?? []).map(item => `
            <tr>
                <td>${escapeHTML(item.pid)}</td>
                <td>${escapeHTML(item.name)}</td>
                <td>${escapeHTML(sysBytes(item.rss))}</td>
            </tr>
        `).join('');

        const processBody = sysRows([
            ['进程 PID', proc.pid],
            ['内存占用 (RSS)', sysBytes(proc.rss)],
            ['CPU（占整机）', sysPercent(proc.cpu_percent)],
            ['线程数', sysText(proc.threads)],
            ['打开的文件/句柄', sysText(proc.handles)],
            ['已运行', sysDuration(proc.uptime)]
        ]) + `
            <table class="sys-table">
                <thead>
                    <tr><th>PID</th><th>内存占用最高的进程</th><th>内存</th></tr>
                </thead>
                <tbody>${topRows || '<tr><td colspan="3">—</td></tr>'}</tbody>
            </table>
        `;

        const redisBody = redis.available
            ? sysRows([
                ['版本', sysText(redis.version)],
                ['已运行', sysText(redis.uptime, sysDuration)],
                [
                    '内存',
                    `${sysBytes(redis.used_memory)}${redis.max_memory ? ` / ${sysBytes(redis.max_memory)}` : '（未设上限）'}`
                ],
                ['内存峰值', sysText(redis.peak_memory, sysBytes)],
                ['内存碎片率', sysText(redis.fragmentation)],
                ['客户端连接', sysText(redis.clients)],
                ['每秒命令数', sysText(redis.ops)],
                ['Key 数量（db0）', sysText(redis.keys)],
                ['缓存命中率', sysText(redis.hit_rate, sysPercent)],
                ['累计过期 / 淘汰', `${sysText(redis.expired_keys)} / ${sysText(redis.evicted_keys)}`]
            ])
            : '<div class="dash-empty">Redis 状态获取失败，请查看 Redis.log</div>';

        const pool = mysql.pool;

        const mysqlBody = mysql.available
            ? sysRows([
                ['版本', sysText(mysql.version)],
                ['已运行', sysText(mysql.uptime, sysDuration)],
                [
                    '当前连接 / 上限',
                    `${sysText(mysql.connections)} / ${sysText(mysql.max_connections)}`
                ],
                ['正在执行的线程', sysText(mysql.running)],
                ['历史最高连接数', sysText(mysql.max_used)],
                [
                    '后端连接池',
                    pool
                        ? `使用中 ${pool.checked_out} / 容量 ${pool.size}（溢出 ${pool.overflow}）`
                        : '—'
                ],
                ['慢查询累计', sysText(mysql.slow_queries)],
                ['失败的连接尝试', sysText(mysql.aborted_connects)]
            ])
            : '<div class="dash-empty">MySQL 状态获取失败，请查看 MySQL.log</div>';

        const hostBody = sysRows([
            ['主机名', sysText(host.hostname)],
            ['系统', sysText(host.platform)],
            ['Python', sysText(host.python)],
            [
                'CPU 核数',
                `${sysText(host.cpu_physical)} 物理 / ${sysText(host.cpu_logical)} 逻辑` +
                (cpu.limit_cores ? `（容器限额 ${cpu.limit_cores} 核）` : '')
            ],
            ['CPU 频率', cpu.freq_mhz ? `${cpu.freq_mhz} MHz` : '—'],
            [
                '负载 1 / 5 / 15 分钟',
                host.load ? host.load.join(' / ') : '—（当前系统不支持）'
            ],
            ['开机时间', formatDate(host.boot_time ? host.boot_time * 1000 : null)],
            ['已运行', sysDuration(host.uptime)]
        ]);

        return `
            <div class="sys-cards">${cards}</div>

            <div class="sys-charts">${charts}</div>

            <div class="sys-columns">
                ${sysPanel('主机信息', hostBody)}
                ${sysPanel('内存', sysRows(memoryRows))}
                ${sysPanel('网络', sysRows(networkRows))}
                ${sysPanel('磁盘', diskBody)}
                ${sysPanel('后端服务进程', processBody)}
                ${sysPanel('Redis', redisBody)}
                ${sysPanel('MySQL', mysqlBody)}
            </div>

            ${cores ? sysPanel('CPU 各核心', `<div class="sys-cores">${cores}</div>`) : ''}
        `;
    }

    async function refreshSystem(manual) {
        if (sysState.loading || state.view !== 'system') return;

        sysState.loading = true;

        try {
            const result = await get(
                `${API.system}?minutes=${sysState.minutes}`
            );

            const body = $('#sys-body');

            // 等待期间如果已经切换到别的页面，丢弃这次结果
            if (state.view !== 'system' || !body) return;

            sysState.data = result.data;
            body.innerHTML = renderSystem(result.data);

            const stamp = $('#sys-updated');

            if (stamp) {
                stamp.textContent = `更新于 ${new Date().toLocaleTimeString('zh-CN', { hour12: false })}`;
            }
        } catch (error) {
            const body = $('#sys-body');

            if (body && !sysState.data) {
                body.innerHTML = `
                    <div class="dash-empty">
                        服务器状态暂不可用：${escapeHTML(error.message)}
                    </div>
                `;
            } else if (manual) {
                showMessage(error.message, 'error');
            }
        } finally {
            sysState.loading = false;
        }
    }

    function installSystemStyles() {
        if ($('#admin-system-styles')) return;

        const style = document.createElement('style');

        style.id = 'admin-system-styles';

        style.textContent = `
            .sys-toolbar {
                display: flex;
                flex-wrap: wrap;
                align-items: center;
                gap: 14px;
                margin-bottom: 18px;
            }

            .sys-toolbar label {
                display: flex;
                align-items: center;
                gap: 8px;
                font-size: 14px;
                color: #374151;
            }

            .sys-cards {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
                gap: 14px;
                margin-bottom: 18px;
            }

            .sys-card,
            .sys-panel {
                min-width: 0;
                background: #fff;
                border: 1px solid #e5e7eb;
                border-radius: 14px;
                padding: 16px 18px;
            }

            .sys-card span {
                display: block;
                color: #6b7280;
                font-size: 13px;
            }

            .sys-card strong {
                display: block;
                margin: 6px 0 2px;
                font-size: 26px;
                color: #111827;
            }

            .sys-card small {
                display: block;
                min-height: 16px;
                margin-bottom: 8px;
                color: #8190a6;
                font-size: 12px;
            }

            .sys-bar {
                height: 6px;
                overflow: hidden;
                border-radius: 99px;
                background: #eef2f7;
            }

            .sys-bar-fill {
                display: block;
                height: 100%;
                border-radius: 99px;
                transition: width .4s;
            }

            .sys-bar-fill.ok { background: #22c55e; }
            .sys-bar-fill.warn { background: #f59e0b; }
            .sys-bar-fill.danger { background: #ef4444; }

            .sys-charts,
            .sys-columns {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr));
                gap: 14px;
                margin-bottom: 18px;
            }

            .sys-panel h4,
            .sys-chart-head strong {
                display: block;
                margin: 0 0 12px;
                font-size: 16px;
            }

            .sys-legends {
                margin-bottom: 6px;
            }

            .sys-legend {
                display: inline-flex;
                flex-wrap: wrap;
                align-items: center;
                gap: 6px;
                margin-right: 16px;
                font-size: 13px;
            }

            .sys-legend i {
                width: 10px;
                height: 10px;
                border-radius: 50%;
            }

            .sys-legend small {
                color: #8190a6;
            }

            .sys-svg {
                display: block;
                width: 100%;
                height: auto;
            }

            .sys-grid {
                stroke: #eef2f7;
                stroke-width: 1;
            }

            .sys-axis {
                fill: #8190a6;
                font-size: 11px;
            }

            .sys-kv {
                margin: 0 0 8px;
            }

            .sys-kv > div {
                display: flex;
                justify-content: space-between;
                gap: 14px;
                padding: 7px 0;
                border-bottom: 1px dashed #eef2f7;
                font-size: 14px;
            }

            .sys-kv dt {
                flex: none;
                color: #6b7280;
            }

            .sys-kv dd {
                margin: 0;
                color: #111827;
                font-weight: 500;
                text-align: right;
                word-break: break-all;
            }

            .sys-disk {
                margin-bottom: 14px;
                font-size: 13px;
            }

            .sys-disk-head {
                display: flex;
                justify-content: space-between;
                gap: 10px;
                margin-bottom: 6px;
                word-break: break-all;
            }

            .sys-disk small {
                display: block;
                margin-top: 4px;
                color: #8190a6;
            }

            .sys-cores {
                display: grid;
                grid-template-columns: repeat(auto-fill, minmax(130px, 1fr));
                gap: 12px;
            }

            .sys-core b {
                display: block;
                margin-bottom: 4px;
                font-size: 13px;
                font-weight: 500;
                color: #374151;
            }

            .sys-table {
                width: 100%;
                margin-top: 10px;
                border-collapse: collapse;
                font-size: 13px;
            }

            .sys-table th,
            .sys-table td {
                padding: 6px 4px;
                border-bottom: 1px solid #f1f5f9;
                text-align: left;
            }

            .sys-table th {
                color: #6b7280;
                font-weight: 500;
            }

            .sys-toolbar label,
            .sys-card span,
            .sys-card small,
            .sys-legend small,
            .sys-axis,
            .sys-kv,
            .sys-disk small,
            .sys-table th {
                color: #7a756d;
            }

            .sys-card,
            .sys-panel {
                background: #fff;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
                box-shadow: none;
            }

            .sys-card strong,
            .sys-panel h4,
            .sys-chart-head strong,
            .sys-core b {
                color: #37352f;
            }

            .sys-grid {
                stroke: #e9e7e4;
            }

            .sys-table th,
            .sys-table td {
                border-bottom: 1px solid #e9e7e4;
            }
        `;

        document.head.appendChild(style);
    }

    async function loadSystem() {
        const content = $('#dashboard-content');

        if (!content) return;

        installSystemStyles();

        sysState.data = null;

        content.innerHTML = `
            <div class="sys-toolbar">
                <label>
                    时间范围
                    <select id="sys-range" class="dash-select">
                        <option value="5">最近 5 分钟</option>
                        <option value="15">最近 15 分钟</option>
                        <option value="60">最近 1 小时</option>
                    </select>
                </label>

                <label>
                    <input type="checkbox" id="sys-auto">
                    每 5 秒自动刷新
                </label>

                <button type="button" class="dash-btn" id="sys-refresh">
                    立即刷新
                </button>

                <span class="muted" id="sys-updated"></span>
            </div>

            <div id="sys-body">
                <div class="dash-empty">正在加载服务器状态...</div>
            </div>
        `;

        $('#sys-range').value = String(sysState.minutes);
        $('#sys-auto').checked = sysState.auto;

        $('#sys-range').addEventListener('change', event => {
            sysState.minutes = Number(event.target.value) || 15;
            refreshSystem(true);
        });

        $('#sys-auto').addEventListener('change', event => {
            sysState.auto = event.target.checked;
            startSystemTimer();
        });

        $('#sys-refresh').addEventListener('click', () => {
            refreshSystem(true);
        });

        await refreshSystem(true);

        startSystemTimer();
    }

    /* ==================== 用户管理 ==================== */

    async function loadUsers() {
        const result = await get(
            API.users + buildQuery({
                page: state.page,
                page_size: state.pageSize,
                keyword: state.keyword,
                user_status: state.status
            })
        );

        const data = normalizeList(result.data, 'users');

        state.rows = data.rows;
        state.total = data.total;

        const columns = [
            { title: 'ID', key: 'id' },
            {
                title: '头像',
                render: row => userAvatarImage(row.avatar_url)
            },
            { title: '用户名', key: 'username' },
            { title: '邮箱', key: 'email' },
            { title: '学号', key: 'student_id' },
            { title: '校区', key: 'campus' },
            {
                title: '省份',
                render: row => escapeHTML(row.ip_province || '未知')
            },
            {
                title: '城市',
                render: row => escapeHTML(row.ip_city || '未知')
            },
            {
                title: '信用分',
                render: row => escapeHTML(row.credit_score)
            },
            {
                title: '状态',
                render: row => statusBadge(row.status)
            },
            {
                title: '注册时间',
                render: row => formatDate(row.created_at)
            }
        ];

        setTable(renderTable(columns, data.rows, row => `
            ${actionButton('详情', 'user-detail', row.id)}
            ${row.status === 'banned'
                ? actionButton(
                    '解封',
                    'user-unban',
                    row.id,
                    'success'
                )
                : actionButton(
                    '封禁',
                    'user-ban',
                    row.id,
                    'danger'
                )
            }
        `));
    }

    function showUserDetail(user) {
        openModal({
            title: `用户详情 #${user.id}`,
            content: `
                <div style="display:flex;align-items:center;gap:14px;margin-bottom:18px;">
                    ${userAvatarImage(user.avatar_url, 72)}
                    <div>
                        <div style="font-weight:700;font-size:16px;">${escapeHTML(user.username ?? '用户')}</div>
                        <div style="color:#6b7280;font-size:13px;">${escapeHTML(user.email ?? '')}</div>
                    </div>
                </div>
                ${detailRows({
                    ID: user.id,
                    用户名: user.username,
                    邮箱: user.email,
                    学号: user.student_id,
                    校区: user.campus,
                    省份: user.ip_province || '未知',
                    城市: user.ip_city || '未知',
                    信用分: user.credit_score,
                    学生认证: user.is_verified ? '已认证' : '未认证',
                    状态: user.status,
                    封禁截止: user.status === 'banned'
                        ? (user.banned_until
                            ? formatDate(user.banned_until)
                            : '永久封禁')
                        : '—',
                    注册时间: formatDate(user.created_at),
                    最近登录: formatDate(user.last_login_at)
                })}
            `
        });
    }

    async function changeUserStatus(user, status) {
        const action = status === 'banned' ? '封禁' : '解封';

        if (!window.confirm(
            `确定${action}用户「${user.username}」吗？`
        )) {
            return;
        }

        await patch(
            `${API.users}/${user.id}/status`,
            { status }
        );

        showMessage(`用户${action}成功`);

        await loadModule();
    }

    /* ==================== 商品审核 ==================== */

    async function loadProducts() {
        const result = await get(
            API.products + buildQuery({
                page: state.page,
                page_size: state.pageSize,
                keyword: state.keyword,
                review_status: state.status
            })
        );

        const data = normalizeList(result.data, 'products');

        state.rows = data.rows;
        state.total = data.total;

        const columns = [
            {
                title: '图片',
                render: productThumbnail
            },
            {
                title: '商品ID',
                key: 'id'
            },
            {
                title: '商品名称',
                render: row => escapeHTML(
                    row.name ?? row.product_name ?? '—'
                )
            },
            {
                title: '商品分类',
                render: row => escapeHTML(
                    row.category?.name ??
                    row.category_name ??
                    '未分类'
                )
            },
            {
                title: '售价',
                render: row => formatMoney(row.price)
            },
            {
                title: '原价',
                render: row => row.original_price == null
                    ? '—'
                    : formatMoney(row.original_price)
            },
            {
                title: '卖家',
                render: row => escapeHTML(
                    row.seller?.username ??
                    row.seller_username ??
                    row.seller_id ??
                    '—'
                )
            },
            {
                title: '审核状态',
                render: row => statusBadge(row.review_status)
            },
            {
                title: '商品状态',
                render: row => statusBadge(row.status)
            },
            {
                title: '发布时间',
                render: row => formatDate(row.created_at)
            }
        ];

        setTable(renderTable(columns, data.rows, row => `
            ${actionButton('查看图片/详情', 'product-detail', row.id)}

            ${row.review_status === 'pending'
                ? `
                        ${actionButton(
                    '通过',
                    'product-approve',
                    row.id,
                    'success'
                )}

                        ${actionButton(
                    '拒绝',
                    'product-reject',
                    row.id,
                    'danger'
                )}
                    `
                : ''
            }

        ${(row.status !== 'sold' && row.review_status !== 'rejected') 
            ? actionButton(
            '强制下架',
                    'product-off-sale',
                    row.id,
                    'danger'
                )
                : ''
            }
        `));
    }

    async function reviewProduct(product, reviewStatus) {
        const isApproved = reviewStatus === 'approved';

        if (isApproved) {
            if (!window.confirm(
                `确定通过商品「${product.name ?? product.product_name}」的审核吗？`
            )) {
                return;
            }

            await patch(
                `${API.products}/${product.id}/review`,
                {
                    review_status: 'approved',
                    reason: null
                }
            );

            showMessage('商品审核通过');
            await loadModule();

            return;
        }

        openModal({
            title: '拒绝商品审核',
            content: `
                <p>
                    商品：
                    ${escapeHTML(product.name ?? product.product_name)}
                </p>

                <label class="dash-form-label"
                       for="reject-reason">
                    拒绝原因
                </label>

                <textarea
                    id="reject-reason"
                    class="dash-textarea"
                    rows="4"
                    maxlength="500"
                    placeholder="请填写拒绝原因"
                ></textarea>
            `,
            confirmText: '确认拒绝',
            onConfirm: async mask => {
                const reason = mask
                    .querySelector('#reject-reason')
                    .value
                    .trim();

                if (!reason) {
                    showMessage('请填写拒绝原因', 'error');
                    return false;
                }

                await patch(
                    `${API.products}/${product.id}/review`,
                    {
                        review_status: 'rejected',
                        reason
                    }
                );

                showMessage('已拒绝商品审核');

                await loadModule();
            }
        });
    }

    async function forceOffSale(product) {
        if (!window.confirm(
            `确定强制下架商品「${product.name ?? product.product_name}」吗？`
        )) {
            return;
        }
        const reason = window.prompt('请输入下架原因（卖家可见，可留空）', '');
            if (reason === null) {
                return;
        }

        await patch(
            `${API.products}/${product.id}/status`,
            { status: 'off_sale', reason: reason.trim() }
        );

        await patch(
            `${API.products}/${product.id}/status`,
            { status: 'off_sale' }
        );

        showMessage('商品已下架');

        await loadModule();
    }

    /* ==================== 订单管理 ==================== */

    async function loadOrders() {
        const result = await get(
            API.orders + buildQuery({
                page: state.page,
                page_size: state.pageSize,
                order_status: state.status
            })
        );

        const data = normalizeList(result.data, 'orders');

        state.rows = data.rows;
        state.total = data.total;

        setTable(renderTable([
            { title: '订单ID', key: 'id' },
            {
                title: '商品',
                render: row => escapeHTML(
                    row.product?.name ??
                    row.product_name ??
                    row.product_id
                )
            },
            {
                title: '买家',
                render: row => escapeHTML(
                    row.buyer?.username ??
                    row.buyer_username ??
                    row.buyer_id
                )
            },
            {
                title: '金额',
                render: row => formatMoney(
                    row.total_amount ?? row.price ?? row.amount
                )
            },
            {
                title: '状态',
                render: row => statusBadge(row.status)
            },
            {
                title: '创建时间',
                render: row => formatDate(row.created_at)
            }
        ], data.rows, row => `
            ${actionButton('详情', 'order-detail', row.id)}
        `));
    }

    async function showOrderDetail(order) {
        const result = await get(`${API.orders}/${order.id}`);
        const data = result.data ?? order;

        openModal({
            title: `订单详情 #${order.id}`,
            content: detailRows({
                订单ID: data.id,

                订单号: data.order_no ?? '—',

                商品: data.product?.name
                    ?? data.product_name
                    ?? data.product_id
                    ?? '—',

                买家: data.buyer?.username
                    ?? data.buyer_username
                    ?? data.buyer_id
                    ?? '—',

                卖家: data.seller?.username
                    ?? data.seller_username
                    ?? data.seller_id
                    ?? '—',

                订单金额: formatMoney(
                    data.price
                    ?? data.total_amount
                    ?? data.amount
                ),

                订单状态: data.status ?? '—',

                交易地点: data.meeting_location ?? '—',

                交易时间: formatDate(data.meeting_time),

                买家确认交易: data.buyer_meeting_confirmed ? '是' : '否',

                卖家确认交易: data.seller_meeting_confirmed ? '是' : '否',

                创建时间: formatDate(data.created_at),

                收货时间: formatDate(data.received_at),

                完成时间: formatDate(data.completed_at),

                取消时间: formatDate(data.cancelled_at),

                自动确认收货时间: formatDate(data.auto_receive_at)
            })
        });
    }

    /* ==================== 举报管理 ==================== */

    async function loadReports() {
        const result = await get(API.reports);

        const data = normalizeList(result.data, 'reports');

        const keyword = state.keyword.trim().toLowerCase();

        let rows = data.rows.filter(row => {
            const matchesStatus =
                !state.status ||
                row.status === state.status;

            const text = [
                row.id,
                row.reporter?.username,
                row.reporter_username,
                row.reporter_id,
                row.target_type,
                row.target_id,
                row.reason
            ]
                .filter(value => value !== null && value !== undefined)
                .join(' ')
                .toLowerCase();

            const matchesKeyword =
                !keyword || text.includes(keyword);

            return matchesStatus && matchesKeyword;
        });

        state.total = rows.length;

        const startIndex = (state.page - 1) * state.pageSize;
        const pageRows = rows.slice(
            startIndex,
            startIndex + state.pageSize
        );

        state.rows = pageRows;

        setTable(renderTable([
            { title: '举报ID', key: 'id' },
            {
                title: '举报人',
                render: row => escapeHTML(
                    row.reporter?.username ??
                    row.reporter_username ??
                    row.reporter_id
                )
            },
            {
                title: '举报目标',
                render: row => row.target_type === 'product'
                    ? `商品 #${escapeHTML(row.target_id)}`
                    : `用户 #${escapeHTML(row.target_id)}`
            },
            {
                title: '举报原因',
                render: row => escapeHTML(row.reason ?? '—')
            },
            {
                title: '状态',
                render: row => statusBadge(row.status)
            },
            {
                title: '提交时间',
                render: row => formatDate(row.created_at)
            }
        ], pageRows, row => `
            ${actionButton('详情', 'report-detail', row.id)}

            ${row.status === 'pending'
                ? actionButton(
                    '处理',
                    'report-resolve',
                    row.id,
                    'success'
                )
                : ''
            }
        `));
    }

    async function showReportDetail(report) {
        const result = await get(`${API.reports}/${report.id}`);
        const data = result.data ?? report;

        const targetLabel =
            data.target_type === 'product'
                ? `商品 #${data.target?.id ?? data.target_id} ${data.target?.product_name ?? ''}`
                : `用户 #${data.target?.id ?? data.target_id} ${data.target?.username ?? ''}`;

        const reportedUser =
            data.reported_user ??
            data.seller ??
            data.target;

        openModal({
            title: `举报详情 #${report.id}`,
            content: detailRows({
                举报ID: data.id,
                举报人: data.reporter?.username ?? data.reporter_username ?? data.reporter_id,
                举报目标类型: data.target_type === 'product' ? '商品' : '用户',
                举报目标: targetLabel,
                被举报用户: reportedUser
                    ? `${reportedUser.username ?? '—'}（ID: ${reportedUser.id ?? '—'}）`
                    : '—',
                举报原因: data.reason,
                处理状态: data.status,
                处理方式: data.handle_type ?? '—',
                扣除信用分: data.punish_score ?? '—',
                封禁天数: data.ban_days === -1 ? '永久' : (data.ban_days ?? '—'),
                处理备注: data.handle_note ?? '—',
                提交时间: formatDate(data.created_at)
            })
        });
    }

    function showReportHandleModal(report) {
        openModal({
            title: `处理举报 #${report.id}`,
            width: '720px',
            content: `
                <p>
                    举报原因：
                    ${escapeHTML(report.reason ?? '—')}
                </p>

                <label class="dash-form-label"
                       for="report-handle-type">
                    处理方式
                </label>

                <select
                    id="report-handle-type"
                    class="dash-select full"
                >
                    <option value="deduct_score">扣除信用分</option>
                    <option value="ban">封号</option>
                </select>

                <div id="report-punish-score-wrap">
                    <label class="dash-form-label"
                           for="report-punish-score">
                        扣除信用分
                    </label>

                    <input
                        id="report-punish-score"
                        class="dash-input full"
                        type="number"
                        min="1"
                        step="1"
                        placeholder="请输入扣除分数"
                    >
                </div>

                <div id="report-ban-days-wrap" hidden>
                    <label class="dash-form-label"
                           for="report-ban-days">
                        封禁时间
                    </label>

                    <select
                        id="report-ban-days"
                        class="dash-select full"
                    >
                        <option value="1">1天</option>
                        <option value="3">3天</option>
                        <option value="7">7天</option>
                        <option value="15">15天</option>
                        <option value="30">30天</option>
                        <option value="-1">永久封禁</option>
                    </select>
                </div>

                <label class="dash-form-label"
                       for="report-handle-note">
                    处理备注
                </label>

                <textarea
                    id="report-handle-note"
                    class="dash-textarea"
                    rows="4"
                    maxlength="500"
                    placeholder="可填写处理原因或备注"
                ></textarea>

                <div id="report-reject-area"
                     style="margin-top:18px;padding-top:18px;border-top:1px solid #e5e7eb;">
                    <button
                        type="button"
                        class="dash-btn danger"
                        id="report-reject-button"
                    >
                        直接驳回举报
                    </button>
                </div>
            `,
            confirmText: '确认处理',
            onConfirm: async mask => {
                const handleType =
                    mask.querySelector('#report-handle-type').value;

                const handleNote =
                    mask.querySelector('#report-handle-note').value.trim();

                if (handleType === 'deduct_score') {
                    const punishScore = Number(
                        mask.querySelector('#report-punish-score').value
                    );

                    if (!Number.isInteger(punishScore) || punishScore <= 0) {
                        showMessage('请输入大于0的整数信用分', 'error');
                        return false;
                    }

                    await patch(
                        `${API.reports}/${report.id}/handle`,
                        {
                            handle_type: 'deduct_score',
                            punish_score: punishScore,
                            ban_days: null,
                            handle_note: handleNote || null
                        }
                    );
                } else {
                    const banDays = Number(
                        mask.querySelector('#report-ban-days').value
                    );

                    await patch(
                        `${API.reports}/${report.id}/handle`,
                        {
                            handle_type: 'ban',
                            punish_score: null,
                            ban_days: banDays,
                            handle_note: handleNote || null
                        }
                    );
                }

                showMessage('举报处理成功');
                await loadModule();
            }
        });

        const typeSelect = $('#report-handle-type', $('#admin-modal-mask'));
        const scoreWrap = $('#report-punish-score-wrap', $('#admin-modal-mask'));
        const banWrap = $('#report-ban-days-wrap', $('#admin-modal-mask'));
        const rejectButton = $('#report-reject-button', $('#admin-modal-mask'));

        typeSelect?.addEventListener('change', () => {
            const isBan = typeSelect.value === 'ban';

            if (scoreWrap) scoreWrap.hidden = isBan;
            if (banWrap) banWrap.hidden = !isBan;
        });

        rejectButton?.addEventListener('click', async () => {
            if (!window.confirm(`确定驳回举报 #${report.id} 吗？`)) {
                return;
            }

            const handleNote =
                $('#report-handle-note', $('#admin-modal-mask'))?.value.trim() ?? '';

            try {
                await patch(
                    `${API.reports}/${report.id}/status`,
                    {
                        status: 'rejected',
                        handle_note: handleNote || null
                    }
                );

                closeModal();
                showMessage('举报已驳回');
                await loadModule();
            } catch (error) {
                showMessage(error.message, 'error');
            }
        });
    }

    /* ==================== 用户反馈 ==================== */

    async function loadFeedbacks() {
        const result = await get(API.feedbacks);

        const data = normalizeList(result.data, 'feedbacks');

        const keyword = state.keyword.trim().toLowerCase();

        const rows = data.rows.filter(row => {
            const text = [
                row.id,
                row.user_id,
                row.username,
                row.email,
                row.content
            ]
                .filter(value => value !== null && value !== undefined)
                .join(' ')
                .toLowerCase();

            return !keyword || text.includes(keyword);
        });

        state.total = rows.length;

        // 搜索后页码可能越界，兜底回到最后一页
        const totalPages = Math.max(
            1,
            Math.ceil(state.total / state.pageSize)
        );

        if (state.page > totalPages) {
            state.page = totalPages;
        }

        const startIndex = (state.page - 1) * state.pageSize;
        const pageRows = rows.slice(
            startIndex,
            startIndex + state.pageSize
        );

        state.rows = pageRows;

        setTable(renderTable([
            {
                title: '反馈ID',
                render: row => `#${escapeHTML(row.id)}`
            },
            {
                title: '反馈人',
                render: row => `
                    <div class="feedback-user">
                        <strong class="feedback-username">
                            ${escapeHTML(row.username ?? '未知用户')}
                        </strong>
                        ${row.email
                            ? `
                                <div class="feedback-user-meta">
                                    ${escapeHTML(row.email)}
                                </div>
                            `
                            : ''
                        }
                        <div class="feedback-user-meta">
                            用户ID：${escapeHTML(row.user_id ?? '—')}
                        </div>
                    </div>
                `
            },
            {
                title: '反馈内容',
                render: row => `
                    <div class="feedback-content">${escapeHTML(row.content ?? '—')}</div>
                `
            },
            {
                title: '提交时间',
                render: row => formatDate(row.created_at)
            }
        ], pageRows));
    }

    /* ==================== 学生认证 ==================== */

    let verificationPreviewUrls = [];

    function revokeVerificationPreviewUrls() {
        verificationPreviewUrls.forEach(url => {
            try {
                URL.revokeObjectURL(url);
            } catch {
                // 忽略无效地址，避免阻止弹窗关闭
            }
        });

        verificationPreviewUrls = [];
    }

    function isVerificationStaleError(message) {
        return /已处理|认证申请不存在|申请用户不存在/.test(
            String(message ?? '')
        );
    }

    function mountVerificationPhoto(container, url, alt) {
        if (!container) return;

        const card = container.closest('.verification-photo-card');
        const stateLabel = card?.querySelector('.verification-photo-state');

        container.innerHTML = `
            <div class="verification-photo-loading">
                正在加载图片...
            </div>
        `;

        if (stateLabel) stateLabel.textContent = '加载中...';

        fetchAdminImage(url)
            .then(blob => {
                // fetchAdminImage 返回的是 Blob，必须先转成临时 object URL 再赋给 img.src
                const objectUrl = URL.createObjectURL(blob);

                if (!container.isConnected) {
                    URL.revokeObjectURL(objectUrl);
                    return;
                }

                verificationPreviewUrls.push(objectUrl);

                const image = document.createElement('img');
                image.className = 'verification-photo-img';
                image.alt = alt;
                image.src = objectUrl;
                image.addEventListener('click', () => {
                    const index = verificationPreviewUrls.indexOf(objectUrl);
                    if (index !== -1) {
                        showImagePreview(verificationPreviewUrls, index);
                    }
                });

                container.replaceChildren(image);

                if (stateLabel) {
                    stateLabel.textContent = '点击图片查看大图';
                }
            })
            .catch(error => {
                if (!container.isConnected) return;

                if (stateLabel) stateLabel.textContent = '加载失败';

                const errorBox = document.createElement('div');
                errorBox.className = 'verification-photo-error';

                const message = document.createElement('p');
                message.textContent = error?.message || '图片加载失败，请稍后重试';

                const retry = document.createElement('button');
                retry.type = 'button';
                retry.className = 'dash-btn small secondary';
                retry.textContent = '重新加载';
                retry.addEventListener('click', () => {
                    mountVerificationPhoto(container, url, alt);
                });

                errorBox.append(message, retry);
                container.replaceChildren(errorBox);
            });
    }

    function showStudentVerificationDetail(row) {
        revokeVerificationPreviewUrls();

        const coverUrl = `${API.studentVerifications}/${encodeURIComponent(row.id)}/images/cover`;
        const firstPageUrl = `${API.studentVerifications}/${encodeURIComponent(row.id)}/images/first_page`;

        const mask = openModal({
            title: `学生认证申请 #${row.id}`,
            width: '920px',
            onClose: revokeVerificationPreviewUrls,
            content: `
                <div class="verification-detail">
                    <section class="verification-section">
                        <h4>申请概览</h4>
                        <dl class="admin-detail-list">
                            <dt>申请状态</dt>
                            <dd>${statusBadge(row.status)}</dd>

                            <dt>申请人</dt>
                            <dd>
                                <strong>${escapeHTML(row.username ?? '未知用户')}</strong>
                                ${row.email
                                    ? `<span class="verification-dd-muted">（${escapeHTML(row.email)}）</span>`
                                    : ''
                                }
                                <div class="verification-dd-muted">
                                    用户ID：${escapeHTML(row.user_id ?? '—')}
                                </div>
                            </dd>

                            <dt>提交时间</dt>
                            <dd>${formatDate(row.created_at)}</dd>

                            <dt>审核时间</dt>
                            <dd>${row.reviewed_at ? formatDate(row.reviewed_at) : '尚未审核'}</dd>

                            <dt>审核管理员</dt>
                            <dd>${row.reviewer_name ? escapeHTML(row.reviewer_name) : '—'}</dd>

                            ${row.status === 'rejected'
                                ? `
                                    <dt>驳回原因</dt>
                                    <dd class="verification-reject-reason">
                                        ${escapeHTML(row.reject_reason ?? '—')}
                                    </dd>
                                `
                                : ''
                            }
                        </dl>
                    </section>

                    <section class="verification-section">
                        <h4>申请信息</h4>
                        <dl class="admin-detail-list">
                            <dt>姓名</dt>
                            <dd>${escapeHTML(row.name ?? '—')}</dd>

                            <dt>学号</dt>
                            <dd>${escapeHTML(row.student_id ?? '—')}</dd>

                            <dt>入学时间</dt>
                            <dd>${escapeHTML(row.enrollment_month ?? '—')}</dd>
                        </dl>
                    </section>

                    <section class="verification-section">
                        <h4>学生证照片</h4>
                        <p class="verification-section-tip">
                            照片仅通过管理员鉴权接口读取，点击图片可查看大图。
                        </p>

                        <div class="verification-photo-grid">
                            <div class="verification-photo-card">
                                <div class="verification-photo-head">
                                    <strong>学生证封面</strong>
                                    <span class="verification-photo-state">加载中...</span>
                                </div>
                                <div
                                    class="verification-photo-body"
                                    data-verification-photo="cover"
                                ></div>
                            </div>

                            <div class="verification-photo-card">
                                <div class="verification-photo-head">
                                    <strong>学生证第一页内容</strong>
                                    <span class="verification-photo-state">加载中...</span>
                                </div>
                                <div
                                    class="verification-photo-body"
                                    data-verification-photo="first_page"
                                ></div>
                            </div>
                        </div>
                    </section>
                </div>
            `
        });

        mountVerificationPhoto(
            mask.querySelector('[data-verification-photo="cover"]'),
            coverUrl,
            '学生证封面'
        );

        mountVerificationPhoto(
            mask.querySelector('[data-verification-photo="first_page"]'),
            firstPageUrl,
            '学生证第一页内容'
        );
    }

    function approveStudentVerification(row) {
        openModal({
            title: '确认通过学生认证',
            width: '540px',
            confirmText: '确认通过',
            content: `
                <div class="verification-confirm">
                    <p>
                        确定通过
                        <strong>${escapeHTML(row.username ?? '未知用户')}</strong>
                        （姓名：${escapeHTML(row.name ?? '—')}）
                        的本校学生认证申请吗？
                    </p>

                    <dl class="admin-detail-list">
                        <dt>申请编号</dt>
                        <dd>#${escapeHTML(row.id)}</dd>
                        <dt>学号</dt>
                        <dd>${escapeHTML(row.student_id ?? '—')}</dd>
                        <dt>入学时间</dt>
                        <dd>${escapeHTML(row.enrollment_month ?? '—')}</dd>
                    </dl>

                    <p class="verification-confirm-tip">
                        通过后，该用户将获得“已认证”标识，发布上限从 10 件提升至 100 件，
                        系统会向申请人邮箱发送审核通过通知。
                    </p>
                </div>
            `,
            onConfirm: async () => {
                try {
                    await post(
                        `${API.studentVerifications}/${encodeURIComponent(row.id)}/approve`,
                        {}
                    );

                    showMessage('已通过该学生的认证申请');
                    await loadModule();
                    return true;
                } catch (error) {
                    const message = error?.message || '操作失败，请稍后重试';
                    showMessage(message, 'error');

                    if (isVerificationStaleError(message)) {
                        closeModal();
                        await loadModule();
                    }

                    return false;
                }
            }
        });
    }

    function rejectStudentVerification(row) {
        const mask = openModal({
            title: '驳回学生认证申请',
            width: '580px',
            confirmText: '确认驳回',
            content: `
                <div class="verification-reject-form">
                    <p>
                        申请人：
                        <strong>${escapeHTML(row.username ?? '未知用户')}</strong>
                        （姓名：${escapeHTML(row.name ?? '—')}，学号：${escapeHTML(row.student_id ?? '—')}）
                    </p>

                    <label class="dash-form-label" for="verification-reject-reason">
                        驳回原因 <span class="verification-required">*</span>
                    </label>

                    <textarea
                        id="verification-reject-reason"
                        class="dash-textarea"
                        rows="5"
                        maxlength="500"
                        placeholder="请填写具体驳回原因，申请人会收到该原因并据此修改后重新提交"
                    ></textarea>

                    <div class="verification-reason-meta">
                        <span>驳回原因必填，最多 500 个字符</span>
                        <span id="verification-reject-count">0 / 500</span>
                    </div>

                    <div
                        id="verification-reject-error"
                        class="verification-form-error"
                        role="alert"
                        hidden
                    ></div>
                </div>
            `,
            onConfirm: async modal => {
                const textarea = modal.querySelector('#verification-reject-reason');
                const errorBox = modal.querySelector('#verification-reject-error');
                const reason = textarea.value.trim();

                const setError = message => {
                    errorBox.textContent = message;
                    errorBox.hidden = !message;
                };

                if (!reason) {
                    setError('请填写驳回原因');
                    textarea.focus();
                    return false;
                }

                if (reason.length > 500) {
                    setError('驳回原因不能超过500个字符');
                    textarea.focus();
                    return false;
                }

                try {
                    await post(
                        `${API.studentVerifications}/${encodeURIComponent(row.id)}/reject`,
                        { reason }
                    );

                    showMessage('已驳回该学生的认证申请');
                    await loadModule();
                    return true;
                } catch (error) {
                    const message = error?.message || '操作失败，请稍后重试';
                    showMessage(message, 'error');

                    if (isVerificationStaleError(message)) {
                        closeModal();
                        await loadModule();
                    } else {
                        setError(message);
                    }

                    return false;
                }
            }
        });

        const textarea = mask.querySelector('#verification-reject-reason');
        const counter = mask.querySelector('#verification-reject-count');
        const errorBox = mask.querySelector('#verification-reject-error');

        textarea?.addEventListener('input', () => {
            if (counter) counter.textContent = `${textarea.value.length} / 500`;
            if (errorBox) errorBox.hidden = true;
        });

        textarea?.focus();
    }

    async function loadStudentVerifications() {
        const statusFilter = ['pending', 'approved', 'rejected'].includes(state.status)
            ? state.status
            : 'pending';

        const result = await get(
            API.studentVerifications + buildQuery({ status: statusFilter })
        );

        const data = normalizeList(result.data, 'verifications');
        const keyword = state.keyword.trim().toLowerCase();

        const rows = data.rows.filter(row => {
            const text = [
                row.id,
                row.user_id,
                row.username,
                row.email,
                row.name,
                row.student_id,
                row.enrollment_month,
                row.status,
                row.reject_reason,
                row.reviewer_name
            ]
                .filter(value => value !== null && value !== undefined)
                .join(' ')
                .toLowerCase();

            return !keyword || text.includes(keyword);
        });

        state.total = rows.length;

        const totalPages = Math.max(
            1,
            Math.ceil(state.total / state.pageSize)
        );

        if (state.page > totalPages) {
            state.page = totalPages;
        }

        const startIndex = (state.page - 1) * state.pageSize;
        const pageRows = rows.slice(
            startIndex,
            startIndex + state.pageSize
        );

        state.rows = pageRows;

        setTable(renderTable([
            {
                title: '申请人',
                render: row => `
                    <div class="verification-applicant">
                        <strong>${escapeHTML(row.username ?? '未知用户')}</strong>
                        ${row.email
                            ? `<span class="verification-applicant-meta">${escapeHTML(row.email)}</span>`
                            : ''
                        }
                        <span class="verification-applicant-meta">
                            用户ID：${escapeHTML(row.user_id ?? '—')}
                        </span>
                    </div>
                `
            },
            {
                title: '申请信息',
                render: row => `
                    <div class="verification-info">
                        <strong>${escapeHTML(row.name ?? '—')}</strong>
                        <span>学号：${escapeHTML(row.student_id ?? '—')}</span>
                        <span>入学：${escapeHTML(row.enrollment_month ?? '—')}</span>
                    </div>
                `
            },
            {
                title: '学生证照片',
                render: () => `
                    <div class="verification-photos-cell">
                        <strong>封面 + 第一页</strong>
                        <span>2 张照片，点击“查看资料”查看</span>
                    </div>
                `
            },
            {
                title: '审核状态',
                render: row => statusBadge(row.status)
            },
            {
                title: '提交时间',
                render: row => formatDate(row.created_at)
            },
            {
                title: '审核信息',
                render: row => {
                    if (row.status === 'pending') {
                        return '<span class="verification-muted">尚未审核</span>';
                    }

                    const parts = [];

                    if (row.reviewed_at) {
                        parts.push(`<span>${formatDate(row.reviewed_at)}</span>`);
                    }

                    if (row.reviewer_name) {
                        parts.push(`<span>审核人：${escapeHTML(row.reviewer_name)}</span>`);
                    }

                    if (row.status === 'rejected' && row.reject_reason) {
                        parts.push(`
                            <span class="verification-reject-reason">
                                驳回原因：${escapeHTML(row.reject_reason)}
                            </span>
                        `);
                    }

                    return `
                        <div class="verification-meta">
                            ${parts.length ? parts.join('') : '<span>—</span>'}
                        </div>
                    `;
                }
            }
        ], pageRows, row => (
            row.status === 'pending'
                ? `
                    ${actionButton('查看资料', 'verification-detail', row.id)}
                    ${actionButton('通过', 'verification-approve', row.id, 'success')}
                    ${actionButton('驳回', 'verification-reject', row.id, 'danger')}
                `
                : actionButton('查看资料', 'verification-detail', row.id)
        )));
    }

    /* ==================== 公告管理 ==================== */

    async function loadAnnouncements() {
        const result = await get(
            API.announcements + buildQuery({
                page: state.page,
                page_size: state.pageSize,
                keyword: state.keyword
            })
        );

        const data = normalizeList(
            result.data,
            'announcements'
        );

        state.rows = data.rows;
        state.total = data.total;

        setTable(renderTable([
            { title: '公告ID', key: 'id' },
            { title: '标题', key: 'title' },
            {
                title: '发布时间',
                render: row => formatDate(row.created_at)
            }
        ], data.rows, row => `
            ${actionButton('查看', 'announcement-detail', row.id)}
            ${actionButton('编辑', 'announcement-edit', row.id)}
            ${actionButton(
            '删除',
            'announcement-delete',
            row.id,
            'danger'
        )}
        `));
    }

    function showAnnouncementModal(announcement = null) {
        const editing = Boolean(announcement);

        openModal({
            title: editing ? '编辑公告' : '发布公告',
            content: `
                <label class="dash-form-label"
                       for="announcement-title">
                    公告标题
                </label>

                <input
                    id="announcement-title"
                    class="dash-input full"
                    maxlength="100"
                    value="${escapeHTML(announcement?.title ?? '')}"
                    placeholder="请输入公告标题"
                >

                <label class="dash-form-label"
                       for="announcement-content">
                    公告内容
                </label>

                <textarea
                    id="announcement-content"
                    class="dash-textarea"
                    rows="8"
                    placeholder="请输入公告内容"
                >${escapeHTML(announcement?.content ?? '')}</textarea>
            `,
            confirmText: editing ? '保存修改' : '发布公告',
            onConfirm: async mask => {
                const title = mask
                    .querySelector('#announcement-title')
                    .value
                    .trim();

                const content = mask
                    .querySelector('#announcement-content')
                    .value
                    .trim();

                if (!title || !content) {
                    showMessage('标题和内容不能为空', 'error');
                    return false;
                }

                if (editing) {
                    await patch(
                        `${API.announcements}/${announcement.id}`,
                        { title, content }
                    );
                } else {
                    await post(API.announcements, {
                        title,
                        content
                    });
                }

                showMessage(editing ? '公告修改成功' : '公告发布成功');

                await loadModule();
            }
        });
    }

    async function deleteAnnouncement(announcement) {
        if (!window.confirm(
            `确定删除公告「${announcement.title}」吗？`
        )) {
            return;
        }

        await del(`${API.announcements}/${announcement.id}`);

        showMessage('公告删除成功');

        await loadModule();
    }

    /* ==================== 校区管理 ==================== */

    async function loadCampuses() {
        const result = await get(API.campuses);

        const data = normalizeList(result.data, 'campuses');

        const keyword = state.keyword.toLowerCase();

        const rows = keyword
            ? data.rows.filter(row => String(row.name ?? '')
                .toLowerCase()
                .includes(keyword))
            : data.rows;

        state.rows = rows;
        state.total = rows.length;

        setTable(renderTable([
            { title: 'ID', key: 'id' },
            { title: '校区名称', key: 'name' },
            { title: '排序', key: 'sort_order' },
            {
                title: '状态',
                render: row => (row.is_active ? '启用' : '停用')
            },
            {
                title: '更新时间',
                render: row => formatDate(row.updated_at)
            }
        ], rows, row => `
            ${actionButton('编辑', 'campus-edit', row.id)}
            ${actionButton('删除', 'campus-delete', row.id, 'danger')}
        `), false);
    }

    function showCampusModal(campus = null) {
        const editing = Boolean(campus);

        openModal({
            title: editing ? '编辑校区' : '新增校区',
            content: `
                <label class="dash-form-label"
                       for="campus-name">
                    校区名称
                </label>

                <input
                    id="campus-name"
                    class="dash-input full"
                    maxlength="50"
                    value="${escapeHTML(campus?.name ?? '')}"
                    placeholder="请输入校区名称"
                >

                <label class="dash-form-label"
                       for="campus-sort">
                    排序值（越小越靠前）
                </label>

                <input
                    id="campus-sort"
                    class="dash-input full"
                    type="number"
                    step="1"
                    value="${Number(campus?.sort_order ?? 0)}"
                >

                <label class="dash-form-label">
                    <input
                        id="campus-active"
                        type="checkbox"
                        ${!campus || campus.is_active ? 'checked' : ''}
                    >
                    启用该校区（停用后前台不再展示）
                </label>
            `,
            confirmText: editing ? '保存修改' : '新增校区',
            onConfirm: async mask => {
                const name = mask
                    .querySelector('#campus-name')
                    .value
                    .trim();

                const sortValue = mask
                    .querySelector('#campus-sort')
                    .value;

                const isActive = mask
                    .querySelector('#campus-active')
                    .checked;

                if (!name) {
                    showMessage('校区名称不能为空', 'error');
                    return false;
                }

                const payload = {
                    name,
                    sort_order: sortValue === ''
                        ? 0
                        : Number(sortValue),
                    is_active: isActive
                };

                if (editing) {
                    await patch(
                        `${API.campuses}/${campus.id}`,
                        payload
                    );
                } else {
                    await post(API.campuses, payload);
                }

                showMessage(editing ? '校区修改成功' : '校区新增成功');

                await loadModule();
            }
        });
    }

    async function deleteCampus(campus) {
        if (!window.confirm(
            `确定删除校区「${campus.name}」吗？`
            + '已被商品或用户使用的校区无法删除，请改为停用。'
        )) {
            return;
        }

        await del(`${API.campuses}/${campus.id}`);

        showMessage('校区删除成功');

        await loadModule();
    }

    /* ==================== 管理员管理 ==================== */

    async function loadAdmins() {
        if (state.admin?.role !== 'super_admin') {
            throw new Error('只有超级管理员可以管理管理员账户');
        }

        const result = await get(API.admins);

        const data = normalizeList(result.data, 'admins');

        const keyword = state.keyword.toLowerCase();

        const rows = data.rows.filter(row => {
            const matchesKeyword =
                !keyword ||
                String(row.username ?? '')
                    .toLowerCase()
                    .includes(keyword);

            const matchesStatus =
                !state.status ||
                row.status === state.status;

            return matchesKeyword && matchesStatus;
        });

        state.rows = rows;
        state.total = rows.length;

        setTable(renderTable([
            { title: 'ID', key: 'id' },
            { title: '用户名', key: 'username' },
            {
                title: '角色',
                render: row => statusBadge(row.role)
            },
            {
                title: '状态',
                render: row => statusBadge(row.status)
            },
            {
                title: '最近登录',
                render: row => formatDate(row.last_login_at)
            },
            {
                title: '创建时间',
                render: row => formatDate(row.created_at)
            }
        ], rows, row => `
            ${actionButton('修改角色', 'admin-role', row.id)}

            ${row.status === 'banned'
                ? actionButton(
                    '解封',
                    'admin-unban',
                    row.id,
                    'success'
                )
                : actionButton(
                    '封禁',
                    'admin-ban',
                    row.id,
                    'danger'
                )
            }
        `), false);
    }

    function showCreateAdminModal() {
        openModal({
            title: '创建管理员',
            content: `
                <label class="dash-form-label"
                       for="new-admin-name">
                    用户名
                </label>

                <input
                    id="new-admin-name"
                    class="dash-input full"
                    maxlength="50"
                    autocomplete="off"
                >

                <label class="dash-form-label"
                       for="new-admin-password">
                    密码
                </label>

                <input
                    id="new-admin-password"
                    class="dash-input full"
                    type="password"
                    autocomplete="new-password"
                >

                <label class="dash-form-label"
                       for="new-admin-role">
                    角色
                </label>

                <select
                    id="new-admin-role"
                    class="dash-select full"
                >
                    <option value="admin">普通管理员</option>
                    <option value="super_admin">超级管理员</option>
                </select>
            `,
            confirmText: '创建',
            onConfirm: async mask => {
                const username = mask
                    .querySelector('#new-admin-name')
                    .value
                    .trim();

                const password = mask
                    .querySelector('#new-admin-password')
                    .value;

                const role = mask
                    .querySelector('#new-admin-role')
                    .value;

                if (!username || !password) {
                    showMessage('用户名和密码不能为空', 'error');
                    return false;
                }

                await post(API.admins, {
                    username,
                    password,
                    role
                });

                showMessage('管理员创建成功');

                await loadModule();
            }
        });
    }

    function showAdminRoleModal(admin) {
        openModal({
            title: `修改管理员角色：${admin.username}`,
            content: `
                <label class="dash-form-label"
                       for="edit-admin-role">
                    管理员角色
                </label>

                <select
                    id="edit-admin-role"
                    class="dash-select full"
                >
                    <option
                        value="admin"
                        ${admin.role === 'admin' ? 'selected' : ''}
                    >普通管理员</option>

                    <option
                        value="super_admin"
                        ${admin.role === 'super_admin' ? 'selected' : ''}
                    >超级管理员</option>
                </select>
            `,
            confirmText: '保存',
            onConfirm: async mask => {
                const role = mask
                    .querySelector('#edit-admin-role')
                    .value;

                await patch(
                    `${API.admins}/${admin.id}/role`,
                    { role }
                );

                showMessage('管理员角色修改成功');

                await loadModule();
            }
        });
    }

    async function changeAdminStatus(admin, status) {
        const action = status === 'banned' ? '封禁' : '解封';

        if (!window.confirm(
            `确定${action}管理员「${admin.username}」吗？`
        )) {
            return;
        }

        await patch(
            `${API.admins}/${admin.id}/status`,
            { status }
        );

        showMessage(`管理员${action}成功`);

        await loadModule();
    }

    /* ==================== 表格操作事件 ==================== */

    async function handleModuleAction(event) {
        const button = event.target.closest('[data-action]');

        if (!button || button.disabled) return;

        const { action, id } = button.dataset;

        const row = state.rows.find(
            item => String(item.id) === String(id)
        );

        if (!row) {
            showMessage('没有找到对应数据，请刷新页面', 'error');
            return;
        }

        button.disabled = true;

        try {
            switch (action) {
                case 'user-detail':
                    showUserDetail(row);
                    break;

                case 'user-ban':
                    await changeUserStatus(row, 'banned');
                    break;

                case 'user-unban':
                    await changeUserStatus(row, 'normal');
                    break;

                case 'product-detail':
                    showProductDetail(row);
                    break;

                case 'product-approve':
                    await reviewProduct(row, 'approved');
                    break;

                case 'product-reject':
                    await reviewProduct(row, 'rejected');
                    break;

                case 'product-off-sale':
                    await forceOffSale(row);
                    break;

                case 'order-detail':
                    await showOrderDetail(row);
                    break;

                case 'report-detail':
                    await showReportDetail(row);
                    break;

                case 'report-resolve':
                    showReportHandleModal(row);
                    break;

                case 'verification-detail':
                    showStudentVerificationDetail(row);
                    break;

                case 'verification-approve':
                    approveStudentVerification(row);
                    break;

                case 'verification-reject':
                    rejectStudentVerification(row);
                    break;

                case 'announcement-detail':
                    openModal({
                        title: row.title ?? '公告详情',
                        content: `
                            <div class="announcement-content">
                                ${escapeHTML(row.content)}
                            </div>
                        `
                    });
                    break;

                case 'announcement-edit':
                    showAnnouncementModal(row);
                    break;

                case 'announcement-delete':
                    await deleteAnnouncement(row);
                    break;

                case 'campus-edit':
                    showCampusModal(row);
                    break;

                case 'campus-delete':
                    await deleteCampus(row);
                    break;

                case 'admin-role':
                    showAdminRoleModal(row);
                    break;

                case 'admin-ban':
                    await changeAdminStatus(row, 'banned');
                    break;

                case 'admin-unban':
                    await changeAdminStatus(row, 'normal');
                    break;

                default:
                    break;
            }
        } catch (error) {
            showMessage(error.message, 'error');
        } finally {
            if (button.isConnected) {
                button.disabled = false;
            }
        }
    }

    /* ==================== 模块切换 ==================== */

    async function loadModule() {
        const view = state.view;

        if (view === 'overview') {
            await loadOverview();
            return;
        }

        const requestId = ++state.requestId;

        state.loading = true;

        const list = $('#dash-list');

        if (list) {
            list.innerHTML = `
                <div class="dash-empty">正在加载...</div>
            `;
        }

        try {
            switch (view) {
                case 'users':
                    await loadUsers();
                    break;

                case 'products':
                    await loadProducts();
                    break;

                case 'orders':
                    await loadOrders();
                    break;

                case 'reports':
                    await loadReports();
                    break;

                case 'feedbacks':
                    await loadFeedbacks();
                    break;

                case 'verifications':
                    await loadStudentVerifications();
                    break;

                case 'announcements':
                    await loadAnnouncements();
                    break;

                case 'campuses':
                    await loadCampuses();
                    break;

                case 'admins':
                    await loadAdmins();
                    break;
            }
        } catch (error) {
            if (requestId !== state.requestId) return;

            const currentList = $('#dash-list');

            if (currentList) {
                currentList.innerHTML = `
                    <div class="dash-empty error">
                        ${escapeHTML(error.message)}
                    </div>
                `;
            }

            showMessage(error.message, 'error');
        } finally {
            if (requestId === state.requestId) {
                state.loading = false;
            }
        }
    }

    /* ==================== 日志查看 ==================== */

    function formatFileSize(bytes) {
        if (bytes === null || bytes === undefined || bytes === '') return '—';
        const size = Number(bytes);

        if (!Number.isFinite(size) || size < 0) return '—';
        if (size < 1024) return `${size} B`;
        if (size < 1024 * 1024) return `${(size / 1024).toFixed(2)} KB`;
        if (size < 1024 * 1024 * 1024) {
            return `${(size / (1024 * 1024)).toFixed(2)} MB`;
        }

        return `${(size / (1024 * 1024 * 1024)).toFixed(2)} GB`;
    }

    function installLogStyles() {
        if ($('#admin-log-styles')) return;

        const style = document.createElement('style');
        style.id = 'admin-log-styles';
        style.textContent = `
            .log-file-description {
                margin: 6px 0 18px;
                color: #8f8a82;
                font-size: 14px;
            }

            .log-file-row {
                cursor: pointer;
                transition: background-color .15s ease;
            }

            .log-file-row:hover {
                background: #efedea;
            }

            .log-file-name {
                display: inline-flex;
                align-items: center;
                gap: 8px;
                font-family: inherit;
                font-weight: 500;
            }

            .log-viewer-meta {
                display: flex;
                flex-wrap: wrap;
                gap: 10px;
                margin-bottom: 14px;
                padding: 12px;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
                background: #f7f6f3;
                color: #37352f;
                font-size: 13px;
            }

            .log-viewer-meta span {
                padding-right: 12px;
                border-right: 1px solid #e9e7e4;
            }

            .log-viewer-meta span:last-child {
                border-right: 0;
            }

            .log-content-viewer {
                width: 100%;
                max-height: 70vh;
                min-height: 360px;
                box-sizing: border-box;
                margin: 0;
                padding: 16px;
                overflow: auto;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
                background: #fff;
                color: #37352f;
                font-family: Consolas, Monaco, "Courier New", monospace;
                font-size: 13px;
                line-height: 1.6;
                white-space: pre-wrap;
                word-break: break-word;
            }

            @media (max-width: 768px) {
                .log-viewer-meta {
                    flex-direction: column;
                    gap: 6px;
                }

                .log-viewer-meta span {
                    padding-right: 0;
                    border-right: 0;
                }

                .log-content-viewer {
                    min-height: 280px;
                    max-height: 65vh;
                    font-size: 12px;
                }
            }
        `;

        document.head.appendChild(style);
    }

    async function openLogFile(key) {
        try {
            const url = `${API.logContent}?key=${encodeURIComponent(key)}&lines=5000`;
            const result = await get(url);
            const data = result.data ?? {};

            installLogStyles();

            openModal({
                title: data.name || key,
                width: '1100px',
                content: `
                    <div class="log-viewer-meta">
                        <span>来源：${data.source === 'server'
                            ? (data.via === 'journalctl'
                                ? 'Linux 服务器 · journalctl'
                                : 'Linux 服务器')
                            : '应用日志'}</span>
                        ${data.path
                            ? `<span>文件：${escapeHTML(data.path)}</span>`
                            : ''}
                        <span>文件大小：${escapeHTML(formatFileSize(data.size))}</span>
                        <span>总行数：${escapeHTML(data.total_lines ?? 0)}</span>
                        <span>当前显示：${escapeHTML(data.show_lines ?? 0)} 行</span>
                        <span>最后修改：${escapeHTML(formatDate(data.modified_at))}</span>
                    </div>
                    ${String(data.content ?? '').trim()
                        ? `<pre class="log-content-viewer">${escapeHTML(data.content ?? '')}</pre>`
                        : '<div class="dash-empty">该日志暂无内容（文件为空，或 journal 中没有匹配记录）</div>'}
                `
            });
        } catch (error) {
            showMessage(`打开日志失败：${error.message}`, 'error');
        }
    }

    async function loadLogs() {
        const content = $('#dashboard-content');
        if (!content) return;

        installLogStyles();

        content.innerHTML = `
            <div class="dash-panel">
                <div class="dash-panel-header">
                    <div>
                        <h3>应用日志</h3>
                        <p class="log-file-description">后端 FastAPI 运行日志，双击文件查看内容</p>
                    </div>
                </div>
                <div id="app-log-list">
                    <div class="dash-empty">正在加载日志文件...</div>
                </div>
            </div>

            <div class="dash-panel notion-log-panel">
                <div class="dash-panel-header">
                    <div>
                        <h3>服务器日志（Linux）</h3>
                        <p class="log-file-description">
                            系统日志读取 /var/log/syslog（Alibaba Cloud Linux / RHEL 系读取 /var/log/messages），认证日志读取 /var/log/auth.log 或 /var/log/secure；文件为空或不存在时自动改用 journalctl 兜底。
                        </p>
                    </div>
                </div>
                <div id="server-log-list">
                    <div class="dash-empty">正在加载服务器日志...</div>
                </div>
            </div>
        `;

        const renderFiles = (files, emptyText) => {
            if (!files.length) {
                return `<div class="dash-empty">${escapeHTML(emptyText)}</div>`;
            }
            return `
                <div class="table-wrap">
                    <table class="dash-table">
                        <thead>
                            <tr>
                                <th>文件名</th>
                                <th>文件大小</th>
                                <th>最后修改时间</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${files.map(file => `
                                <tr
                                    class="log-file-row"
                                    data-log-key="${escapeHTML(file.key || '')}"
                                    title="双击打开日志"
                                >
                                    <td>
                                        <span class="log-file-name">${escapeHTML(file.name)}</span>
                                    </td>
                                    <td>${escapeHTML(formatFileSize(file.size))}</td>
                                    <td>${escapeHTML(formatDate(file.modified_at))}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            `;
        };

        try {
            const result = await get(API.logs);
            const files = Array.isArray(result.data) ? result.data : [];
            const appList = $('#app-log-list');
            const serverList = $('#server-log-list');

            if (appList) {
                appList.innerHTML = renderFiles(
                    files.filter(file => file.source !== 'server'),
                    '暂无应用日志文件'
                );
            }

            if (serverList) {
                serverList.innerHTML = renderFiles(
                    files.filter(file => file.source === 'server'),
                            '未找到可访问的服务器日志（需存在 /var/log/syslog、/var/log/messages 等文件，或后端用户有 journalctl 读取权限）'
                );
            }

            $$('.log-file-row').forEach(row => {
                row.addEventListener('dblclick', () => {
                    const key = row.dataset.logKey;
                    if (key) openLogFile(key);
                });
            });
        } catch (error) {
            [$('#app-log-list'), $('#server-log-list')].forEach(list => {
                if (list) list.innerHTML = `
                    <div class="dash-empty error">
                        ${escapeHTML(error.message)}
                    </div>
                `;
            });
        }
    }

    async function showView(view) {
        if (!MODULES[view]) return;

        if (
            (view === 'admins' || view === 'system' || view === 'logs') &&
            state.admin?.role !== 'super_admin'
        ) {
            showMessage(`无权访问${MODULES[view].title}`, 'error');
            return;
        }

        // 离开服务器状态页时停止自动刷新
        stopSystemTimer();

        state.view = view;
        state.page = 1;
        state.total = 0;
        state.keyword = '';
        state.status = '';
        state.rows = [];

        // 学生认证默认查看待审核队列
        if (view === 'verifications') {
            state.status = 'pending';
        }

        // 使旧请求失效
        state.requestId++;

        $$('.nav-item').forEach(button => {
            button.classList.toggle(
                'active',
                button.dataset.view === view
            );
        });

        const overview = $('#overview');
        const moduleView = $('#module-view');

        overview?.classList.toggle(
            'active',
            view === 'overview'
        );

        moduleView?.classList.toggle(
            'active',
            view !== 'overview'
        );

        if (overview) {
            overview.hidden = view !== 'overview';
        }

        if (moduleView) {
            moduleView.hidden = view === 'overview';
        }

        if ($('#page-title')) {
            $('#page-title').textContent =
                MODULES[view].title;
        }

        if (view === 'overview') {
            await loadOverview();
            return;
        }

        if ($('#module-title')) {
            $('#module-title').textContent =
                MODULES[view].title;
        }

        if ($('#module-icon')) {
            $('#module-icon').textContent =
                MODULES[view].icon;
        }

        if ($('#module-description')) {
            $('#module-description').textContent = '';
        }

        let content = $('#dashboard-content');

        if (!content) {
            content = document.createElement('div');
            content.id = 'dashboard-content';

            moduleView.appendChild(content);
        }

        if (view === 'system') {
            await loadSystem();

            if (window.innerWidth <= 768) {
                document.body.classList.remove('sidebar-open');
            }

            return;
        }

        if (view === 'logs') {
            await loadLogs();

            if (window.innerWidth <= 768) {
                document.body.classList.remove('sidebar-open');
            }

            return;
        }

        const configs = {
            users: {
                title: '平台用户',
                placeholder: '搜索用户名、邮箱或学号',
                filters: [
                    { value: '', label: '全部状态' },
                    { value: 'normal', label: '正常' },
                    { value: 'banned', label: '已封禁' }
                ]
            },

            products: {
                title: '商品审核',
                placeholder: '搜索商品名称',
                filters: [
                    { value: '', label: '全部审核状态' },
                    { value: 'pending', label: '待审核' },
                    { value: 'approved', label: '已通过' },
                    { value: 'rejected', label: '已拒绝' }
                ]
            },

            orders: {
                title: '平台订单',
                placeholder: '搜索订单',
                filters: [
                    { value: '', label: '全部状态' },
                    { value: 'pending', label: '待处理' },
                    { value: 'received', label: '已收货' },
                    { value: 'completed', label: '已完成' },
                    { value: 'cancelled', label: '已取消' }
                ]
            },

            reports: {
                title: '举报处理',
                placeholder: '搜索举报',
                filters: [
                    { value: '', label: '全部状态' },
                    { value: 'pending', label: '待处理' },
                    { value: 'resolved', label: '已处理' },
                    { value: 'rejected', label: '已驳回' }
                ]
            },

            feedbacks: {
                title: '用户反馈',
                placeholder: '搜索反馈ID、用户ID、用户名、邮箱或反馈内容'
            },

            verifications: {
                title: '学生认证',
                placeholder: '搜索姓名、学号、用户名、邮箱或申请ID',
                filters: [
                    { value: 'pending', label: '待审核' },
                    { value: 'approved', label: '已通过' },
                    { value: 'rejected', label: '已驳回' }
                ]
            },

            announcements: {
                title: '公告管理',
                placeholder: '搜索公告标题',
                createLabel: '发布公告'
            },

            campuses: {
                title: '校区管理',
                placeholder: '搜索校区名称',
                createLabel: '新增校区'
            },

            admins: {
                title: '管理员账户',
                placeholder: '搜索管理员用户名',
                filters: [
                    { value: '', label: '全部状态' },
                    { value: 'normal', label: '正常' },
                    { value: 'banned', label: '已封禁' }
                ],
                createLabel: '创建管理员'
            }
        };

        renderModuleShell(configs[view]);

        await loadModule();

        if (window.innerWidth <= 768) {
            document.body.classList.remove('sidebar-open');
        }
    }

    /* ==================== 动态样式 ==================== */

    function installStyles() {
        if ($('#admin-dashboard-extra-styles')) return;

        const style = document.createElement('style');

        style.id = 'admin-dashboard-extra-styles';

        style.textContent = `
            [hidden] {
                display: none !important;
            }

            #dashboard-content {
                width: 100%;
                margin-top: 20px;
            }

            .dash-panel {
                background: #fff;
                border: 1px solid #e5e7eb;
                border-radius: 14px;
                padding: 20px;
            }

            .dash-panel-header {
                margin-bottom: 18px;
            }

            .dash-panel-header h3 {
                margin: 0;
                font-size: 19px;
            }

            .dash-toolbar {
                display: flex;
                flex-wrap: wrap;
                align-items: center;
                gap: 10px;
                margin-bottom: 20px;
            }

            .dash-input,
            .dash-select,
            .dash-textarea {
                box-sizing: border-box;
                padding: 10px 12px;
                border: 1px solid #d1d5db;
                border-radius: 8px;
                background: #fff;
                color: #111827;
                font: inherit;
            }

            .dash-input {
                min-width: 220px;
                flex: 1;
            }

            .dash-input.full,
            .dash-select.full {
                display: block;
                width: 100%;
                margin-bottom: 16px;
            }

            .dash-textarea {
                display: block;
                width: 100%;
                resize: vertical;
                margin-bottom: 16px;
            }

            .dash-form-label {
                display: block;
                font-weight: 600;
                margin: 14px 0 8px;
            }

            .dash-btn {
                display: inline-flex;
                align-items: center;
                justify-content: center;
                gap: 5px;
                padding: 9px 14px;
                border: 1px solid #d1d5db;
                border-radius: 8px;
                background: #fff;
                color: #374151;
                font: inherit;
                cursor: pointer;
                white-space: nowrap;
            }

            .dash-btn.small {
                padding: 6px 10px;
                font-size: 12px;
            }

            .dash-btn.primary {
                color: #fff;
                background: #2563eb;
                border-color: #2563eb;
            }

            .dash-btn.success {
                color: #15803d;
                background: #f0fdf4;
                border-color: #bbf7d0;
            }

            .dash-btn.danger {
                color: #dc2626;
                background: #fef2f2;
                border-color: #fecaca;
            }

            .dash-btn:disabled {
                opacity: .5;
                cursor: not-allowed;
            }

            .dash-table-wrap {
                width: 100%;
                overflow-x: auto;
            }

            .dash-table {
                width: 100%;
                border-collapse: collapse;
                text-align: left;
                font-size: 14px;
            }

            .dash-table th,
            .dash-table td {
                padding: 13px 12px;
                border-bottom: 1px solid #e5e7eb;
                vertical-align: middle;
            }

            .dash-table th {
                background: #f9fafb;
                color: #6b7280;
                font-weight: 600;
                white-space: nowrap;
            }

            .dash-table tbody tr:hover {
                background: #f9fafb;
            }

            .dash-actions {
                display: flex;
                flex-wrap: wrap;
                gap: 6px;
                min-width: 160px;
            }

            .dash-badge {
                display: inline-block;
                padding: 4px 9px;
                border-radius: 20px;
                font-size: 12px;
                background: #f3f4f6;
                color: #4b5563;
                white-space: nowrap;
            }

            .dash-badge[data-status="approved"],
            .dash-badge[data-status="normal"],
            .dash-badge[data-status="on_sale"],
            .dash-badge[data-status="resolved"] {
                background: #dcfce7;
                color: #166534;
            }

            .dash-badge[data-status="pending"] {
                background: #fef3c7;
                color: #92400e;
            }

            .dash-badge[data-status="rejected"],
            .dash-badge[data-status="banned"],
            .dash-badge[data-status="off_sale"] {
                background: #fee2e2;
                color: #991b1b;
            }

            .dash-pagination {
                display: flex;
                justify-content: space-between;
                align-items: center;
                flex-wrap: wrap;
                gap: 12px;
                margin-top: 20px;
                font-size: 13px;
                color: #6b7280;
            }

            .dash-pagination > div {
                display: flex;
                gap: 8px;
            }

            .dash-empty {
                padding: 45px 20px;
                text-align: center;
                color: #6b7280;
            }

            .dash-empty.error {
                color: #dc2626;
            }

            .admin-stat-grid {
                display: grid;
                grid-template-columns: repeat(
                    auto-fit,
                    minmax(180px, 1fr)
                );
                gap: 16px;
            }

            .admin-stat-card {
                display: flex;
                flex-direction: column;
                gap: 14px;
                padding: 24px;
                background: #fff;
                border: 1px solid #e5e7eb;
                border-radius: 14px;
            }

            .admin-stat-card span {
                color: #6b7280;
            }

            .admin-stat-card strong {
                font-size: 30px;
            }

            /* 商品列表主图 */

            .product-image-button {
                display: block;
                width: 76px;
                height: 76px;
                padding: 0;
                overflow: hidden;
                border: 0;
                border-radius: 9px;
                background: #f3f4f6;
                cursor: pointer;
                color: #9ca3af;
                font-size: 11px;
            }

            .product-thumbnail {
                display: block;
                width: 100%;
                height: 100%;
                object-fit: cover;
                transition: transform .2s;
            }

            .product-image-button:hover .product-thumbnail {
                transform: scale(1.08);
            }

            .product-no-image {
                display: flex;
                align-items: center;
                justify-content: center;
                width: 76px;
                height: 76px;
                border-radius: 9px;
                background: #f3f4f6;
                color: #9ca3af;
                font-size: 12px;
            }

            /* 商品详情全部图片 */

            .product-section-title {
                margin: 0 0 14px;
                font-size: 16px;
            }

            .product-detail-gallery {
                display: grid;
                grid-template-columns: repeat(
                    auto-fill,
                    minmax(135px, 1fr)
                );
                gap: 12px;
                margin-bottom: 28px;
            }

            .product-gallery-item {
                display: block;
                padding: 0;
                overflow: hidden;
                aspect-ratio: 1;
                border: 1px solid #e5e7eb;
                border-radius: 10px;
                background: #f9fafb;
                cursor: zoom-in;
            }

            .product-gallery-item img {
                display: block;
                width: 100%;
                height: 100%;
                object-fit: cover;
                transition: transform .2s;
            }

            .product-gallery-item:hover img {
                transform: scale(1.05);
            }

            .product-empty-gallery {
                padding: 45px;
                margin-bottom: 25px;
                text-align: center;
                border: 1px dashed #d1d5db;
                border-radius: 10px;
                color: #9ca3af;
            }

            /* 弹窗 */

            .admin-modal-mask {
                position: fixed;
                inset: 0;
                z-index: 9998;
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 20px;
                background: rgba(15, 23, 42, .55);
            }

            .admin-modal {
                width: 100%;
                max-height: 90vh;
                display: flex;
                flex-direction: column;
                overflow: hidden;
                background: #fff;
                border-radius: 16px;
                box-shadow: 0 20px 60px rgba(0,0,0,.2);
            }

            .admin-modal-header {
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 18px 22px;
                border-bottom: 1px solid #e5e7eb;
            }

            .admin-modal-header h3 {
                margin: 0;
                font-size: 19px;
            }

            .admin-modal-close {
                border: 0;
                background: transparent;
                color: #6b7280;
                font-size: 28px;
                cursor: pointer;
            }

            .admin-modal-body {
                padding: 22px;
                overflow-y: auto;
            }

            .admin-modal-footer {
                display: flex;
                justify-content: flex-end;
                gap: 10px;
                padding: 16px 22px;
                border-top: 1px solid #e5e7eb;
            }

            .admin-detail-list {
                display: grid;
                grid-template-columns: 110px minmax(0, 1fr);
                gap: 14px 18px;
                margin: 0;
                font-size: 14px;
            }

            .admin-detail-list dt {
                color: #6b7280;
            }

            .admin-detail-list dd {
                min-width: 0;
                margin: 0;
                color: #111827;
                white-space: pre-wrap;
                overflow-wrap: anywhere;
            }

            .announcement-content {
                white-space: pre-wrap;
                overflow-wrap: anywhere;
                line-height: 1.8;
            }

            /* 全屏图片预览 */

            .product-image-preview {
                position: fixed;
                inset: 0;
                z-index: 10000;
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 18px;
                padding: 30px;
                background: rgba(0, 0, 0, .93);
            }

            .preview-close {
                position: absolute;
                top: 18px;
                right: 25px;
                border: 0;
                background: transparent;
                color: white;
                font-size: 38px;
                cursor: pointer;
            }

            .preview-arrow {
                flex-shrink: 0;
                border: 0;
                background: rgba(255,255,255,.15);
                color: white;
                width: 44px;
                height: 56px;
                border-radius: 8px;
                font-size: 36px;
                cursor: pointer;
            }

            .preview-main {
                display: flex;
                flex-direction: column;
                align-items: center;
                gap: 14px;
                min-width: 0;
            }

            .preview-main img {
                display: block;
                max-width: min(80vw, 1100px);
                max-height: 75vh;
                object-fit: contain;
            }

            .preview-counter {
                color: #fff;
            }

            .preview-original {
                color: #93c5fd;
                text-decoration: none;
            }

            /* 提示消息 */

            #admin-toast-container {
                position: fixed;
                z-index: 11000;
                top: 22px;
                right: 22px;
                display: flex;
                flex-direction: column;
                gap: 10px;
            }

            .admin-toast {
                padding: 12px 18px;
                border-radius: 9px;
                background: #15803d;
                color: #fff;
                box-shadow: 0 8px 25px rgba(0,0,0,.15);
            }

            .admin-toast.error {
                background: #dc2626;
            }

            @media (max-width: 768px) {
                .dash-panel {
                    padding: 14px;
                }

                .dash-input,
                .dash-select {
                    width: 100%;
                    min-width: 0;
                }

                .admin-modal-mask {
                    padding: 10px;
                }

                .admin-modal-body {
                    padding: 16px;
                }

                .product-detail-gallery {
                    grid-template-columns: repeat(2, 1fr);
                }

                .product-image-preview {
                    gap: 5px;
                    padding: 10px;
                }

                .preview-arrow {
                    width: 30px;
                    height: 45px;
                    font-size: 25px;
                }

                .preview-main img {
                    max-width: 75vw;
                }
            }

            /* ==================== Notion 风格覆盖 ==================== */

            .dash-panel {
                background: #fff;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
                padding: 16px;
                box-shadow: none;
            }

            .dash-panel + .dash-panel {
                margin-top: 16px;
            }

            .dash-panel-header {
                margin-bottom: 12px;
            }

            .dash-panel-header h3 {
                font-size: 18px;
                font-weight: 600;
                margin: 0;
            }

            .dash-toolbar {
                gap: 8px;
                margin-bottom: 12px;
            }

            .dash-input,
            .dash-select,
            .dash-textarea {
                padding: 6px 8px;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
                background: #fff;
                color: #37352f;
                outline: none;
            }

            .dash-input:focus,
            .dash-select:focus,
            .dash-textarea:focus {
                border-color: #2eaadc;
            }

            .dash-form-label {
                font-weight: 500;
                font-size: 13px;
                margin: 12px 0 6px;
            }

            .dash-btn {
                padding: 4px 8px;
                border: 1px solid transparent;
                border-radius: 4px;
                background: transparent;
                color: #37352f;
                font-size: 13px;
                font-weight: 500;
                transition: background-color .15s ease;
                box-shadow: none;
            }

            .dash-btn:hover {
                background: #efedea;
            }

            .dash-btn:active {
                background: #e3e1db;
            }

            .dash-btn.primary {
                background: #2eaadc;
                border-color: #2eaadc;
                color: #fff;
            }

            .dash-btn.primary:hover {
                background: #2496c4;
            }

            .dash-btn.secondary {
                border-color: #e9e7e4;
                background: transparent;
                color: #37352f;
            }

            .dash-btn.success {
                border-color: #e9e7e4;
                background: transparent;
                color: #37352f;
            }

            .dash-btn.danger {
                border-color: #e9e7e4;
                background: transparent;
                color: #eb5757;
            }

            .dash-table {
                font-size: 14px;
            }

            .dash-table th,
            .dash-table td {
                padding: 8px;
                border-bottom: 1px solid #e9e7e4;
            }

            .dash-table th {
                background: transparent;
                color: #7a756d;
                font-size: 12px;
                font-weight: 500;
                letter-spacing: .02em;
            }

            .dash-table tbody tr:hover {
                background: #f7f6f3;
            }

            .dash-badge {
                padding: 2px 8px;
                border-radius: 999px;
                background: #efedea;
                color: #37352f;
                font-size: 12px;
            }

            .dash-badge[data-status="approved"],
            .dash-badge[data-status="normal"],
            .dash-badge[data-status="on_sale"],
            .dash-badge[data-status="resolved"] {
                background: #efedea;
                color: #37352f;
            }

            .dash-badge[data-status="pending"] {
                background: #f7f0dc;
                color: #8a641a;
            }

            .dash-badge[data-status="rejected"],
            .dash-badge[data-status="banned"],
            .dash-badge[data-status="off_sale"] {
                background: #fbe9e9;
                color: #b23b3b;
            }

            .dash-pagination {
                margin-top: 12px;
                color: #7a756d;
                font-size: 12px;
            }

            .dash-empty {
                padding: 32px 16px;
                color: #8f8a82;
            }

            .dash-empty.error {
                color: #eb5757;
            }

            .feedback-user {
                display: flex;
                flex-direction: column;
                gap: 2px;
                min-width: 120px;
            }

            .feedback-username {
                color: #37352f;
                font-weight: 600;
                word-break: break-word;
            }

            .feedback-user-meta {
                color: #8f8a82;
                font-size: 12px;
                word-break: break-word;
            }

            .feedback-content {
                min-width: 240px;
                max-width: 640px;
                white-space: pre-wrap;
                word-break: break-word;
                overflow-wrap: anywhere;
                line-height: 1.6;
                color: #37352f;
            }

            .notion-section {
                margin-bottom: 32px;
            }

            .notion-section:last-child {
                margin-bottom: 0;
            }

            .notion-section-head {
                margin-bottom: 10px;
            }

            .notion-section-head h3 {
                margin: 0;
                font-size: 18px;
                font-weight: 600;
            }

            .notion-section-head p {
                margin: 4px 0 0;
                color: #8f8a82;
                font-size: 12px;
            }

            .notion-card-grid {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
                gap: 8px;
            }

            .notion-card {
                display: flex;
                flex-direction: column;
                gap: 6px;
                padding: 12px 14px;
                background: #fff;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
            }

            .notion-card span {
                color: #7a756d;
                font-size: 12px;
            }

            .notion-card strong {
                font-size: 22px;
                font-weight: 600;
                line-height: 1.2;
            }

            .notion-growth {
                display: flex;
                align-items: flex-end;
                gap: 8px;
                height: 160px;
                padding: 12px 16px;
                background: #fff;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
            }

            .notion-growth-col {
                flex: 1;
                min-width: 0;
                height: 100%;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: flex-end;
                gap: 4px;
            }

            .notion-growth-bar-wrap {
                flex: 1;
                width: 100%;
                display: flex;
                align-items: flex-end;
                justify-content: center;
            }

            .notion-growth-bar {
                width: 60%;
                max-width: 36px;
                background: #37352f;
                border-radius: 2px 2px 0 0;
            }

            .notion-growth-col b {
                font-size: 11px;
                font-weight: 500;
            }

            .notion-growth-col span {
                font-size: 11px;
                color: #8f8a82;
            }

            .notion-log-panel {
                margin-top: 16px;
            }

            .admin-stat-grid {
                gap: 8px;
            }

            .admin-stat-card {
                padding: 12px 14px;
                background: #fff;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
                gap: 6px;
            }

            .admin-stat-card span {
                color: #7a756d;
                font-size: 12px;
            }

            .admin-stat-card strong {
                font-size: 22px;
                font-weight: 600;
            }

            .admin-modal-mask {
                background: rgba(55, 53, 47, .18);
            }

            .admin-modal {
                background: #fff;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
                box-shadow: 0 8px 24px rgba(15, 15, 15, .12);
            }

            .admin-modal-header {
                border-bottom: 1px solid #e9e7e4;
            }

            .admin-modal-header h3 {
                font-size: 16px;
                font-weight: 600;
            }

            .admin-modal-footer {
                border-top: 1px solid #e9e7e4;
            }

            .admin-detail-list dt {
                color: #8f8a82;
            }

            .admin-detail-list dd {
                color: #37352f;
            }

            .sys-panel,
            .sys-card {
                background: #fff;
                border: 1px solid #e9e7e4;
                border-radius: 4px;
                box-shadow: none;
            }

            .sys-card strong,
            .sys-panel h4,
            .sys-chart-head strong {
                color: #37352f;
            }

            .sys-card span,
            .sys-card small,
            .sys-legend small,
            .sys-axis,
            .sys-toolbar label {
                color: #7a756d;
            }

            .sys-grid {
                stroke: #e9e7e4;
            }

            /* ==================== 学生认证 ==================== */

            .verification-applicant,
            .verification-info,
            .verification-meta {
                display: flex;
                flex-direction: column;
                gap: 3px;
                min-width: 128px;
            }

            .verification-applicant strong,
            .verification-info strong {
                color: #37352f;
                font-weight: 600;
                word-break: break-word;
            }

            .verification-applicant-meta,
            .verification-info span,
            .verification-meta span {
                color: #7a756d;
                font-size: 12px;
                line-height: 1.5;
                overflow-wrap: anywhere;
            }

            .verification-photos-cell {
                display: flex;
                flex-direction: column;
                gap: 3px;
                min-width: 150px;
            }

            .verification-photos-cell strong {
                color: #37352f;
                font-size: 13px;
                font-weight: 500;
            }

            .verification-photos-cell span {
                color: #8f8a82;
                font-size: 12px;
            }

            .verification-meta {
                min-width: 150px;
                max-width: 230px;
            }

            .verification-muted {
                color: #8f8a82;
                font-size: 12px;
            }

            .verification-reject-reason {
                color: #b42318 !important;
                white-space: pre-wrap;
                overflow-wrap: anywhere;
            }

            .verification-detail {
                display: flex;
                flex-direction: column;
                gap: 20px;
            }

            .verification-section h4 {
                margin: 0 0 12px;
                color: #37352f;
                font-size: 15px;
                font-weight: 600;
            }

            .verification-section + .verification-section {
                padding-top: 18px;
                border-top: 1px solid #eeece9;
            }

            .verification-section-tip {
                margin: -4px 0 12px;
                color: #8f8a82;
                font-size: 12px;
                line-height: 1.6;
            }

            .verification-dd-muted {
                color: #7a756d;
                font-size: 12px;
                line-height: 1.6;
            }

            .verification-photo-grid {
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 14px;
            }

            .verification-photo-card {
                display: flex;
                flex-direction: column;
                gap: 10px;
                min-width: 0;
                padding: 12px;
                background: #faf9f7;
                border: 1px solid #e9e7e4;
                border-radius: 10px;
            }

            .verification-photo-head {
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 8px;
                font-size: 13px;
            }

            .verification-photo-head strong {
                color: #37352f;
                font-weight: 600;
            }

            .verification-photo-state {
                color: #8f8a82;
                font-size: 12px;
                white-space: nowrap;
            }

            .verification-photo-body {
                display: flex;
                align-items: center;
                justify-content: center;
                min-height: 250px;
                overflow: hidden;
                background: #fff;
                border: 1px dashed #e0ddd7;
                border-radius: 8px;
            }

            .verification-photo-loading {
                padding: 24px;
                color: #8f8a82;
                font-size: 13px;
                text-align: center;
            }

            .verification-photo-img {
                display: block;
                width: auto;
                height: auto;
                max-width: 100%;
                max-height: 400px;
                object-fit: contain;
                cursor: zoom-in;
                background: #fff;
            }

            .verification-photo-error {
                display: flex;
                flex-direction: column;
                align-items: center;
                gap: 10px;
                padding: 20px;
                color: #b42318;
                font-size: 13px;
                text-align: center;
            }

            .verification-photo-error p {
                margin: 0;
                line-height: 1.6;
                overflow-wrap: anywhere;
            }

            .verification-confirm p {
                margin: 0 0 12px;
                color: #37352f;
                line-height: 1.7;
            }

            .verification-confirm .admin-detail-list {
                margin: 14px 0;
                padding: 14px;
                background: #faf9f7;
                border-radius: 8px;
            }

            .verification-confirm .verification-confirm-tip {
                margin: 0;
                padding: 10px 12px;
                color: #9a3412;
                font-size: 13px;
                line-height: 1.7;
                background: #fff7ed;
                border-radius: 8px;
            }

            .verification-reject-form {
                display: flex;
                flex-direction: column;
                gap: 8px;
            }

            .verification-reject-form > p {
                margin: 0 0 8px;
                color: #37352f;
                line-height: 1.7;
                overflow-wrap: anywhere;
            }

            .verification-required {
                color: #dc2626;
            }

            .verification-reason-meta {
                display: flex;
                justify-content: space-between;
                gap: 12px;
                margin-top: 2px;
                color: #8f8a82;
                font-size: 12px;
                line-height: 1.5;
            }

            .verification-form-error {
                margin-top: 4px;
                padding: 9px 12px;
                color: #b42318;
                font-size: 13px;
                line-height: 1.6;
                overflow-wrap: anywhere;
                background: #fef2f2;
                border-radius: 8px;
            }

            @media (max-width: 720px) {
                .verification-photo-grid {
                    grid-template-columns: 1fr;
                }

                .verification-photo-body {
                    min-height: 180px;
                }

                .verification-reason-meta {
                    flex-wrap: wrap;
                }
            }
        `;

        document.head.appendChild(style);
    }

    /* ==================== 初始化 ==================== */

    async function init() {
        installStyles();

        $('#logout')?.addEventListener('click', logout);

        $('#menu-toggle')?.addEventListener('click', () => {
            document.body.classList.toggle('sidebar-open');
        });

        $('#overlay')?.addEventListener('click', () => {
            document.body.classList.remove('sidebar-open');
        });

        $$('.nav-item[data-view]').forEach(button => {
            button.addEventListener('click', () => {
                showView(button.dataset.view);
            });
        });

        $$('[data-jump]').forEach(button => {
            button.addEventListener('click', () => {
                showView(button.dataset.jump);
            });
        });

        const verified = await verifyAdmin();

        if (!verified) return;

        await showView('overview');
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
