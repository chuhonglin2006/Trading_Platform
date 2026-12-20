<template>
  <div class="my-products-page">

    <!-- ==================== 顶部用户信息 ==================== -->
    <section class="user-header">

      <div class="user-info">

        <div class="avatar-block">

          <UserAvatar
            :user="currentUser"
            :name="userName"
            :size="70"
          />

          <input
            ref="avatarInput"
            class="avatar-file-input"
            type="file"
            accept="image/jpeg,image/png,image/webp,image/gif"
            tabindex="-1"
            aria-hidden="true"
            @change="handleAvatarFileChange"
          />

          <div class="avatar-actions">

            <button
              ref="avatarTrigger"
              type="button"
              class="avatar-action-btn"
              :disabled="avatarBusy"
              @click="openAvatarPicker"
            >
              {{ avatarProcessing ? '处理中...' : '更换头像' }}
            </button>

            <button
              v-if="hasCustomAvatar"
              type="button"
              class="avatar-action-btn avatar-remove-btn"
              :disabled="avatarBusy"
              @click="handleRemoveAvatar"
            >
              {{ avatarRemoving ? '移除中...' : '移除头像' }}
            </button>

          </div>

        </div>

        <div class="user-text">
          <h1>{{ userName }}</h1>

          <p>
            {{ currentUser?.campus || '未设置校区' }}
            ·
            信用分
            {{
              currentUser?.score ??
              currentUser?.credit_score ??
              '—'
            }}
            ·
            IP属地：{{ currentUser?.ipProvince || '未知' }}
            ·
            认证：
            <span
              class="verification-state"
              :class="{ 'is-verified': isVerificationVerified }"
            >
              {{ isVerificationVerified ? '已认证' : '未认证' }}
            </span>
          </p>

          <p
            v-if="avatarError"
            class="avatar-error"
            role="alert"
          >
            {{ avatarError }}
          </p>
        </div>

      </div>

      <div class="user-stats">

        <div class="stat-item">
          <div class="stat-value">
            {{ myProducts.length }}
          </div>

          <div class="stat-label">
            已加载商品
          </div>
        </div>

        <div class="stat-item">
          <div class="stat-value">
            {{ marketStore.myProductsTotal }}
          </div>

          <div class="stat-label">
            商品总数
          </div>
        </div>

        <div class="stat-item">
          <div class="stat-value">
            {{ marketStore.soldCount }}
          </div>

          <div class="stat-label">
            已售商品
          </div>
        </div>

        <div class="stat-item">
          <div class="stat-value">
            ¥{{ Number(marketStore.totalRevenue || 0).toFixed(2) }}
          </div>

          <div class="stat-label">
            销售额
          </div>
        </div>

      </div>

      <!-- ==================== 本校学生认证 / 退出登录 ==================== -->
      <div class="profile-actions">
        <button
          class="verification-btn"
          :class="{
            'is-verified': isVerificationVerified,
            'is-pending': verification.status === 'pending'
          }"
          type="button"
          :disabled="verificationButtonDisabled"
          @click="openVerificationDialog"
        >
          {{ verificationButtonText }}
        </button>

        <p
          v-if="verification.status === 'rejected' && verification.reject_reason"
          class="verification-reject"
          role="alert"
        >
          驳回原因：{{ verification.reject_reason }}
        </p>

        <button
          class="logout-btn"
          type="button"
          @click="handleLogout"
        >
          退出登录
        </button>

        <button
          class="logout-all-btn"
          type="button"
          :disabled="loggingOutAll"
          @click="handleLogoutAll"
        >
          {{ loggingOutAll ? '退出中...' : '退出所有设备' }}
        </button>
      </div>

    </section>


    <!-- ==================== 销售统计 ==================== -->
    <section class="sales-card">

      <div class="section-title">

        <h2>
          销售统计
        </h2>

        <span>
          共 {{ marketStore.completedSalesCount }} 笔已完成销售
        </span>

      </div>

      <!-- ==================== 收益折线图 ==================== -->
      <div
        v-if="marketStore.completedSales.length"
        class="sales-line-chart"
      >

        <svg
          class="line-chart-svg"
          viewBox="0 0 800 280"
          preserveAspectRatio="none"
        >

          <line
            v-for="line in 5"
            :key="line"
            x1="50"
            :y1="getGridY(line)"
            x2="780"
            :y2="getGridY(line)"
            class="chart-grid-line"
          />

          <polyline
            :points="getChartPoints()"
            fill="none"
            class="chart-line"
          />

          <circle
            v-for="(sale, index) in marketStore.completedSales"
            :key="`point-${index}`"
            :cx="getChartX(index)"
            :cy="getChartY(sale.amount)"
            r="5"
            class="chart-point"
          />

          <text
            v-for="(sale, index) in marketStore.completedSales"
            :key="`amount-${index}`"
            :x="getChartX(index)"
            :y="getChartY(sale.amount) - 12"
            text-anchor="middle"
            class="chart-amount"
          >
            ¥{{ Number(sale.amount || 0).toFixed(2) }}
          </text>

          <text
            v-for="(sale, index) in marketStore.completedSales"
            :key="`date-${index}`"
            :x="getChartX(index)"
            y="265"
            text-anchor="middle"
            class="chart-date-text"
          >
            {{ formatDate(sale.day) }}
          </text>

        </svg>

      </div>

      <!-- 没有销售 -->
      <div
        v-else
        class="empty-sales"
      >
        暂无销售记录
      </div>

    </section>


    <!-- ==================== 标签页 ==================== -->
    <div class="tabs">

      <!-- 我的商品 -->
      <button
        class="tab"
        :class="{ active: activeTab === 'products' }"
        type="button"
        @click="activeTab = 'products'"
      >
        我的商品

        <span class="tab-count">
          {{ marketStore.myProductsTotal }}
        </span>
      </button>


      <!-- 我的收藏 -->
      <button
        class="tab"
        :class="{ active: activeTab === 'favorites' }"
        type="button"
        @click="activeTab = 'favorites'"
      >
        我的收藏

        <span class="tab-count">
          {{ favoriteProducts.length }}
        </span>
      </button>


      <!-- 我的订单 -->
      <button
        class="tab"
        :class="{ active: activeTab === 'orders' }"
        type="button"
        @click="activeTab = 'orders'"
      >
        我的订单

        <span class="tab-count">
          {{ marketStore.ordersTotal }}
        </span>
      </button>


      <!-- 我的销售 -->
      <button
        class="tab"
        :class="{ active: activeTab === 'sales' }"
        type="button"
        @click="activeTab = 'sales'"
      >
        我的销售

        <span class="tab-count">
          {{ marketStore.mySalesTotal }}
        </span>
      </button>


      <!-- 登录设备 -->
      <button
        class="tab"
        :class="{ active: activeTab === 'devices' }"
        type="button"
        @click="activeTab = 'devices'"
      >
        登录设备

        <span class="tab-count">
          {{ devices.length }}
        </span>
      </button>

    </div>


    <!-- ===================================================== -->
    <!-- 我的商品 -->
    <!-- ===================================================== -->

    <section
      v-if="activeTab === 'products'"
      class="products-section"
    >

      <div class="section-header">

        <div>

          <h2>
            我发布的商品
          </h2>

          <p>
            已加载
            {{ myProducts.length }}
            /
            {{ marketStore.myProductsTotal }}
            件
          </p>

        </div>

      </div>


      <!-- 加载中 -->
      <div
        v-if="initialLoading"
        class="loading"
      >
        正在加载我的商品...
      </div>


      <!-- 没有商品 -->
      <div
        v-else-if="myProducts.length === 0"
        class="empty"
      >

        <div class="empty-icon">
          📦
        </div>

        <h3>
          暂无商品
        </h3>

        <p>
          你还没有发布任何商品
        </p>

      </div>


      <!-- 商品列表 -->
      <div
        v-else
        class="product-grid"
      >

        <div
          v-for="product in myProducts"
          :key="product.id"
          class="product-card"
        >

          <!-- 商品图片 -->
          <div
            class="product-image-wrapper clickable-product"
            role="link"
            tabindex="0"
            @click="openMyProduct(product)"
            @keydown.enter="openMyProduct(product)"
          >

            <img
              v-if="product.thumbnail || product.images?.length"
              :src="product.thumbnail || product.images[0]"
              :alt="product.name"
              class="product-image"
            />

            <div
              v-else
              class="no-image"
            >
              暂无图片
            </div>

            <!-- 商品状态 -->
            <div
              class="status-badge"
              :class="getStatusClass(product)"
            >
              {{ getStatusText(product) }}
            </div>

          </div>


          <!-- 商品内容 -->
          <div class="product-content">

            <h3
              class="product-name clickable-product"
              role="link"
              tabindex="0"
              :title="product.name"
              @click="openMyProduct(product)"
              @keydown.enter="openMyProduct(product)"
            >
              {{ product.name }}
            </h3>


            <div class="product-category">
              {{ product.categoryName }}
            </div>


            <div class="product-price-row">

              <div class="product-price">
                ¥{{ Number(product.price || 0).toFixed(2) }}
              </div>

              <div
                v-if="product.originalPrice"
                class="original-price"
              >
                ¥{{ Number(product.originalPrice).toFixed(2) }}
              </div>

            </div>


            <div class="product-meta">

              <span>
                {{ product.campus || '未知校区' }}
              </span>

              <span>
                👁 {{ product.viewCount || 0 }}
              </span>

            </div>

            <div class="product-publish">
              发布于：{{ product.publishProvince || '未知' }}
            </div>


            <div class="product-description">
              {{ product.description || '暂无商品描述' }}
            </div>


            <!-- ==================== 操作按钮 ==================== -->
            <div class="product-actions">

              <!-- 标记已售 -->
              <button
                v-if="product.status === 'on_sale'"
                class="btn btn-sold"
                type="button"
                @click.stop="handleMarkAsSold(product)"
              >
                标记已售
              </button>


              <!-- 删除商品 -->
              <button
                class="btn btn-delete"
                type="button"
                :disabled="deleteLoadingId === product.id"
                @click.stop="handleDeleteProduct(product)"
              >
                {{
                  deleteLoadingId === product.id
                    ? '删除中...'
                    : '删除'
                }}
              </button>


              <!-- 修改 -->
              <button
                v-if="product.status !== 'sold'"
                class="btn btn-edit"
                type="button"
                @click.stop="openEditProduct(product)"
              >
                修改
              </button>


              <!-- 已售 -->
              <span
                v-if="product.status === 'sold'"
                class="sold-text"
              >
                已售出
              </span>


              <!-- 其他状态 -->
              <span
                v-if="
                  product.status !== 'sold' &&
                  product.status !== 'on_sale'
                "
                class="status-text"
              >
                {{ getStatusText(product) }}
              </span>

            </div>

          </div>

        </div>

      </div>


      <!-- 自动加载中 -->
      <div
        v-if="
          myProducts.length > 0 &&
          marketStore.myProductsLoadingMore
        "
        class="loading"
      >
        正在加载更多商品...
      </div>


      <!-- 全部加载完成 -->
      <div
        v-else-if="
          myProducts.length > 0 &&
          !marketStore.myProductsHasMore
        "
        class="no-more"
      >
        已经到底了，共
        {{ marketStore.myProductsTotal }}
        件商品
      </div>

    </section>


    <!-- ===================================================== -->
    <!-- 我的收藏 -->
    <!-- ===================================================== -->

    <section
      v-if="activeTab === 'favorites'"
      class="products-section"
    >

      <div class="section-header">

        <div>

          <h2>
            我的收藏
          </h2>

          <p>
            共 {{ favoriteProducts.length }} 件
          </p>

        </div>

      </div>


      <!-- 收藏加载中 -->
      <div
        v-if="favoriteLoading"
        class="loading"
      >
        正在加载收藏...
      </div>


      <!-- 没有收藏 -->
      <div
        v-else-if="favoriteProducts.length === 0"
        class="empty"
      >

        <div class="empty-icon">
          ❤️
        </div>

        <h3>
          暂无收藏
        </h3>

        <p>
          你收藏的商品会显示在这里
        </p>

      </div>


      <!-- 收藏商品 -->
      <div
        v-else
        class="product-grid"
      >

        <div
          v-for="product in favoriteProducts"
          :key="product.id"
          class="product-card favorite-product-card"
          @click="openFavoriteProduct(product)"
        >

          <div class="product-image-wrapper">

            <img
              v-if="product.thumbnail || product.images?.length"
              :src="product.thumbnail || product.images[0]"
              :alt="product.name"
              class="product-image"
            />

            <div
              v-else
              class="no-image"
            >
              暂无图片
            </div>

          </div>


          <div class="product-content">

            <h3
              class="product-name"
              :title="product.name"
            >
              {{ product.name }}
            </h3>


            <div class="product-category">
              {{ product.categoryName }}
            </div>


            <div class="product-price-row">

              <div class="product-price">
                ¥{{ Number(product.price || 0).toFixed(2) }}
              </div>

              <div
                v-if="product.originalPrice"
                class="original-price"
              >
                ¥{{ Number(product.originalPrice).toFixed(2) }}
              </div>

            </div>


            <div class="product-meta">

              <span>
                {{ product.campus || '未知校区' }}
              </span>

              <span>
                👁 {{ product.viewCount || 0 }}
              </span>

            </div>

            <div class="product-publish">
              发布于：{{ product.publishProvince || '未知' }}
            </div>


            <div class="product-description">
              {{ product.description || '暂无商品描述' }}
            </div>


            <!-- ==================== 收藏商品操作 ==================== -->
            <div class="favorite-actions">

              <!-- 取消收藏 -->
              <button
                class="btn btn-cancel-favorite"
                type="button"
                @click.stop="removeFavorite(product.id)"
              >
                取消收藏
              </button>


              <!-- 举报商品 -->
              <button
                class="btn btn-report"
                type="button"
                @click.stop="openReportProduct(product)"
              >
                举报商品
              </button>

            </div>

          </div>

        </div>

      </div>

    </section>


    <!-- ===================================================== -->
    <!-- 我的订单 -->
    <!-- ===================================================== -->

    <section
      v-if="activeTab === 'orders'"
      class="orders-section"
    >

      <div class="section-header">

        <div>

          <h2>
            我的订单
          </h2>

          <p>
            共 {{ marketStore.ordersTotal }} 笔订单
          </p>

        </div>

      </div>


      <!-- 没有订单 -->
      <div
        v-if="marketStore.orders.length === 0"
        class="empty"
      >

        <div class="empty-icon">
          🛒
        </div>

        <h3>
          暂无订单
        </h3>

        <p>
          购买商品后的订单会显示在这里
        </p>

      </div>


      <!-- 订单列表 -->
      <div
        v-else
        class="orders-list"
      >

        <div
          v-for="order in marketStore.orders"
          :key="order.id"
          class="order-card"
          role="button"
          tabindex="0"
          @click="openOrder(order.id)"
          @keydown.enter="openOrder(order.id)"
        >

          <div class="order-main">

            <div class="order-name">
              {{ order.name || `订单 ${order.order_no || order.id}` }}
            </div>


            <div class="order-info">

              <span>
                卖家：
                {{ order.sellerName || '用户' }}
              </span>

              <span>
                订单编号：
                {{ order.order_no || '暂无' }}
              </span>

              <span>
                {{ formatDate(order.createdAt || order.created_at) }}
              </span>

            </div>

          </div>


          <div class="order-right">

            <div class="order-price">
              ¥{{ Number(order.price || 0).toFixed(2) }}
            </div>


            <div
              class="order-status"
              :class="{
                pending: order.status === 'pending',
                received: order.status === 'received',
                completed: order.status === 'completed',
                cancelled: order.status === 'cancelled'
              }"
            >
              {{ getOrderStatus(order.status) }}
            </div>

          </div>

        </div>

      </div>

      <!-- 订单分页：一次只加载一页，避免订单多时一次返回全部 -->
      <div
        v-if="marketStore.orders.length > 0"
        class="orders-load-more"
      >
        <button
          v-if="marketStore.ordersHasMore"
          type="button"
          class="load-more-btn"
          :disabled="marketStore.ordersLoadingMore"
          @click="handleLoadMoreOrders"
        >
          {{ marketStore.ordersLoadingMore ? '加载中...' : '加载更多订单' }}
        </button>
        <span
          v-else
          class="all-loaded-tip"
        >
          已显示全部订单
        </span>
      </div>

    </section>


    <!-- ===================================================== -->
    <!-- 我的销售 -->
    <!-- ===================================================== -->

    <section
      v-if="activeTab === 'sales'"
      class="orders-section"
    >

      <div class="section-header">

        <div>

          <h2>
            我的销售
          </h2>

          <p>
            共 {{ marketStore.mySalesTotal }} 笔销售订单
          </p>

        </div>

      </div>


      <!-- 没有销售订单 -->
      <div
        v-if="marketStore.mySales.length === 0"
        class="empty"
      >

        <div class="empty-icon">
          💰
        </div>

        <h3>
          暂无销售订单
        </h3>

        <p>
          有人购买你的商品后，销售订单会显示在这里
        </p>

      </div>


      <!-- 销售订单 -->
      <div
        v-else
        class="orders-list"
      >

        <div
          v-for="order in marketStore.mySales"
          :key="order.id"
          class="order-card"
          role="button"
          tabindex="0"
          @click="openOrder(order.id)"
          @keydown.enter="openOrder(order.id)"
        >

          <div class="order-main">

            <div class="order-name">
              {{ order.name || `订单 ${order.order_no || order.id}` }}
            </div>


            <div class="order-info">

              <span>
                买家：
                {{ order.buyerName || '用户' }}
              </span>

              <span>
                订单编号：
                {{ order.order_no || '暂无' }}
              </span>

              <span>
                {{ formatDate(order.createdAt || order.created_at) }}
              </span>

            </div>

          </div>


          <div class="order-right">

            <div class="order-price">
              ¥{{ Number(order.price || order.amount || 0).toFixed(2) }}
            </div>


            <div
              class="order-status"
              :class="{
                pending: order.status === 'pending',
                received: order.status === 'received',
                completed: order.status === 'completed',
                cancelled: order.status === 'cancelled'
              }"
            >
              {{ getOrderStatus(order.status) }}
            </div>

          </div>

        </div>

      </div>

      <!-- 销售订单分页 -->
      <div
        v-if="marketStore.mySales.length > 0"
        class="orders-load-more"
      >
        <button
          v-if="marketStore.mySalesHasMore"
          type="button"
          class="load-more-btn"
          :disabled="marketStore.mySalesLoadingMore"
          @click="handleLoadMoreMySales"
        >
          {{ marketStore.mySalesLoadingMore ? '加载中...' : '加载更多销售订单' }}
        </button>
        <span
          v-else
          class="all-loaded-tip"
        >
          已显示全部销售订单
        </span>
      </div>

    </section>


    <!-- ===================================================== -->
    <!-- 登录过的设备 -->
    <!-- ===================================================== -->

    <section
      v-if="activeTab === 'devices'"
      class="devices-section"
    >

      <div class="section-header">

        <div>

          <h2>
            登录过的设备
          </h2>

          <p>
            已信任的设备再次登录无需验证；移除后该设备下次登录需要重新邮箱验证
          </p>

        </div>

        <button
          type="button"
          class="device-refresh-btn"
          :disabled="devicesLoading"
          @click="loadDevices(true)"
        >
          {{ devicesLoading ? '加载中...' : '刷新' }}
        </button>

      </div>


      <div
        v-if="devicesError"
        class="device-error"
        role="alert"
      >
        <span>{{ devicesError }}</span>
        <button type="button" @click="loadDevices(true)">
          重新加载
        </button>
      </div>


      <div
        v-else-if="devicesLoading && !devices.length"
        class="empty"
      >
        <h3>正在加载登录设备...</h3>
      </div>


      <div
        v-else-if="!devices.length"
        class="empty"
      >
        <div class="empty-icon">
          💻
        </div>

        <h3>
          暂无登录设备
        </h3>

        <p>
          登录成功后当前设备会显示在这里
        </p>
      </div>


      <div
        v-else
        class="devices-list"
      >

        <div
          v-for="device in devices"
          :key="device.id"
          class="device-card"
        >
          <div class="device-main">

            <div class="device-name">
              {{ device.device_name || '未知设备' }}
            </div>

            <div class="device-info">
              <span>
                IP：{{ device.last_ip || '未知' }}
              </span>

              <span>
                归属地：{{ device.ip_location || '未知' }}
              </span>

              <span>
                最近登录：{{ formatDate(device.last_seen_at) }}
              </span>

              <span>
                首次信任：{{ formatDate(device.created_at) }}
              </span>
            </div>

          </div>

          <button
            type="button"
            class="device-remove-btn"
            :disabled="removingDeviceId === device.id"
            @click="handleRemoveDevice(device)"
          >
            {{ removingDeviceId === device.id ? '移除中...' : '移除设备' }}
          </button>

        </div>

      </div>

    </section>

  </div>


  <!-- ===================================================== -->
  <!-- 商品举报弹窗 -->
  <!-- ===================================================== -->

  <div
    v-if="reportVisible"
    class="report-overlay"
    @click.self="closeReportProduct"
  >

    <div class="report-dialog">

      <div class="report-header">

        <h3>
          举报商品
        </h3>

        <button
          class="report-close"
          type="button"
          :disabled="reportLoading"
          @click="closeReportProduct"
        >
          ×
        </button>

      </div>


      <!-- 被举报商品 -->
      <div class="report-product">

        <div class="report-product-name">
          {{ reportProduct?.name || '商品' }}
        </div>

        <div class="report-product-price">
          ¥{{ Number(reportProduct?.price || 0).toFixed(2) }}
        </div>

      </div>


      <!-- 举报原因 -->
      <div class="report-form">

        <label>
          举报原因
        </label>

        <textarea
          v-model="reportReason"
          maxlength="500"
          rows="5"
          placeholder="请输入举报原因，例如：商品信息虚假、违规商品、图片与实物不符等"
          :disabled="reportLoading"
        ></textarea>

        <div class="report-counter">
          {{ reportReason.length }}/500
        </div>

      </div>


      <!-- 操作按钮 -->
      <div class="report-actions">

        <button
          class="report-cancel-btn"
          type="button"
          :disabled="reportLoading"
          @click="closeReportProduct"
        >
          取消
        </button>


        <button
          class="report-submit-btn"
          type="button"
          :disabled="reportLoading"
          @click="submitProductReport"
        >
          {{
            reportLoading
              ? '提交中...'
              : '提交举报'
          }}
        </button>

      </div>

    </div>

  </div>


  <!-- ===================================================== -->
  <!-- 头像预览确认弹窗 -->
  <!-- ===================================================== -->

  <Teleport to="body">
    <div
      v-if="avatarPreviewVisible"
      class="avatar-overlay"
      @click.self="cancelAvatarPreview"
    >
      <div
        class="avatar-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="avatar-dialog-title"
        aria-describedby="avatar-dialog-desc"
        :aria-busy="avatarUploading ? 'true' : undefined"
      >
        <div class="avatar-dialog-header">
          <h3 id="avatar-dialog-title">
            预览新头像
          </h3>

          <button
            type="button"
            class="avatar-dialog-close"
            aria-label="关闭头像预览"
            :disabled="avatarUploading"
            @click="cancelAvatarPreview"
          >
            ×
          </button>
        </div>

        <div class="avatar-dialog-body">
          <div class="avatar-preview-frame">
            <img
              v-if="avatarPreviewUrl"
              :src="avatarPreviewUrl"
              alt="新头像的方形裁剪预览"
              class="avatar-preview-img"
            />
          </div>

          <div class="avatar-preview-info">
            <p class="avatar-preview-title">
              方形裁剪预览
            </p>

            <p
              id="avatar-dialog-desc"
              class="avatar-preview-note"
            >
              图片已居中裁剪为 512 × 512 像素的 JPG，确认后将替换当前头像；取消不会改动现有头像。
            </p>

            <p
              v-if="avatarPreviewName"
              class="avatar-preview-file"
            >
              源文件：{{ avatarPreviewName }}
            </p>

            <p
              v-if="avatarDialogError"
              class="avatar-dialog-error"
              role="alert"
            >
              {{ avatarDialogError }}
            </p>
          </div>
        </div>

        <div class="avatar-dialog-actions">
          <button
            type="button"
            class="avatar-cancel-btn"
            :disabled="avatarUploading"
            @click="cancelAvatarPreview"
          >
            取消
          </button>

          <button
            ref="avatarConfirmBtn"
            type="button"
            class="avatar-confirm-btn"
            :disabled="avatarUploading"
            @click="confirmAvatarUpload"
          >
            {{ avatarUploading ? '上传中...' : '确认更换' }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>


  <TradeSafetyDialog ref="safetyDialog" />

  <StudentVerificationDialog
    ref="verificationDialog"
    @submitted="handleVerificationSubmitted"
  />

</template>


<script setup>

import {
  ref,
  computed,
  onMounted,
  onUnmounted,
  nextTick
} from 'vue'

import {
  useRouter
} from 'vue-router'

import {
  productsApi
} from '../api/products'

import {
  reportsApi
} from '../api/reports'

import {
  chatApi
} from '../api/chat'

import {
  studentVerificationsApi
} from '../api/studentVerifications'

import {
  authApi
} from '../api/auth'

import {
  useMarketStore
} from '../stores/market'

import {
  useUserStore
} from '../stores/user'

import {
  orderStatusText
} from '../constants/status'

import {
  extractAvatarUrl,
  usersApi
} from '../api/users'

import {
  AVATAR_OUTPUT_SIZE,
  cropToSquareBlob,
  pickAvatar,
  validateAvatarFile
} from '../utils/avatar'

import {
  getApiErrorMessage
} from '../utils/apiError'

import {
  useToast
} from '../composables/useToast'

import UserAvatar from '../components/UserAvatar.vue'

import StudentVerificationDialog from '../components/StudentVerificationDialog.vue'


// =========================================================
// Router / Store
// =========================================================

const router = useRouter()

const marketStore = useMarketStore()

const userStore = useUserStore()

const safetyDialog = ref(null)

const { show: showToast } = useToast()

const loggingOutAll = ref(false)


// =========================================================
// 当前用户
// =========================================================

const currentUser = computed(() => {
  return userStore.currentUser
})


const userName = computed(() => {
  return (
    currentUser.value?.username ||
    currentUser.value?.name ||
    '用户'
  )
})


// =========================================================
// 本校学生认证
// =========================================================

const verificationDialog = ref(null)
const verificationLoading = ref(false)

const verification = ref({
  status: 'none',
  is_verified: false,
  reject_reason: '',
  application: null,
})

const isVerificationVerified = computed(() => {
  return Boolean(
    verification.value.is_verified ||
    currentUser.value?.isVerified ||
    currentUser.value?.is_verified
  )
})

const verificationButtonText = computed(() => {
  if (
    isVerificationVerified.value ||
    verification.value.status === 'approved'
  ) {
    return '已认证'
  }
  if (verification.value.status === 'pending') {
    return '审核中'
  }
  if (verification.value.status === 'rejected') {
    return '重新提交认证'
  }
  return '本校学生认证'
})

const verificationButtonDisabled = computed(() => {
  return (
    verificationLoading.value ||
    isVerificationVerified.value ||
    verification.value.status === 'pending' ||
    verification.value.status === 'approved'
  )
})

function applyVerificationState(data) {
  const verified = Boolean(data?.is_verified)
  const status = data?.status || (verified ? 'approved' : 'none')

  verification.value = {
    status,
    is_verified: verified,
    reject_reason: data?.reject_reason || '',
    application: data?.application || null,
  }

  // 同步用户缓存，保证头像/我的页面以及后续读取的状态一致
  if (userStore.currentUser) {
    userStore.updateProfile({
      isVerified: verified,
    })
  }
}

async function loadVerificationStatus() {
  verificationLoading.value = true
  try {
    const result = await studentVerificationsApi.getMine()
    if (result && result.code === 200 && result.data) {
      applyVerificationState(result.data)
    }
  } catch (error) {
    console.error('加载学生认证状态失败：', error)
  } finally {
    verificationLoading.value = false
  }
}

function openVerificationDialog() {
  if (verificationButtonDisabled.value) {
    return
  }

  const application =
    verification.value.status === 'rejected'
      ? verification.value.application
      : null

  verificationDialog.value?.open(application)
}

function handleVerificationSubmitted(data) {
  applyVerificationState({
    status: 'pending',
    is_verified: false,
    reject_reason: null,
    application: data || verification.value.application || null,
  })
  loadVerificationStatus()
}

// =========================================================
// 头像：选择 → 校验 → 512 方形裁剪 → 预览 → 上传 / 移除
// =========================================================

const avatarInput = ref(null)
const avatarTrigger = ref(null)
const avatarConfirmBtn = ref(null)

const avatarProcessing = ref(false)
const avatarRemoving = ref(false)
const avatarPreviewVisible = ref(false)
const avatarUploading = ref(false)
const avatarPendingBlob = ref(null)
const avatarPreviewUrl = ref('')
const avatarPreviewName = ref('')
const avatarError = ref('')
const avatarDialogError = ref('')

// 512×512 JPEG 通常远小于 2MB；这里显式兜底，避免异常大的 blob 直接提交给后端。
const AVATAR_OUTPUT_MAX_BYTES = 2 * 1024 * 1024

const hasCustomAvatar = computed(() => Boolean(pickAvatar(currentUser.value)))

const avatarBusy = computed(() => (
  avatarProcessing.value ||
  avatarRemoving.value ||
  avatarUploading.value
))

function describeError(error, fallback = '操作失败，请稍后重试') {
  if (error?.userMessage) return error.userMessage

  if (error?.response) {
    return getApiErrorMessage(error, fallback)
  }

  const code = String(error?.code || '')
  const message = typeof error?.message === 'string' ? error.message.trim() : ''

  if (code === 'ECONNABORTED' || /^(network error|timeout of|request failed)/i.test(message)) {
    return getApiErrorMessage(error, fallback)
  }

  return message || fallback
}

function releaseAvatarPreview() {
  if (avatarPreviewUrl.value) {
    URL.revokeObjectURL(avatarPreviewUrl.value)
    avatarPreviewUrl.value = ''
  }
}

function resetAvatarPreview() {
  releaseAvatarPreview()
  avatarPendingBlob.value = null
  avatarPreviewName.value = ''
  avatarDialogError.value = ''
  avatarPreviewVisible.value = false
}

function openAvatarPicker() {
  if (avatarBusy.value) return

  avatarError.value = ''

  const input = avatarInput.value
  if (!input) return

  input.value = ''
  input.click()
}

async function handleAvatarFileChange(event) {
  const input = event?.target
  const file = input?.files?.[0] || null

  // 立即清空 input.value，保证同一个文件可以再次选择并触发 change。
  if (input) input.value = ''

  // 用户取消选择：不做任何处理，保留旧头像。
  if (!file) return

  avatarError.value = ''

  const validationError = validateAvatarFile(file)
  if (validationError) {
    avatarError.value = validationError
    return
  }

  avatarProcessing.value = true

  try {
    const blob = await cropToSquareBlob(file, AVATAR_OUTPUT_SIZE)

    if (blob.size > AVATAR_OUTPUT_MAX_BYTES) {
      avatarError.value = '处理后的头像超过 2MB，请换一张图片后再试'
      return
    }

    const previewUrl = URL.createObjectURL(blob)

    releaseAvatarPreview()
    avatarPendingBlob.value = blob
    avatarPreviewUrl.value = previewUrl
    avatarPreviewName.value = file.name || 'avatar'
    avatarDialogError.value = ''
    avatarPreviewVisible.value = true

    await nextTick()
    avatarConfirmBtn.value?.focus()
  } catch (error) {
    console.error('处理头像图片失败：', error)
    avatarError.value = describeError(error, '图片处理失败，请重新选择图片')
  } finally {
    avatarProcessing.value = false
  }
}

function cancelAvatarPreview() {
  if (avatarUploading.value) return

  resetAvatarPreview()
  avatarError.value = ''

  if (avatarInput.value) avatarInput.value.value = ''

  nextTick(() => avatarTrigger.value?.focus())
}

async function confirmAvatarUpload() {
  if (avatarUploading.value) return

  const blob = avatarPendingBlob.value
  if (!blob) {
    avatarDialogError.value = '没有可上传的图片，请关闭后重新选择'
    return
  }

  avatarUploading.value = true
  avatarDialogError.value = ''

  try {
    const file = new File([blob], 'avatar.jpg', { type: 'image/jpeg' })
    const result = await usersApi.uploadAvatar(file)

    if (result?.code !== undefined && result.code !== 200) {
      const error = new Error(result?.message || '头像上传失败')
      error.userMessage = result?.message || '头像上传失败，请稍后重试'
      throw error
    }

    const url = extractAvatarUrl(result)

    if (!url) {
      const error = new Error('服务端未返回头像地址')
      error.userMessage = '头像上传失败：服务端未返回头像地址，请稍后重试'
      throw error
    }

    userStore.updateProfile({ avatar_url: url })
    showToast('头像已更新')

    resetAvatarPreview()
    nextTick(() => avatarTrigger.value?.focus())
  } catch (error) {
    console.error('上传头像失败：', error)
    avatarDialogError.value = describeError(error, '头像上传失败，请稍后重试')
  } finally {
    avatarUploading.value = false
  }
}

async function handleRemoveAvatar() {
  if (avatarBusy.value) return
  if (!hasCustomAvatar.value) return

  avatarError.value = ''
  avatarRemoving.value = true

  try {
    const result = await usersApi.removeAvatar()

    if (result?.code !== undefined && result.code !== 200) {
      const error = new Error(result?.message || '移除头像失败')
      error.userMessage = result?.message || '移除头像失败，请稍后重试'
      throw error
    }

    userStore.updateProfile({ avatar_url: '' })
    showToast('头像已移除')
  } catch (error) {
    console.error('移除头像失败：', error)
    avatarError.value = describeError(error, '移除头像失败，请稍后重试')
  } finally {
    avatarRemoving.value = false
  }
}


// =========================================================
// 登录过的设备（信任设备）
// =========================================================

const devices = ref([])
const devicesLoading = ref(false)
const devicesError = ref('')
const removingDeviceId = ref(null)

async function loadDevices(force = false) {
  if (devicesLoading.value) return
  if (!force && !devicesError.value && devices.value.length) return

  devicesLoading.value = true
  devicesError.value = ''

  try {
    const result = await usersApi.devices()

    if (result?.code !== undefined && result.code !== 200) {
      throw new Error(result?.message || '获取登录设备失败')
    }

    const list = result?.data?.devices ?? result?.devices ?? []
    devices.value = Array.isArray(list) ? list : []
  } catch (error) {
    devicesError.value = describeError(error, '获取登录设备失败，请稍后重试')
  } finally {
    devicesLoading.value = false
  }
}

async function handleRemoveDevice(device) {
  if (removingDeviceId.value !== null) return

  const label = device?.device_name || '该设备'
  if (!window.confirm(
    `确定移除「${label}」吗？移除后该设备再次登录需要重新验证注册邮箱。`
  )) {
    return
  }

  removingDeviceId.value = device.id

  try {
    const result = await usersApi.removeDevice(device.id)

    if (result?.code !== undefined && result.code !== 200) {
      throw new Error(result?.message || '移除设备失败')
    }

    devices.value = devices.value.filter(
      (item) => String(item.id) !== String(device.id)
    )
    showToast('设备已移除，该设备再次登录需要邮箱验证')
  } catch (error) {
    showToast(describeError(error, '移除设备失败，请稍后重试'))
  } finally {
    removingDeviceId.value = null
  }
}


// =========================================================
// 当前标签
// =========================================================

const activeTab = ref('products')


// =========================================================
// 我的商品
// =========================================================

const myProducts = computed(() => {
  return marketStore.myProducts || []
})


// =========================================================
// 收藏商品
// =========================================================

const favoriteProducts = ref([])

const favoriteLoading = ref(false)


// =========================================================
// 初始加载
// =========================================================

const initialLoading = ref(false)


// =========================================================
// 删除商品状态
// =========================================================

const deleteLoadingId = ref(null)


// =========================================================
// 举报商品
// =========================================================

const reportVisible = ref(false)

const reportProduct = ref(null)

const reportReason = ref('')

const reportLoading = ref(false)


// =========================================================
// 加载我的商品
// =========================================================

async function loadMyProducts() {

  initialLoading.value = true

  try {

    await marketStore.fetchMyProducts(
      1,
      20,
      false
    )

  } catch (error) {

    console.error(
      '加载我的商品失败：',
      error
    )

  } finally {

    initialLoading.value = false

  }

}


// =========================================================
// 加载收藏
// =========================================================

async function loadFavoriteProducts() {

  favoriteLoading.value = true

  try {

    await marketStore.fetchFavorites()

    const favoriteIds = [
      ...marketStore.favorites
    ]


    if (favoriteIds.length === 0) {

      favoriteProducts.value = []

      return
    }


    const products = await Promise.all(

      favoriteIds.map(
        async (id) => {

          try {

            return await marketStore.fetchProductDetail(
              id
            )

          } catch (error) {

            console.error(
              `加载收藏商品 ${id} 失败：`,
              error
            )

            return null
          }

        }
      )

    )


    favoriteProducts.value =
      products.filter(Boolean)

  } catch (error) {

    console.error(
      '加载收藏失败：',
      error
    )

    favoriteProducts.value = []

  } finally {

    favoriteLoading.value = false

  }

}


// =========================================================
// 打开收藏商品
// =========================================================

function openFavoriteProduct(product) {

  if (
    !product ||
    product.id === undefined ||
    product.id === null
  ) {
    return
  }


  router.push({
    name: 'detail',
    params: {
      id: product.id
    }
  })

}


// =========================================================
// 打开自己的商品
// =========================================================

function openMyProduct(product) {

  if (
    !product ||
    product.id === undefined ||
    product.id === null
  ) {
    return
  }


  router.push({
    name: 'detail',
    params: {
      id: product.id
    },
    query: {
      mine: '1'
    }
  })

}


// =========================================================
// 打开订单
// =========================================================

function openOrder(orderId) {

  if (
    orderId === undefined ||
    orderId === null
  ) {
    return
  }


  router.push({
    name: 'order-detail',
    params: {
      id: orderId
    }
  })

}


// =========================================================
// 修改商品
// =========================================================

function openEditProduct(product) {

  if (
    !product ||
    product.id === undefined ||
    product.id === null
  ) {
    return
  }


  router.push({
    name: 'edit-product',
    params: {
      id: product.id
    }
  })

}


// =========================================================
// 打开商品举报窗口
// =========================================================

function openReportProduct(product) {

  if (
    !product ||
    product.id === undefined ||
    product.id === null
  ) {
    return
  }

  reportProduct.value = product
  reportReason.value = ''
  reportVisible.value = true
}


// =========================================================
// 关闭商品举报窗口
// =========================================================

function closeReportProduct() {

  if (reportLoading.value) {
    return
  }

  reportVisible.value = false
  reportProduct.value = null
  reportReason.value = ''
}


// =========================================================
// 提交商品举报
// =========================================================

async function submitProductReport() {

  if (reportLoading.value) {
    return
  }

  if (!reportProduct.value) {
    return
  }

  const reason =
    reportReason.value.trim()

  if (!reason) {

    window.alert(
      '请输入举报原因'
    )

    return
  }

  if (reason.length > 500) {

    window.alert(
      '举报原因不能超过500个字符'
    )

    return
  }

  reportLoading.value = true

  try {

    const result =
      await reportsApi.create({

        target_type: 'product',

        target_id:
          reportProduct.value.id,

        reason

      })


    if (
      result?.code !== undefined &&
      result.code !== 200
    ) {

      throw new Error(
        result.message ||
        '举报提交失败'
      )

    }


    window.alert(
      '举报提交成功，我们会尽快处理'
    )


    closeReportProduct()

  } catch (error) {

    console.error(
      '举报商品失败：',
      error
    )


    const message = getApiErrorMessage(error, '举报提交失败，请稍后重试')


    window.alert(message)

  } finally {

    reportLoading.value = false

  }

}


// =========================================================
// 自动加载更多商品
// =========================================================

async function loadMoreMyProducts() {

  if (
    activeTab.value !== 'products'
  ) {
    return
  }


  if (
    marketStore.myProductsLoadingMore
  ) {
    return
  }


  if (
    !marketStore.myProductsHasMore
  ) {
    return
  }


  try {

    await marketStore.loadMoreMyProducts()

  } catch (error) {

    console.error(
      '加载更多我的商品失败：',
      error
    )

  }

}


// =========================================================
// 页面滚动
// =========================================================

function handleScroll() {

  if (
    activeTab.value !== 'products'
  ) {
    return
  }


  const scrollTop =
    window.scrollY ||
    document.documentElement.scrollTop


  const windowHeight =
    window.innerHeight


  const documentHeight =
    document.documentElement.scrollHeight


  const distanceToBottom =
    documentHeight -
    (
      scrollTop +
      windowHeight
    )


  if (
    distanceToBottom <= 500
  ) {

    loadMoreMyProducts()

  }

}


// =========================================================
// 删除商品
// =========================================================

async function handleDeleteProduct(product) {

  if (!product) {
    return
  }


  if (deleteLoadingId.value !== null) {
    return
  }


  const productName =
    product.name || '这个商品'


  const confirmed =
    window.confirm(
      `确定要删除「${productName}」吗？\n\n` +
      `删除后商品将从平台移除。\n` +
      `相关未完成订单会一并处理。\n` +
      `已经完成且未满 6 个月的订单记录将保留。`
    )


  if (!confirmed) {
    return
  }


  deleteLoadingId.value = product.id


  try {

    const result =
      await productsApi.delete(
        product.id
      )


    if (
      result?.code !== undefined &&
      result.code !== 200
    ) {

      throw new Error(
        result.message ||
        '删除商品失败'
      )

    }


    window.alert(
      '商品删除成功'
    )


    await marketStore.fetchMyProducts(
      1,
      20,
      false
    )


    try {

      await marketStore.fetchMySales()

    } catch (error) {

      console.warn(
        '刷新销售数据失败：',
        error
      )

    }

  } catch (error) {

    console.error(
      '删除商品失败：',
      error
    )


    const message = getApiErrorMessage(error, '删除商品失败，请稍后重试')


    window.alert(message)

  } finally {

    deleteLoadingId.value = null

  }

}


// =========================================================
// 标记已售
// =========================================================

async function handleMarkAsSold(product) {

  if (!product) {
    return
  }


  const confirmed =
    window.confirm(
      `确定要将「${product.name}」标记为已售吗？`
    )


  if (!confirmed) {
    return
  }


  try {

    await marketStore.markAsSold(
      product
    )


    await marketStore.fetchMyProducts(
      1,
      20,
      false
    )

  } catch (error) {

    console.error(
      '标记已售失败：',
      error
    )


    window.alert(
      error?.message ||
      '标记已售失败'
    )

  }

}


// =========================================================
// 删除收藏
// =========================================================

async function removeFavorite(productId) {

  if (
    !marketStore.favorites ||
    !marketStore.favorites.has(productId)
  ) {
    return
  }


  try {

    const result =
      await marketStore.toggleFavorite(
        productId
      )


    if (!result) {
      return
    }


    favoriteProducts.value =
      favoriteProducts.value.filter(
        product =>
          String(product.id) !==
          String(productId)
      )

  } catch (error) {

    console.error(
      '取消收藏失败：',
      error
    )

  }

}


// =========================================================
// 退出登录
// =========================================================

function handleLogout() {

  const confirmed =
    window.confirm(
      '确定要退出登录吗？'
    )


  if (!confirmed) {
    return
  }


  userStore.logout()

  marketStore.clearFavorites()

  router.push({
    name: 'auth'
  })

}

// 退出所有设备：撤销服务端该用户全部会话并清理本地登录状态
async function handleLogoutAll() {
  if (loggingOutAll.value) {
    return
  }

  const confirmed = window.confirm(
    '确定要退出所有设备吗？\n\n' +
    '退出后，包括当前设备在内的所有设备都需要重新登录。'
  )

  if (!confirmed) {
    return
  }

  loggingOutAll.value = true

  try {
    const result = await authApi.logoutAll()
    assertLogoutAllSuccess(result)
    userStore.logout()
    marketStore.clearFavorites()
    router.push({
      name: 'auth'
    })
    showToast('已退出所有设备，请重新登录')
  } catch (error) {
    console.error('退出所有设备失败：', error)
    window.alert(
      describeError(error, '退出所有设备失败，请稍后重试')
    )
  } finally {
    loggingOutAll.value = false
  }
}

function assertLogoutAllSuccess(result) {
  const code = Number(result?.code)
  if (
    result?.code !== undefined &&
    !(code >= 200 && code < 300)
  ) {
    throw new Error(result?.message || '退出所有设备失败')
  }
}

// =========================================================
// 订单 / 销售分页加载
// =========================================================

async function handleLoadMoreOrders() {
  try {
    await marketStore.loadMoreOrders()
  } catch (error) {
    console.error('加载更多订单失败：', error)
    showToast(
      describeError(error, '加载更多订单失败，请稍后重试')
    )
  }
}

async function handleLoadMoreMySales() {
  try {
    await marketStore.loadMoreMySales()
  } catch (error) {
    console.error('加载更多销售订单失败：', error)
    showToast(
      describeError(error, '加载更多销售订单失败，请稍后重试')
    )
  }
}


// =========================================================
// 商品状态
// =========================================================

function isProductTrading(product) {

  return (
    marketStore.mySales || []
  ).some(
    sale =>
      String(
        sale.product_id ??
        sale.productId
      ) === String(product.id) &&
      ['pending', 'received'].includes(
        sale.status
      )
  )

}


function getStatusText(product) {

  if (
    product.status === 'sold'
  ) {

    return '已售出'

  }


  if (
    product.status === 'off_sale'
  ) {

    return isProductTrading(product)
      ? '交易中'
      : '已下架'

  }


  if (
    product.reviewStatus === 'pending'
  ) {

    return '审核中'

  }


  if (
    product.reviewStatus === 'rejected'
  ) {

    return '审核未通过'

  }


  if (
    product.status === 'on_sale'
  ) {

    return '出售中'

  }


  return '未知状态'

}


// =========================================================
// 商品状态 CSS
// =========================================================

function getStatusClass(product) {

  if (
    product.status === 'sold'
  ) {

    return 'status-sold'

  }


  if (
    product.reviewStatus === 'pending'
  ) {

    return 'status-pending'

  }


  if (
    product.reviewStatus === 'rejected'
  ) {

    return 'status-rejected'

  }

  if (
    product.status === 'off_sale'
  ) {

    return isProductTrading(product)
      ? 'status-trading'
      : 'status-other'

  }


  if (
    product.status === 'on_sale'
  ) {

    return 'status-on-sale'

  }


  return 'status-other'

}


// =========================================================
// 订单角色
// =========================================================

function isBuyer(order) {

  return String(
    order.buyerId ??
    order.buyer_id ??
    ''
  ) === String(
    currentUser.value?.id ?? ''
  )

}


function isSeller(order) {

  return String(
    order.sellerId ??
    order.seller_id ??
    ''
  ) === String(
    currentUser.value?.id ?? ''
  )

}


// =========================================================
// 联系买家
// =========================================================
// 注意：
// 现在“我的销售”列表已经不再显示聊天按钮。
// 这个函数暂时保留，后面的 OrderDetailView.vue 会使用同样的逻辑。
// =========================================================

async function handleContactBuyer(order) {

  if (!order) {
    return
  }


  if (!isSeller(order)) {

    window.alert(
      '你不是该订单的卖家'
    )

    return
  }


  try {

    const response =
      await chatApi.getOrCreate(
        order.id
      )


    if (
      response?.code !== undefined &&
      response.code !== 200
    ) {

      throw new Error(
        response.message ||
        '获取聊天会话失败'
      )

    }


    const conversation =
      response?.data


    if (
      !conversation?.conversation_id
    ) {

      throw new Error(
        '获取聊天会话失败'
      )

    }


    router.push({
      name: 'chat',
      params: {
        conversationId:
          conversation.conversation_id
      }
    })

  } catch (error) {

    console.error(
      '进入买家聊天失败：',
      error
    )


   const message = getApiErrorMessage(error, '进入聊天失败，请稍后重试')


    window.alert(message)

  }

}


// =========================================================
// 买家确认收货
// =========================================================
// 现在个人中心列表页已经删除这个按钮。
// 订单详情页继续使用对应逻辑。
// =========================================================

async function handleReceive(order) {

  if (!order) {
    return
  }


  const confirmed =
    await safetyDialog.value.show({

      title: '收货安全提醒',

      message:
        '请在确认收货前仔细检查商品，确认商品与描述相符、数量完整、商品没有明显问题。确认无误后再完成收货。',

      confirmText: '确认收货'

    })


  if (!confirmed) {
    return
  }


  try {

    await marketStore.completeOrder(
      order.id
    )


    await marketStore.fetchOrders()

    await marketStore.fetchMySales()

  } catch (error) {

    console.error(
      '确认收货失败：',
      error
    )


    window.alert(
      error?.message ||
      '确认收货失败'
    )

  }

}


// =========================================================
// 卖家完成交易
// =========================================================
// 现在个人中心列表页已经删除这个按钮。
// 订单详情页继续使用对应逻辑。
// =========================================================

async function handleSellerComplete(order) {

  if (!order) {
    return
  }


  const confirmed =
    await safetyDialog.value.show({

      title: '交易安全提醒',

      message:
        '请确认商品已经完整交付，并核实买家和交易信息无误。交易过程中请提高警惕，谨防诈骗。',

      confirmText: '确认完成交易'

    })


  if (!confirmed) {
    return
  }


  try {

    await marketStore.completeOrder(
      order.id
    )


    await marketStore.fetchOrders()

    await marketStore.fetchMySales()

  } catch (error) {

    console.error(
      '完成交易失败：',
      error
    )


    window.alert(
      error?.message ||
      '完成交易失败'
    )

  }

}


// =========================================================
// 订单状态
// =========================================================

function getOrderStatus(status) {

  return orderStatusText(status)

}


// =========================================================
// 日期格式化
// =========================================================

function formatDate(value) {

  if (!value) {
    return '暂无'
  }


  try {

    const date =
      new Date(value)


    if (
      Number.isNaN(
        date.getTime()
      )
    ) {

      return value

    }


    return date.toLocaleString(
      'zh-CN',
      {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit'
      }
    )

  } catch {

    return value

  }

}


// =========================================================
// 折线图：最大金额
// =========================================================

function getMaxSaleAmount() {

  const sales =
    marketStore.completedSales || []


  if (
    sales.length === 0
  ) {

    return 1

  }


  return Math.max(

    ...sales.map(
      sale =>
        Number(
          sale.amount || 0
        )
    ),

    1

  )

}


// =========================================================
// 折线图：X
// =========================================================

function getChartX(index) {

  const sales =
    marketStore.completedSales || []


  const count =
    sales.length


  if (
    count <= 1
  ) {

    return 400

  }


  const left =
    50

  const right =
    780


  return (
    left +
    index *
    (
      (right - left) /
      (count - 1)
    )
  )

}


// =========================================================
// 折线图：Y
// =========================================================

function getChartY(amount) {

  const max =
    getMaxSaleAmount()


  const value =
    Number(amount || 0)


  const top =
    30

  const bottom =
    220


  const height =
    bottom - top


  return (
    bottom -
    (
      value / max
    ) *
    height
  )

}


// =========================================================
// 折线图：点
// =========================================================

function getChartPoints() {

  const sales =
    marketStore.completedSales || []


  return sales
    .map(
      (sale, index) => {

        return (
          `${getChartX(index)},${getChartY(sale.amount)}`
        )

      }
    )
    .join(' ')

}


// =========================================================
// 折线图：辅助线
// =========================================================

function getGridY(index) {

  const top =
    30

  const bottom =
    220

  const count =
    4


  return (
    top +
    (
      index - 1
    ) *
    (
      (bottom - top) /
      count
    )
  )

}


// =========================================================
// 键盘：Esc 关闭头像预览
// =========================================================

function handleKeydown(event) {
  if (event.key !== 'Escape') {
    return
  }

  if (avatarPreviewVisible.value && !avatarUploading.value) {
    event.preventDefault()
    cancelAvatarPreview()
  }
}


// =========================================================
// 页面加载
// =========================================================

onMounted(async () => {

  window.addEventListener(
    'keydown',
    handleKeydown
  )

  if (
    !userStore.currentUser
  ) {

    router.push({
      name: 'auth'
    })

    return

  }


  await Promise.allSettled([

    marketStore.fetchMySales(),

    marketStore.fetchOrders(),

    loadMyProducts(),

    loadFavoriteProducts(),

    loadDevices(),

    loadVerificationStatus()

  ])


  window.addEventListener(
    'scroll',
    handleScroll,
    {
      passive: true
    }
  )

})


// =========================================================
// 页面销毁
// =========================================================

onUnmounted(() => {

  window.removeEventListener(
    'keydown',
    handleKeydown
  )

  window.removeEventListener(
    'scroll',
    handleScroll
  )

  releaseAvatarPreview()

})

</script>


<style scoped>

/* =========================================================
   页面
   ========================================================= */

.my-products-page {
  width: 100%;
  max-width: 1400px;
  margin: 0 auto;
  padding: 30px 24px 60px;
  box-sizing: border-box;
}


/* =========================================================
   用户头部
   ========================================================= */

.user-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 30px;
  padding: 30px;
  margin-bottom: 24px;
  border-radius: 24px;
  background: var(--card-bg, var(--surface));
  box-shadow: var(--shadow-card);
}


