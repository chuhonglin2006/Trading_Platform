import { defineStore } from 'pinia'
import { ref, computed, watch } from 'vue'
import { productsApi } from '../api/products.js'
import { favoritesApi } from '../api/favorites.js'
import { ordersApi } from '../api/orders.js'
import { salesApi } from '../api/sales.js'
import { reportsApi } from '../api/reports.js'
import { usersApi } from '../api/users.js'
import { categoriesApi } from '../api/categories.js'
import { announcementsApi } from '../api/announcements.js'
import { campusesApi } from '../api/campuses.js'
import { useUserStore } from './user.js'
import { clearUserData } from '../utils/session.js'
import { pickAvatar } from '../utils/avatar.js'

function readArray(key) {
  try {
    const value = localStorage.getItem(key)
    const parsed = value ? JSON.parse(value) : []
    return Array.isArray(parsed) ? parsed : []
  } catch {
    localStorage.removeItem(key)
    return []
  }
}

function normalizeList(result) {
  // 兼容 FastAPI 直接返回数组、常见分页结构和 { data: [...] } 包装。
  if (Array.isArray(result)) return result

  const candidates = [
    result?.data,
    result?.items,
    result?.results,
    result?.products,
    result?.list,
    result?.categories,
    result?.orders,
    result?.favorites,
    result?.announcements,
    result?.campuses,
  ]

  for (const candidate of candidates) {
    if (Array.isArray(candidate)) return candidate
  }

  // 有些接口会再包一层 data，例如 { data: { items: [...] } }。
  if (result?.data && typeof result.data === 'object') {
    return normalizeList(result.data)
  }

  return []
}

function unwrapData(result) {
  let value = result
  // 兼容 { code, data: ... } 以及少数多层包装的接口返回。
  for (let depth = 0; depth < 3; depth += 1) {
    if (
      value &&
      typeof value === 'object' &&
      !Array.isArray(value) &&
      value.id == null &&
      value.data != null
    ) {
      value = value.data
    } else {
      break
    }
  }
  return value
}

function assertSuccess(result, fallbackMessage) {
  // 只在返回体里带了 code 时才校验；201（创建成功）等 2xx 也算成功，
  // 以前只认 200，后端把创建接口改成 201 时会误报“创建订单失败”。
  const code = Number(result?.code)
  if (result?.code !== undefined && !(code >= 200 && code < 300)) {
    throw new Error(result.message || fallbackMessage)
  }

  return result
}