.user-info {
  display: flex;
  align-items: center;
  gap: 18px;
}


.avatar-block {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  flex-shrink: 0;
}


.avatar-file-input {
  display: none;
}


.avatar-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}


.avatar-action-btn {
  padding: 5px 9px;
  border: 1px solid var(--border, var(--border));
  border-radius: 16px;
  background: var(--surface, var(--surface));
  color: var(--ink, var(--ink));
  cursor: pointer;
  font-size: 12px;
  line-height: 1.4;
  white-space: nowrap;
  transition: .3s;
}


.avatar-action-btn:hover {
  border-color: var(--muted, #6b7280);
}


.avatar-action-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}


.avatar-remove-btn {
  color: var(--danger-deep);
}


.user-text .avatar-error {
  margin-top: 6px;
  color: var(--danger-deep);
  font-size: 13px;
  line-height: 1.5;
}


.user-text h1 {
  margin: 0 0 6px;
  font-size: 25px;
}


.user-text p {
  margin: 0;
  color: var(--muted);
}


.verification-state {
  color: var(--muted);
  font-weight: 600;
}


.verification-state.is-verified {
  color: var(--primary);
}


.user-stats {
  display: flex;
  gap: 35px;
}


.stat-item {
  text-align: center;
}


.stat-value {
  font-size: 22px;
  font-weight: 700;
}


.stat-label {
  margin-top: 5px;
  color: var(--muted);
  font-size: 13px;
}


/* =========================================================
   本校学生认证 / 退出登录
   ========================================================= */

.profile-actions {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  flex-shrink: 0;
  gap: 10px;
}


.verification-btn {
  flex-shrink: 0;
  padding: 10px 18px;
  border: none;
  border-radius: 16px;
  background: var(--primary-soft);
  color: var(--primary);
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
  box-shadow: var(--shadow-soft);
  transition: transform .3s ease-in-out, box-shadow .3s ease-in-out, background .3s ease-in-out, color .3s ease-in-out;
}


.verification-btn:hover:not(:disabled) {
  transform: translateY(-2px);
  background: var(--primary-soft-hover);
  color: var(--primary);
  box-shadow: var(--shadow-card);
}


.verification-btn:active:not(:disabled) {
  transform: translateY(0) scale(.96);
}


.verification-btn:focus-visible {
  outline: none;
  box-shadow: 0 0 0 4px var(--primary-ring);
}


.verification-btn:disabled {
  cursor: not-allowed;
  opacity: .72;
  box-shadow: none;
  transform: none;
}


.verification-btn.is-verified:disabled {
  opacity: 1;
  background: var(--primary-soft);
  color: var(--primary);
}