export const useMarketStore = defineStore('market', () => {
  const userStore = useUserStore()

  // =========================
  // 商品
  // =========================

  const products = ref([])
  const total = ref(0)
  const page = ref(1)
  const pageSize = ref(20)
  const loadingMore = ref(false)

  // =========================
  // 我的商品
  // =========================

  const myProducts = ref([])
  const myProductsTotal = ref(0)
  const myProductsPage = ref(1)
  const myProductsPageSize = ref(20)
  const myProductsLoadingMore = ref(false)

  // =========================
  // 本地数据
  // =========================

  const favorites = ref(
    new Set(
      readArray('cm_favs')
        .map((id) => Number(id))
        .filter(Number.isFinite)
    )
  )

  const orders = ref(readArray('cm_orders'))
  const mySales = ref(readArray('cm_mysales'))
  const reports = ref(readArray('cm_reports'))

  // 订单 / 销售分页状态（后端一次只返回一页，不再全量加载）
  const ordersTotal = ref(orders.value.length)
  const ordersPage = ref(1)
  const ordersPageSize = ref(10)
  const ordersHasMore = ref(false)
  const ordersLoadingMore = ref(false)

  const mySalesTotal = ref(mySales.value.length)
  const mySalesPage = ref(1)
  const mySalesPageSize = ref(10)
  const mySalesHasMore = ref(false)
  const mySalesLoadingMore = ref(false)

  // 销售统计接口返回的汇总（不依赖分页后的当前页列表）
  const salesStats = ref(null)

  // =========================
  // 搜索 / 分类
  // =========================

  const searchText = ref('')
  const activeCategory = ref('all')

  // =========================
  // 猜你喜欢（搜索推荐）
  // =========================

  const recommendations = ref([])
  const recommendationsLoading = ref(false)
  const clearingSearchHistory = ref(false)
  let recommendationSeq = 0

  // =========================
  // 卖家缓存
  // =========================

  const sellerCache = ref(new Map())
  const sellerProductsCache = ref(new Map())

  // =========================
  // 分类 / 公告
  // =========================

  const categories = ref([])
  const announcements = ref([])
  const campuses = ref([])
  const campusesLoading = ref(false)
  const campusesLoaded = ref(false)
  const campusesError = ref('')
  let campusesRequest = null

  // =========================
  // 分页
  // =========================

  const hasMore = computed(() => {
    return products.value.length < total.value
  })

  const myProductsHasMore = computed(() => {
    return myProducts.value.length < myProductsTotal.value
  })

  // =========================
  // 本地持久化
  // =========================

  function saveLocal(key, value) {
    if (!userStore.currentUser) return
    localStorage.setItem(key, JSON.stringify(value))
  }


  function persistLocal() {
    localStorage.setItem(
      'cm_favs',
      JSON.stringify([...favorites.value])
    )

    saveLocal('cm_orders', orders.value)

    localStorage.setItem(
      'cm_mysales',
      JSON.stringify(mySales.value)
    )

    localStorage.setItem(
      'cm_reports',
      JSON.stringify(reports.value)
    )
  }

    function resetUserData() {
    favorites.value = new Set()
    orders.value = []
    mySales.value = []
    ordersTotal.value = 0
    ordersPage.value = 1
    ordersHasMore.value = false
    ordersLoadingMore.value = false
    mySalesTotal.value = 0
    mySalesPage.value = 1
    mySalesHasMore.value = false
    mySalesLoadingMore.value = false
    salesStats.value = null
    reports.value = []
    myProducts.value = []
    myProductsTotal.value = 0
    myProductsPage.value = 1
    myProductsLoadingMore.value = false
    clearRecommendations()
    clearingSearchHistory.value = false
    // 只清业务数据缓存，不动令牌（换账号时新账号的令牌刚写入）
    clearUserData()
  }
  // 用 watch 统一处理：退出登录、登录过期、被踢下线、换账号，
  // 不管走哪条路径，只要当前用户变了就清空
  watch(
    () => userStore.currentUser?.id ?? null,
    (newId, oldId) => {
      if (oldId !== null && newId !== oldId) {
        resetUserData()
      }
    }
  )

  // =========================
  // 商品数据转换
  // =========================

  function convertProduct(product = {}) {
    const category = product.category || {}
    const seller = product.seller || {}

    /*
     * 公共商品只从商品本身的 seller_id / seller.id 获取卖家。
     * 不根据当前登录用户推断卖家身份，否则缺失 seller_id 的其他用户商品
     * 可能被错误识别为自己的商品。仅 fetchMyProducts 会对本人商品兜底。
     */

    let sellerId =
      product.seller_id ??
      product.seller?.id ??
      seller.id ??
      null

    // 公共商品数据缺少 seller_id 时不能擅自认定为当前用户的商品。
    // 仅 fetchMyProducts 会在“我的商品”接口中安全地补充当前用户 ID。

    return {
      id: product.id,

      name: product.name || '',

      price: Number(product.price || 0),

      originalPrice: Number(product.original_price || 0),

      description: product.description || '',

      status: product.status || 'on_sale',

      reviewStatus: product.review_status || '',

      activeOrderStatus:
        product.active_order_status ??
        product.activeOrderStatus ??
        null,

      viewCount: Number(product.view_count || 0),

      campus: product.campus || '',

      publishProvince:
        product.publish_province ||
        product.publishProvince ||
        '未知',

      createdAt: product.created_at || null,

      images: Array.isArray(product.images)
        ? product.images
        : [],

      thumbnail:
        (Array.isArray(product.thumbnail_images) &&
          product.thumbnail_images[0]) ||
        (Array.isArray(product.images) && product.images[0]) ||
        '',

      category:
        category.key ||
        product.category_key ||
        'all',

      categoryId:
        category.id ??
        product.category_id ??
        null,

      categoryName:
        category.name ||
        '未分类',

      sellerId: sellerId,

      sellerName:
        seller.username ||
        seller.name ||
        product.seller_name ||
        '用户',

      sellerAvatar:
        pickAvatar(seller) ||
        pickAvatar(product) ||
        '',
    }
  }

  // =========================
  // 订单转换
  // =========================

  function convertOrder(order = {}) {
    return {
      ...order,

      id: order.id,

      productId:
        order.product_id ??
        order.productId,

      buyerId:
        order.buyer_id ??
        order.buyerId ??
        null,

      sellerId:
        order.seller_id ??
        order.sellerId ??
        null,

      name:
        order.product?.name ||
        order.product_name ||
        order.name ||
        '',

      price: Number(
        order.price ??
        order.product?.price ??
        0
      ),

      status:
        order.status ||
        'pending',

      createdAt:
        order.created_at ||
        order.createdAt ||
        '',

      sellerName:
        order.seller?.username ||
        order.seller_name ||
        order.sellerName ||
        '用户',

      product: order.product
        ? convertProduct(order.product)
        : undefined,
    }
  }

  // =========================
  // 销售转换
  // =========================

  function convertSale(sale = {}) {
    return {
      ...sale,

      id: sale.id,

      buyerName:
        sale.buyer_name ||
        sale.buyerName ||
        '用户',

      day:
        sale.day ||
        sale.created_at ||
        '',

      amount: Number(
        sale.amount ||
        sale.price ||
        0
      ),

      createdAt:
        sale.created_at ||
        sale.createdAt ||
        null,
    }
  }

  // =========================
  // 获取商品列表
  // =========================

  async function fetchProducts(
    currentPage = 1,
    currentPageSize = 20,
    append = false
  ) {
    const result = await productsApi.list({
      page: currentPage,
      page_size: currentPageSize,
    })

    assertSuccess(result, '获取商品失败')

    const converted =
      normalizeList(result).map(convertProduct)

    products.value = append
      ? [...products.value, ...converted]
      : converted

    total.value = Number(
      result?.total ??
      result?.data?.total ??
      products.value.length
    )

    page.value = Number(
      result?.page ??
      result?.data?.page ??
      currentPage
    )

    pageSize.value = Number(
      result?.page_size ??
      result?.data?.page_size ??
      currentPageSize
    )

    return result
  }

  // =========================
  // 搜索商品
  // =========================

  // 搜索请求序号：防止较早发出的慢请求覆盖较新的搜索结果。
  let searchSeq = 0

  async function searchProducts(productName) {
    const keyword = String(productName || '').trim()
    const seq = ++searchSeq

    if (!keyword) {
      return fetchProducts(1, pageSize.value, false)
    }

    const result = await productsApi.search(keyword)

    // 已经有更新的搜索发出时，忽略这个过期请求的结果。
    if (seq !== searchSeq) return result

    assertSuccess(result, '搜索商品失败')

    products.value = normalizeList(result).map(convertProduct)

    total.value = Number(
      result?.total ??
      result?.data?.total ??
      products.value.length
    )

    page.value = Number(result?.page ?? result?.data?.page ?? 1)

    return result
  }

  // =========================
  // 猜你喜欢 / 搜索记录
  // =========================

  function clearRecommendations() {
    // 让仍在途的旧推荐请求失效，避免退出登录后旧结果回填。
    recommendationSeq += 1
    recommendations.value = []
    recommendationsLoading.value = false
  }

  async function fetchRecommendations() {
    if (!userStore.currentUser) {
      clearRecommendations()
      return []
    }

    const seq = ++recommendationSeq
    recommendationsLoading.value = true

    try {
      const result = await productsApi.recommendations()

      // 已有更新请求或用户已退出时，忽略这个过期结果。
      if (seq !== recommendationSeq) return recommendations.value

      assertSuccess(result, '获取推荐商品失败')
      recommendations.value = normalizeList(result).map(convertProduct)
      return recommendations.value
    } finally {
      if (seq === recommendationSeq) {
        recommendationsLoading.value = false
      }
    }
  }

  async function clearSearchHistory() {
    if (clearingSearchHistory.value) return null

    clearingSearchHistory.value = true
    try {
      const result = await productsApi.clearSearchHistory()
      assertSuccess(result, '清除搜索记录失败')
      // 后端已清除搜索记录与推荐缓存，前端同步隐藏推荐区块。
      clearRecommendations()
      return result
    } finally {
      clearingSearchHistory.value = false
    }
  }

  // =========================
  // 获取我的商品
  // =========================

  async function fetchMyProducts(
    currentPage = 1,
    currentPageSize = 20,
    append = false
  ) {
    const result = await productsApi.my({
      page: currentPage,
      page_size: currentPageSize,
    })

    assertSuccess(
      result,
      '获取我的商品失败'
    )

    const list =
      normalizeList(result)

    /*
     * 这里专门处理“我的商品”。
     *
     * 因为 /api/my 是当前用户自己的商品，
     * 所以即使后端暂时没有返回 seller_id，
     * 也可以安全使用当前登录用户 ID。
     */

    const converted = list.map((item) => {
      const convertedProduct =
        convertProduct(item)

      if (
        (convertedProduct.sellerId === null ||
          convertedProduct.sellerId === undefined) &&
        userStore.currentUser?.id !== undefined
      ) {
        convertedProduct.sellerId =
          userStore.currentUser.id
      }

      return convertedProduct
    })

    myProducts.value = append
      ? [...myProducts.value, ...converted]
      : converted

    myProductsTotal.value = Number(
      result?.total ??
      result?.data?.total ??
      myProducts.value.length
    )

    myProductsPage.value = Number(
      result?.page ??
      result?.data?.page ??
      currentPage
    )

    myProductsPageSize.value = Number(
      result?.page_size ??
      result?.data?.page_size ??
      currentPageSize
    )

    return result
  }

  // =========================
  // 加载更多商品
  // =========================

  async function loadMoreProducts() {
    if (
      loadingMore.value ||
      !hasMore.value
    ) {
      return
    }

    loadingMore.value = true

    try {
      await fetchProducts(
        page.value + 1,
        pageSize.value,
        true
      )
    } finally {
      loadingMore.value = false
    }
  }

  // =========================
  // 加载更多我的商品
  // =========================

  async function loadMoreMyProducts() {
    if (
      myProductsLoadingMore.value ||
      !myProductsHasMore.value
    ) {
      return
    }

    myProductsLoadingMore.value = true

    try {
      await fetchMyProducts(
        myProductsPage.value + 1,
        myProductsPageSize.value,
        true
      )
    } finally {
      myProductsLoadingMore.value = false
    }
  }

  // =========================
  // 商品详情
  // =========================

  async function fetchProductDetail(productId) {
    if (
      productId === undefined ||
      productId === null ||
      productId === ''
    ) {
      throw new Error('商品 ID 无效')
    }

    const result =
      await productsApi.detail(productId)

    assertSuccess(
      result,
      '获取商品详情失败'
    )

    const detail = unwrapData(result)

    if (!detail || typeof detail !== 'object' || detail.id == null) {
      throw new Error('商品详情接口未返回有效商品数据')
    }

    const converted = convertProduct(detail)

    const index =
      products.value.findIndex(
        (item) =>
          String(item.id) ===
          String(productId)
      )

    if (index >= 0) {
      products.value[index] =
        converted
    }

    const myIndex =
      myProducts.value.findIndex(
        (item) =>
          String(item.id) ===
          String(productId)
      )

    if (myIndex >= 0) {
      myProducts.value[myIndex] =
        converted
    }

    return converted
  }

  // =========================
  // 上一页 / 下一页
  // =========================

  async function nextPage() {
    const maxPage =
      Math.ceil(
        total.value /
        pageSize.value
      )

    if (page.value < maxPage) {
      await fetchProducts(
        page.value + 1,
        pageSize.value,
        false
      )
    }
  }

  async function previousPage() {
    if (page.value > 1) {
      await fetchProducts(
        page.value - 1,
        pageSize.value,
        false
      )
    }
  }

  // =========================
  // 商品筛选
  // =========================

  const filteredProducts = computed(() => {
    return products.value.filter((product) => {
      if (
        activeCategory.value !== 'all' &&
        product.category !== activeCategory.value
      ) {
        return false
      }
      return true
    })
  })

  // =========================
  // 根据商品 ID 获取商品
  // =========================

  function productById(id) {
    return (
      products.value.find(
        (product) =>
          String(product.id) ===
          String(id)
      ) ||
      myProducts.value.find(
        (product) =>
          String(product.id) ===
          String(id)
      )
    )
  }

  // =========================
  // 获取卖家信息
  // =========================

  async function fetchSellerInfo(sellerId) {
    /*
     * 严格禁止把商品 ID 当卖家 ID。
     */

    if (
      sellerId === undefined ||
      sellerId === null ||
      sellerId === ''
    ) {
      throw new Error('卖家 ID 无效')
    }

    const numericSellerId =
      Number(sellerId)

    if (
      !Number.isFinite(numericSellerId) ||
      numericSellerId <= 0
    ) {
      throw new Error('卖家 ID 无效')
    }

    const key =
      String(numericSellerId)

    if (
      sellerCache.value.has(key)
    ) {
      return sellerCache.value.get(key)
    }

    const result =
      await usersApi.detail(
        numericSellerId
      )

    assertSuccess(
      result,
      '获取卖家信息失败'
    )

    const data =
      result?.data ||
      result?.user ||
      result

    const seller = {
      id:
        data?.id ??
        numericSellerId,

      name:
        data?.username ||
        data?.name ||
        '用户',

      campus:
        data?.campus ||
        '—',

      score: Number(
        data?.score ??
        data?.credit_score ??
        100
      ),

      ipProvince:
        data?.ip_province ||
        data?.ipProvince ||
        '未知',

      isVerified: Boolean(
        data?.is_verified ??
        data?.isVerified
      ),

      avatar:
        pickAvatar(data) ||
        '',
    }

    sellerCache.value.set(
      key,
      seller
    )

    return seller
  }

  // =========================
  // 获取卖家商品
  // =========================

  async function fetchSellerProducts(
    sellerId,
    currentPage = 1,
    currentPageSize = 20
  ) {
    if (
      sellerId === undefined ||
      sellerId === null ||
      sellerId === ''
    ) {
      throw new Error('卖家 ID 无效')
    }

    const numericSellerId =
      Number(sellerId)

    if (
      !Number.isFinite(numericSellerId) ||
      numericSellerId <= 0
    ) {
      throw new Error('卖家 ID 无效')
    }

    const result =
      await productsApi.bySeller(
        numericSellerId,
        {
          page: currentPage,
          page_size: currentPageSize,
        }
      )

    assertSuccess(
      result,
      '获取卖家商品失败'
    )

    const list =
      normalizeList(result)
        .map(convertProduct)

    sellerProductsCache.value.set(
      String(numericSellerId),
      list
    )

    return list
  }

  // =========================
  // 获取商品对应卖家
  // =========================

  function sellerOf(product) {
    if (!product) {
      return {
        id: null,
        name: '用户',
        campus: '—',
        score: 100,
        ipProvince: '未知',
        avatar: '',
      }
    }

    return {
      id:
        product.sellerId ??
        null,

      name:
        product.sellerName ||
        '用户',

      campus:
        product.campus ||
        '—',

      score: 100,
      ipProvince: '未知',
      avatar:
        product.sellerAvatar ||
        pickAvatar(product) ||
        '',
    }
  }

  // =========================
  // 根据卖家 ID 获取商品
  // =========================

  function productsBySeller(sellerId) {
    return (
      sellerProductsCache.value.get(
        String(sellerId)
      ) ||
      products.value.filter(
        (product) =>
          String(product.sellerId) ===
          String(sellerId)
      )
    )
  }

  // =========================
  // 根据 ID 获取缓存卖家
  // =========================

  function sellerInfoById(sellerId) {
    return (
      sellerCache.value.get(
        String(sellerId)
      ) || null
    )
  }

  // =========================
  // 销售统计
  // =========================

  const completedSales = computed(() => {
    return mySales.value.filter(
      sale => sale.status === 'completed'
    )
  })

  const soldCount = computed(() => {
    return myProducts.value.filter(
      product => product.status === 'sold'
    ).length
  })

  const totalRevenue = computed(() => {
    if (
      salesStats.value &&
      salesStats.value.total_amount !== undefined &&
      salesStats.value.total_amount !== null
    ) {
      return Number(salesStats.value.total_amount || 0)
    }
    return completedSales.value.reduce(
      (sum, sale) =>
        sum +
        Number(sale.amount || 0),
      0
    )
  })

  const completedSalesCount = computed(() => {
    const count = Number(salesStats.value?.completed_orders)
    return Number.isFinite(count) ? count : completedSales.value.length
  })

  // =========================
  // 收藏
  // =========================

  async function fetchFavorites() {
    const result =
      await favoritesApi.list()

    assertSuccess(
      result,
      '获取收藏失败'
    )

    const ids = normalizeList(result)
      .map((item) => {
        if (item && typeof item === 'object') {
          return item.product_id ?? item.productId ?? item.id
        }
        return item
      })

    favorites.value = new Set(
      ids
        .map(Number)
        .filter((id) => Number.isFinite(id) && id > 0)
    )

    localStorage.setItem(
      'cm_favs',
      JSON.stringify([
        ...favorites.value,
      ])
    )

    return result
  }

  function clearFavorites() {
    favorites.value = new Set()
    localStorage.removeItem(
      'cm_favs'
    )
  }

  async function toggleFavorite(id) {
    const productId = Number(id)

    if (
      !Number.isFinite(productId)
    ) {
      throw new Error(
        '商品 ID 无效'
      )
    }

    const isFavorite =
      favorites.value.has(productId)

    const result = isFavorite
      ? await favoritesApi.remove(
          productId
        )
      : await favoritesApi.add(
          productId
        )

    assertSuccess(
      result,
      isFavorite
        ? '取消收藏失败'
        : '收藏失败'
    )

    const next =
      new Set(favorites.value)

    if (isFavorite) {
      next.delete(productId)
    } else {
      next.add(productId)
    }

    favorites.value = next

    localStorage.setItem(
      'cm_favs',
      JSON.stringify([...next])
    )

    return result
  }

  // =========================
  // 订单
  // =========================

  function readPageMeta(result, page, pageSize, total, loadedCount) {
    const responseTotal = Number(result?.total ?? result?.data?.total)
    const nextTotal = Number.isFinite(responseTotal) ? responseTotal : total
    const hasMoreValue = result?.has_more ?? result?.data?.has_more
    const hasMore = hasMoreValue !== undefined
      ? Boolean(hasMoreValue)
      : loadedCount < nextTotal
    return {
      total: nextTotal,
      page,
      pageSize,
      hasMore,
    }
  }

  async function fetchOrders(
    currentPage = 1,
    currentPageSize = ordersPageSize.value,
    append = false
  ) {
    if (append && ordersLoadingMore.value) return
    if (append) ordersLoadingMore.value = true
    try {
      const result =
        await ordersApi.listMine({
          page: currentPage,
          page_size: currentPageSize,
        })

      assertSuccess(
        result,
        '获取订单失败'
      )

      const nextOrders =
        normalizeList(result)
          .map(convertOrder)

      if (append) {
        const seen = new Set(orders.value.map(item => String(item.id)))
        orders.value = [
          ...orders.value,
          ...nextOrders.filter(item => !seen.has(String(item.id))),
        ]
      } else {
        orders.value = nextOrders
      }

      const meta = readPageMeta(
        result,
        currentPage,
        currentPageSize,
        ordersTotal.value,
        orders.value.length
      )
      ordersTotal.value = meta.total
      ordersPage.value = meta.page
      ordersPageSize.value = meta.pageSize
      ordersHasMore.value = meta.hasMore

      localStorage.setItem(
        'cm_orders',
        JSON.stringify(
          orders.value
        )
      )

      return result
    } finally {
      if (append) ordersLoadingMore.value = false
    }
  }

  async function loadMoreOrders() {
    if (ordersLoadingMore.value || !ordersHasMore.value) return
    return fetchOrders(
      ordersPage.value + 1,
      ordersPageSize.value,
      true
    )
  }

  async function createOrder(
    product,
    currentUser
  ) {
    if (!product?.id) {
      throw new Error(
        '商品信息无效'
      )
    }

    const result =
      await ordersApi.create({
        product_id: Number(
          product.id
        ),
      })

    assertSuccess(
      result,
      '创建订单失败'
    )

    const orderData = unwrapData(result)
    const order =
      orderData && typeof orderData === 'object' && orderData.id != null
        ? convertOrder(orderData)
        : null

    if (order) {
      orders.value.unshift(order)
      ordersTotal.value = Math.max(
        ordersTotal.value + 1,
        orders.value.length
      )
    } else {
      await fetchOrders()
    }

    localStorage.setItem(
      'cm_orders',
      JSON.stringify(
        orders.value
      )
    )

    return result
  }

  async function cancelOrder(orderId) {
    const result =
      await ordersApi.cancel(orderId)

    assertSuccess(
      result,
      '取消订单失败'
    )

    await fetchOrders()

    return result
  }

  async function completeOrder(orderId) {
    const result =
      await ordersApi.complete(orderId)

    assertSuccess(
      result,
      '完成订单失败'
    )

    await fetchOrders()

    return result
  }

  // =========================
  // 销售记录
  // =========================

  async function fetchSalesStatistics() {
    try {
      const result = await ordersApi.salesStatistics()
      assertSuccess(result, '获取销售统计失败')
      const stats = unwrapData(result)
      salesStats.value =
        stats && typeof stats === 'object' && !Array.isArray(stats)
          ? stats
          : null
    } catch (error) {
      // 统计失败不影响销售列表本身，页面回退到按已加载列表计算。
      console.error('获取销售统计失败:', error)
      salesStats.value = null
    }
  }

  async function fetchMySales(
    currentPage = 1,
    currentPageSize = mySalesPageSize.value,
    append = false
  ) {
    if (append && mySalesLoadingMore.value) return
    if (append) mySalesLoadingMore.value = true
    try {
      const [result] = await Promise.all([
        salesApi.listMine({
          page: currentPage,
          page_size: currentPageSize,
        }),
        fetchSalesStatistics(),
      ])

      assertSuccess(
        result,
        '获取销售记录失败'
      )

      const nextSales =
        normalizeList(result)
          .map(convertSale)

      if (append) {
        const seen = new Set(mySales.value.map(item => String(item.id)))
        mySales.value = [
          ...mySales.value,
          ...nextSales.filter(item => !seen.has(String(item.id))),
        ]
      } else {
        mySales.value = nextSales
      }

      const meta = readPageMeta(
        result,
        currentPage,
        currentPageSize,
        mySalesTotal.value,
        mySales.value.length
      )
      mySalesTotal.value = meta.total
      mySalesPage.value = meta.page
      mySalesPageSize.value = meta.pageSize
      mySalesHasMore.value = meta.hasMore

      localStorage.setItem(
        'cm_mysales',
        JSON.stringify(
          mySales.value
        )
      )

      return result
    } finally {
      if (append) mySalesLoadingMore.value = false
    }
  }

  async function loadMoreMySales() {
    if (mySalesLoadingMore.value || !mySalesHasMore.value) return
    return fetchMySales(
      mySalesPage.value + 1,
      mySalesPageSize.value,
      true
    )
  }

  async function markAsSold(product) {
    if (!product?.id) {
      throw new Error(
        '商品信息无效'
      )
    }

    const result =
      await productsApi.markSold(
        product.id
      )

    assertSuccess(
      result,
      '标记商品已售失败'
    )

    const target =
      productById(product.id)

    if (target) {
      target.status = 'sold'
    }

    await Promise.allSettled([
      fetchMyProducts(
        myProductsPage.value || 1,
        myProductsPageSize.value || 20,
        false
      ),

      fetchMySales(),
    ])

    return result
  }

  async function seedMySalesIfNeeded() {
    if (
      localStorage.getItem(
        'cm_mysales'
      )
    ) {
      localStorage.removeItem(
        'cm_mysales'
      )
    }

    try {
      await fetchMySales()
    } catch (error) {
      console.error(
        '获取销售记录失败：',
        error
      )

      mySales.value = []
    }
  }

  // =========================
  // 举报
  // =========================

  async function submitReport({
    targetType,
    targetId,
    reason,
  }) {
    const result =
      await reportsApi.create({
        target_type: targetType,
        target_id: Number(targetId),
        reason,
      })

    assertSuccess(
      result,
      '提交举报失败'
    )

    return result
  }

  // =========================
  // 分类
  // =========================

  async function fetchCategories() {
    const result =
      await categoriesApi.list()

    assertSuccess(
      result,
      '获取商品分类失败'
    )

    categories.value =
      normalizeList(result)

    return result
  }

  // =========================
  // 公告
  // =========================

  async function fetchAnnouncements() {
    const result =
      await announcementsApi.list()

    assertSuccess(
      result,
      '获取公告失败'
    )

    announcements.value =
      normalizeList(result).sort(
        (a, b) => {
          const aTime =
            new Date(
              a?.created_at ||
              a?.createdAt ||
              0
            ).getTime()

          const bTime =
            new Date(
              b?.created_at ||
              b?.createdAt ||
              0
            ).getTime()

          return bTime - aTime
        }
      )

    return result
  }

  // =========================
  // 校区（由后端 admin 统一维护，前端只读取）
  // =========================

  async function fetchCampuses(force = false) {
    if (!force && campusesLoaded.value) {
      return campuses.value
    }

    if (!force && campusesRequest) {
      return campusesRequest
    }

    campusesLoading.value = true
    campusesError.value = ''

    campusesRequest = (async () => {
      try {
        const result = await campusesApi.list()
        assertSuccess(result, '获取校区列表失败')

        const list = normalizeList(result)
        const names = []

        for (const item of list) {
          if (item == null) continue

          if (typeof item === 'string') {
            const name = item.trim()
            if (name) names.push(name)
            continue
          }

          if (typeof item !== 'object') continue
          if (item.is_active === false || item.enabled === false) continue
          if (['disabled', 'inactive'].includes(String(item.status || '').toLowerCase())) continue

          const name = String(item.name ?? item.campus ?? '').trim()
          if (name) names.push(name)
        }

        campuses.value = [...new Set(names)]
        campusesLoaded.value = true
        return campuses.value
      } catch (error) {
        const detail = error?.response?.data?.detail
        campusesError.value =
          (typeof detail === 'string' && detail) ||
          error?.message ||
          '校区列表加载失败，请稍后重试'
        return []
      } finally {
        campusesLoading.value = false
        campusesRequest = null
      }
    })()

    return campusesRequest
  }

  // =========================
  // 发布商品
  // =========================

  function publish(newProduct) {
    if (newProduct) {
      products.value.unshift(
        convertProduct(newProduct)
      )
    }
  }

  // =========================
  // 购买
  // =========================

  async function buy(
    product,
    currentUser
  ) {
    return createOrder(
      product,
      currentUser
    )
  }

  // =========================
  // 对外暴露
  // =========================

  return {
    products,
    total,
    page,
    pageSize,
    loadingMore,
    hasMore,
    filteredProducts,

    myProducts,
    myProductsTotal,
    myProductsPage,
    myProductsPageSize,
    myProductsLoadingMore,
    myProductsHasMore,

    fetchProducts,
    searchProducts,
    fetchMyProducts,
    fetchProductDetail,

    loadMoreProducts,
    loadMoreMyProducts,

    nextPage,
    previousPage,

    productById,
    productsBySeller,

    fetchSellerProducts,
    sellerOf,
    sellerInfoById,
    fetchSellerInfo,

    searchText,
    activeCategory,

    recommendations,
    recommendationsLoading,
    clearingSearchHistory,
    fetchRecommendations,
    clearRecommendations,
    clearSearchHistory,

    categories,
    fetchCategories,

    announcements,
    fetchAnnouncements,

    campuses,
    campusesLoading,
    campusesLoaded,
    campusesError,
    fetchCampuses,

    favorites,
    fetchFavorites,
    toggleFavorite,
    clearFavorites,

    orders,
    ordersTotal,
    ordersPage,
    ordersPageSize,
    ordersHasMore,
    ordersLoadingMore,
    fetchOrders,
    loadMoreOrders,
    createOrder,
    cancelOrder,
    completeOrder,
    buy,

    mySales,
    mySalesTotal,
    mySalesPage,
    mySalesPageSize,
    mySalesHasMore,
    mySalesLoadingMore,
    salesStats,
    completedSales,
    completedSalesCount,
    soldCount,
    totalRevenue,
    fetchMySales,
    loadMoreMySales,
    markAsSold,
    seedMySalesIfNeeded,

    publish,

    reports,
    submitReport,
  }
})