.verification-btn.is-pending:disabled {
  opacity: .9;
}


.verification-reject {
  max-width: 260px;
  margin: 0;
  color: var(--danger-deep);
  font-size: 12px;
  line-height: 1.55;
  text-align: right;
  overflow-wrap: anywhere;
}


.logout-btn {
  flex-shrink: 0;
  padding: 10px 18px;
  border: 1px solid var(--border);
  border-radius: 16px;
  background: var(--surface);
  color: var(--muted);
  cursor: pointer;
  font-size: 14px;
  white-space: nowrap;
  transition: .3s;
}


.logout-btn:hover {
  background: var(--panel);
  color: var(--ink);
}

.logout-all-btn {
  flex-shrink: 0;
  padding: 10px 18px;
  border: none;
  border-radius: 16px;
  background: var(--danger-soft);
  color: var(--danger-deep);
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  font-weight: 500;
  white-space: nowrap;
  transition: transform .3s ease-in-out, box-shadow .3s ease-in-out, background .3s ease-in-out, color .3s ease-in-out;
}

.logout-all-btn:hover:not(:disabled) {
  transform: translateY(-2px);
  background: var(--danger-soft);
  color: var(--danger-deep);
  box-shadow: var(--shadow-card);
}

.logout-all-btn:active:not(:disabled) {
  transform: translateY(0) scale(.96);
}

.logout-all-btn:disabled {
  cursor: not-allowed;
  opacity: .65;
  box-shadow: none;
  transform: none;
}

.logout-all-btn:focus-visible,
.load-more-btn:focus-visible {
  outline: none;
  box-shadow: 0 0 0 4px var(--primary-ring);
}


/* =========================================================
   销售统计
   ========================================================= */

.sales-card {
  padding: 26px;
  margin-bottom: 24px;
  border-radius: 24px;
  background: var(--card-bg, var(--surface));
  box-shadow: var(--shadow-card);
}


.section-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
}


.section-title h2 {
  margin: 0;
  font-size: 20px;
}


.section-title span {
  color: var(--muted);
  font-size: 14px;
}


/* =========================================================
   折线图
   ========================================================= */

.sales-line-chart {
  width: 100%;
  height: 280px;
  margin-top: 20px;
  overflow-x: auto;
}


.line-chart-svg {
  width: 100%;
  min-width: 600px;
  height: 280px;
  display: block;
}


.chart-grid-line {
  stroke: var(--panel);
  stroke-width: 1;
}


.chart-line {
  stroke: var(--ink);
  stroke-width: 3;
  stroke-linecap: round;
  stroke-linejoin: round;
}


.chart-point {
  fill: #fff;
  stroke: var(--ink);
  stroke-width: 3;
}


.chart-amount {
  fill: var(--ink);
  font-size: 12px;
  font-weight: 600;
}


.chart-date-text {
  fill: var(--muted);
  font-size: 11px;
}


.empty-sales {
  padding: 50px 0;
  text-align: center;
  color: var(--muted-2);
}


/* =========================================================
   Tabs
   ========================================================= */

.tabs {
  display: flex;
  gap: 10px;
  margin-bottom: 24px;
  padding: 6px;
  border-radius: 16px;
  background: var(--panel);
}


.tab {
  flex: 1;
  padding: 12px 20px;
  border: 0;
  border-radius: 16px;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  font-size: 15px;
  transition: .3s;
}


.tab:hover {
  color: var(--ink);
}


.tab.active {
  background: var(--surface);
  color: var(--ink);
  font-weight: 600;
  box-shadow: var(--shadow-card);
}


.tab-count {
  margin-left: 5px;
  color: var(--muted-2);
}


/* =========================================================
   区域
   ========================================================= */

.products-section,
.orders-section {
  min-height: 300px;
}


.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}


.section-header h2 {
  margin: 0 0 5px;
  font-size: 21px;
}


.section-header p {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
}


/* =========================================================
   商品网格
   ========================================================= */

.product-grid {
  display: grid;
  grid-template-columns: repeat(
    auto-fill,
    minmax(250px, 1fr)
  );
  gap: 20px;
}


.product-card {
  overflow: hidden;
  border-radius: 24px;
  background: var(--surface);
  box-shadow: var(--shadow-card);
  transition:
    transform .3s,
    box-shadow .3s;
}


.product-card:hover {
  transform: translateY(-3px);
  box-shadow: var(--shadow-card);
}


.favorite-product-card {
  cursor: pointer; box-shadow: var(--shadow-card); border-radius: 24px;
}


.favorite-product-card:hover {
  transform: translateY(-4px);
}


/* =========================================================
   商品图片
   ========================================================= */

.product-image-wrapper {
  position: relative;
  width: 100%;
  height: 210px;
  overflow: hidden;
  background: var(--panel);
}


.product-image {
  width: 100%;
  height: 100%;
  object-fit: cover;
}


.no-image {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--muted-2);
}


/* =========================================================
   商品状态
   ========================================================= */

.status-badge {
  position: absolute;
  top: 12px;
  right: 12px;
  padding: 5px 9px;
  border-radius: 16px;
  font-size: 12px;
  font-weight: 600;
  background: var(--surface);
}


.status-on-sale {
  color: var(--success);
}


.status-sold {
  color: var(--muted);
}


.status-pending {
  color: var(--warn);
}

.status-trading {
  color: var(--primary-deep);
}


.status-rejected {
  color: var(--danger-deep);
}


.status-other {
  color: var(--muted);
}


/* =========================================================
   商品内容
   ========================================================= */

.product-content {
  padding: 16px;
}


.product-name {
  margin: 0 0 8px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 17px;
}


.product-category {
  margin-bottom: 10px;
  color: var(--muted);
  font-size: 13px;
}


.product-price-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 10px;
}


.product-price {
  color: var(--ink);
  font-size: 21px;
  font-weight: 700;
}


.original-price {
  color: var(--muted-2);
  font-size: 13px;
  text-decoration: line-through;
}


.product-meta {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
  color: var(--muted);
  font-size: 12px;
}


.product-publish {
  margin: -2px 0 10px;
  color: var(--muted);
  font-size: 12px;
}


.product-description {
  height: 40px;
  margin-bottom: 15px;
  overflow: hidden;
  color: var(--muted);
  font-size: 13px;
  line-height: 20px;
}


.product-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}


.clickable-product {
  cursor: pointer;
}


.product-name.clickable-product:hover {
  color: var(--primary);
}


/* =========================================================
   通用按钮
   ========================================================= */

.btn {
  border: 0;
  border-radius: 16px;
  padding: 9px 15px;
  cursor: pointer;
  transition: .3s;
}


.btn:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}


/* =========================================================
   标记已售
   ========================================================= */

.btn-sold {
  background: var(--primary);
  color: #fff;
}


.btn-sold:hover {
  opacity: 0.85;
}


/* =========================================================
   删除按钮
   ========================================================= */

.btn-delete {
  background: var(--danger-soft);
  color: var(--danger-deep);
}


.btn-delete:hover {
  background: var(--danger-soft);
}


.btn-delete:disabled {
  background: var(--panel);
  color: var(--muted-2);
}


/* =========================================================
   修改
   ========================================================= */

.btn-edit {
  background: var(--primary-soft);
  color: var(--primary-deep);
}


.btn-edit:hover {
  background: var(--primary-soft);
}


.sold-text {
  color: var(--muted);
  font-size: 13px;
}


.status-text {
  color: var(--muted);
  font-size: 13px;
}


/* =========================================================
   加载更多
   ========================================================= */

.no-more {
  padding: 28px 0;
  text-align: center;
  color: var(--muted-2);
  font-size: 13px;
}


/* =========================================================
   空状态
   ========================================================= */

.empty {
  padding: 80px 20px;
  text-align: center;
}


.empty-icon {
  margin-bottom: 15px;
  font-size: 45px;
}


.empty h3 {
  margin: 0 0 8px;
}


.empty p {
  margin: 0;
  color: var(--muted-2);
}


/* =========================================================
   收藏商品操作
   ========================================================= */

.favorite-actions {
  display: flex;
  gap: 8px;
}


.favorite-actions .btn {
  flex: 1;
}


.btn-cancel-favorite {
  background: var(--panel);
  color: var(--muted);
}


.btn-cancel-favorite:hover {
  background: var(--panel);
}


/* =========================================================
   举报商品按钮
   ========================================================= */

.btn-report {
  background: var(--danger-soft);
  color: var(--danger-deep);
}


.btn-report:hover {
  background: var(--danger-soft);
}


/* =========================================================
   举报弹窗
   ========================================================= */

.report-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: rgba(30, 41, 59, 0.45);
}


.report-dialog {
  width: 100%;
  max-width: 500px;
  overflow: hidden;
  border-radius: 24px;
  background: var(--surface);
  box-shadow: var(--shadow-card);
}


.report-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 22px;
  border-bottom: 1px solid var(--border);
}


.report-header h3 {
  margin: 0;
  font-size: 19px;
}


.report-close {
  width: 32px;
  height: 32px;
  border: 0;
  border-radius: 16px;
  background: transparent;
  color: var(--muted);
  font-size: 25px;
  line-height: 1;
  cursor: pointer;
}


.report-close:hover {
  background: var(--panel);
}


.report-close:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}


/* =========================================================
   举报商品信息
   ========================================================= */

.report-product {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 15px;
  margin: 20px 22px;
  padding: 14px;
  border-radius: 16px;
  background: var(--panel);
}


.report-product-name {
  overflow: hidden;
  color: var(--ink);
  font-size: 15px;
  font-weight: 600;
  white-space: nowrap;
  text-overflow: ellipsis;
}


.report-product-price {
  flex-shrink: 0;
  color: var(--ink);
  font-size: 16px;
  font-weight: 700;
}


/* =========================================================
   举报表单
   ========================================================= */

.report-form {
  position: relative;
  padding: 0 22px;
}


.report-form label {
  display: block;
  margin-bottom: 8px;
  color: var(--muted);
  font-size: 14px;
  font-weight: 600;
}


.report-form textarea {
  width: 100%;
  box-sizing: border-box;
  resize: vertical;
  padding: 12px;
  border: none;
  border-radius: 16px;
  outline: none;
  color: var(--ink);
  font-family: inherit;
  font-size: 14px;
  line-height: 21px;
  transition: border-color .3s;
}


.report-form textarea:focus {
  border-color: var(--primary);
}


.report-form textarea:disabled {
  background: var(--bg);
  cursor: not-allowed;
}


.report-counter {
  margin-top: 5px;
  text-align: right;
  color: var(--muted-2);
  font-size: 12px;
}


/* =========================================================
   举报操作
   ========================================================= */

.report-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 20px 22px 22px;
}


.report-cancel-btn,
.report-submit-btn {
  padding: 9px 18px;
  border: 0;
  border-radius: 16px;
  cursor: pointer;
  font-size: 14px;
  transition: .3s;
}


.report-cancel-btn {
  background: var(--panel);
  color: var(--muted);
}


.report-cancel-btn:hover {
  background: var(--panel);
}


.report-submit-btn {
  background: var(--primary);
  color: #fff;
}


.report-submit-btn:hover {
  opacity: 0.88;
}


.report-cancel-btn:disabled,
.report-submit-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}


/* =========================================================
   订单
   ========================================================= */

.orders-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.orders-load-more {
  display: flex;
  justify-content: center;
  padding: 22px 0 4px;
}

.load-more-btn {
  padding: 10px 26px;
  border: none;
  border-radius: 16px;
  background: var(--primary-soft);
  color: var(--primary);
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  box-shadow: var(--shadow-soft);
  transition: transform .3s ease-in-out, box-shadow .3s ease-in-out, background .3s ease-in-out;
}

.load-more-btn:hover:not(:disabled) {
  transform: translateY(-2px);
  background: var(--primary-soft-hover);
  box-shadow: var(--shadow-card);
}

.load-more-btn:disabled {
  cursor: not-allowed;
  opacity: .65;
  box-shadow: none;
  transform: none;
}

.all-loaded-tip {
  color: var(--muted-2);
  font-size: 13px;
}


.order-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 20px;
  border-radius: 24px;
  background: var(--surface);
  box-shadow: var(--shadow-card);
  cursor: pointer;
  transition:
    transform .3s,
    box-shadow .3s;
}


.order-card:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-card);
}


.order-card:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}


.order-main {
  min-width: 0;
  flex: 1;
}


.order-name {
  margin-bottom: 8px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 16px;
  font-weight: 600;
}


.order-info {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 20px;
  color: var(--muted-2);
  font-size: 12px;
}


.order-right {
  min-width: 140px;
  text-align: right;
}


.order-price {
  margin-bottom: 5px;
  font-size: 17px;
  font-weight: 700;
}


.order-status {
  font-size: 12px;
}


.order-status.pending {
  color: var(--warn);
}


.order-status.received {
  color: var(--primary-deep);
}


.order-status.completed {
  color: var(--success);
}


.order-status.cancelled {
  color: var(--danger-deep);
}


/* =========================================================
   订单操作
   ========================================================= */

.order-action-btn {
  margin-top: 8px;
  padding: 7px 12px;
  border: 0;
  border-radius: 16px;
  background: var(--primary);
  color: #fff;
  cursor: pointer;
  font-size: 12px;
  transition: .3s;
}


.order-action-btn:hover {
  opacity: 0.88;
}


/* =========================================================
   联系买家按钮
   ========================================================= */

.chat-order-btn {
  background: var(--panel);
  color: var(--ink);
  border: 1px solid var(--border);
}


.chat-order-btn:hover {
  background: var(--panel);
}


/* =========================================================
   Loading
   ========================================================= */

.loading {
  padding: 80px 20px;
  text-align: center;
  color: var(--muted);
}


/* =========================================================
   响应式
   ========================================================= */

@media (max-width: 1100px) {

  .user-header {
    flex-wrap: wrap;
  }


  .user-stats {
    flex: 1;
  }


  .profile-actions {
    margin-left: auto;
  }

}


@media (max-width: 900px) {

  .user-header {
    flex-direction: column;
    align-items: flex-start;
  }


  .user-stats {
    width: 100%;
    justify-content: space-between;
    gap: 10px;
  }


  .profile-actions {
    margin-left: 0;
  }


  .verification-reject {
    max-width: none;
    text-align: left;
  }

}


@media (max-width: 600px) {

  .my-products-page {
    padding: 20px 12px 40px;
  }


  .user-header {
    padding: 20px;
  }


  .user-stats {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 20px;
  }


  .profile-actions {
    width: 100%;
  }


  .verification-btn,
  .logout-btn,
  .logout-all-btn {
    width: 100%;
  }


  .product-grid {
    grid-template-columns: 1fr;
  }


  .tabs {
    overflow-x: auto;
  }


  .tab {
    min-width: 110px;
  }


  .order-card {
    align-items: flex-start; box-shadow: var(--shadow-card); border-radius: 24px;
}


  .order-info {
    flex-direction: column;
    gap: 5px;
  }


  .order-right {
    min-width: 100px;
  }


  .favorite-actions {
    flex-direction: column;
  }


  .report-overlay {
    padding: 12px;
  }


  .report-dialog {
    max-width: none; box-shadow: var(--shadow-card); border-radius: 24px;
}

}


/* =========================================================
   登录设备
   ========================================================= */

.devices-section {
  min-height: 300px;
}


.devices-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}


.device-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 20px;
  border-radius: 24px;
  background: var(--surface);
  box-shadow: var(--shadow-card);
}


.device-main {
  min-width: 0;
  flex: 1;
}


.device-name {
  margin-bottom: 8px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 16px;
  font-weight: 600;
}


.device-info {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  color: var(--muted-2);
  font-size: 12px;
}


.device-remove-btn {
  flex-shrink: 0;
  padding: 9px 15px;
  border: 0;
  border-radius: 16px;
  background: var(--danger-soft);
  color: var(--danger-deep);
  cursor: pointer;
  font-size: 13px;
  transition: .3s;
}


.device-remove-btn:hover {
  opacity: 0.85;
}


.device-remove-btn:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}


.device-refresh-btn {
  flex-shrink: 0;
  padding: 8px 16px;
  border: 1px solid var(--border);
  border-radius: 16px;
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
  font-size: 13px;
  transition: .3s;
}


.device-refresh-btn:hover {
  background: var(--panel);
}


.device-refresh-btn:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}


.device-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 20px;
  border-radius: 16px;
  background: var(--danger-soft);
  color: var(--danger-deep);
  font-size: 13px;
}


.device-error button {
  flex-shrink: 0;
  padding: 6px 12px;
  border: 0;
  border-radius: 12px;
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
  font-size: 12px;
}


@media (max-width: 600px) {
  .device-card {
    flex-direction: column;
    align-items: stretch;
  }

  .device-remove-btn {
    width: 100%;
  }

  .device-error {
    flex-direction: column;
    align-items: flex-start;
  }
}


/* =========================================================
   头像预览弹窗
   ========================================================= */

.avatar-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: rgba(30, 41, 59, 0.45);
}


.avatar-dialog {
  width: 100%;
  max-width: 620px;
  max-height: calc(100vh - 40px);
  overflow-y: auto;
  border-radius: 24px;
  background: var(--card-bg, var(--surface));
  box-shadow: var(--shadow-card);
}


.avatar-dialog-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 22px;
  border-bottom: 1px solid var(--border);
}


.avatar-dialog-header h3 {
  margin: 0;
  font-size: 19px;
}


.avatar-dialog-close {
  width: 32px;
  height: 32px;
  border: 0;
  border-radius: 16px;
  background: transparent;
  color: var(--muted);
  font-size: 25px;
  line-height: 1;
  cursor: pointer;
}


.avatar-dialog-close:hover {
  background: var(--panel);
}


.avatar-dialog-close:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}


.avatar-dialog-body {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  gap: 20px;
  align-items: start;
  padding: 20px 22px;
}


.avatar-preview-frame {
  width: 100%;
  aspect-ratio: 1 / 1;
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: 16px;
  background: var(--panel);
}


.avatar-preview-img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}


.avatar-preview-info {
  min-width: 0;
}


.avatar-preview-title {
  margin: 0 0 8px;
  font-size: 15px;
  font-weight: 600;
}


.avatar-preview-note {
  margin: 0 0 8px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}


.avatar-preview-file {
  margin: 0;
  color: var(--muted-2);
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}


.avatar-dialog-error {
  margin: 10px 0 0;
  padding: 8px 10px;
  border-radius: 16px;
  background: var(--danger-soft);
  color: var(--danger-deep);
  font-size: 13px;
  line-height: 1.5;
}


.avatar-dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 0 22px 22px;
}


.avatar-cancel-btn,
.avatar-confirm-btn {
  padding: 9px 18px;
  border: 0;
  border-radius: 16px;
  cursor: pointer;
  font-size: 14px;
  transition: .3s;
}


.avatar-cancel-btn {
  background: var(--panel);
  color: var(--muted);
}


.avatar-cancel-btn:hover {
  background: var(--panel);
}


.avatar-confirm-btn {
  background: var(--primary);
  color: #fff;
}


.avatar-confirm-btn:hover {
  opacity: 0.88;
}


.avatar-cancel-btn:disabled,
.avatar-confirm-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}


@media (max-width: 600px) {

  .avatar-overlay {
    padding: 12px;
  }


  .avatar-dialog-body {
    grid-template-columns: 1fr;
  }


  .avatar-preview-frame {
    max-width: 220px;
    margin: 0 auto;
  }

}

/* 柔和风格：小按钮去掉描边，靠浮起和柔光表达状态 */
.avatar-action-btn {
  padding: 6px 14px;
  border: none;
  border-radius: 16px;
  background: var(--primary-soft);
  color: var(--primary);
  font-size: 12px;
  font-weight: 500;
  transition: transform .3s ease-in-out, box-shadow .3s ease-in-out, background .3s ease-in-out;
}

.avatar-action-btn:hover:not(:disabled) {
  transform: translateY(-2px);
  background: var(--primary-soft-hover);
  color: var(--primary);
  border: none;
  box-shadow: var(--shadow-soft);
}

.avatar-action-btn:active:not(:disabled) {
  transform: translateY(0) scale(0.96);
}

.logout-btn {
  border: none;
  background: var(--surface);
  box-shadow: var(--shadow-soft);
  font-weight: 500;
  transition: transform .3s ease-in-out, box-shadow .3s ease-in-out, background .3s ease-in-out, color .3s ease-in-out;
}

.logout-btn:hover {
  transform: translateY(-2px);
  background: var(--danger-soft);
  color: var(--danger-deep);
  box-shadow: var(--shadow-card);
}

.logout-btn:active {
  transform: translateY(0) scale(0.96);
}
</style>
