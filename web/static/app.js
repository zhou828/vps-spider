const API_BASE = "";
const THEME_STORAGE_KEY = "vps-theme-mode";
const DEFAULT_THEME_MODE = "system";
const DEFAULT_SELECTORS = {
    product: ".product-item, .plan, .pricing-table",
    name: "h3, .plan-name, .title::text",
    price: ".price, .amount::text",
    cpu: ".cpu, .spec-cpu::text",
    ram: ".ram, .spec-ram::text",
    disk: ".disk, .spec-disk::text",
    bandwidth: ".bandwidth, .spec-bandwidth::text",
    location: ".location, .datacenter::text",
    link: "a::attr(href)"
};

let currentPage = 1;
let totalPages = 1;
let currentView = "products";
let chartInstance = null;
let configuredSites = [];
let draggedSiteId = null;
let dragOverSiteId = null;
let dragOverPosition = "before";
let dragHandleArmedSiteId = null;
let pendingConfirmAction = null;
let filterDebounceTimer = null;
const activeCrawlTasks = new Set();
const activeMonitorTasks = new Set();

let currentSort = {
    by: "price",
    order: "asc"
};

let productsState = {
    total: 0,
    filtered: 0,
    items: []
};

let siteStats = {
    total: 0,
    enabled: 0
};

let chartState = {
    siteCount: 0,
    days: 30
};
let monitorSitesState = [];
const expandedMonitorSites = new Set();
const themeMediaQuery = window.matchMedia("(prefers-color-scheme: light)");

const elements = {
    navItems: document.querySelectorAll(".nav-item"),
    pageTitle: document.getElementById("pageTitle"),
    totalCount: document.getElementById("totalCount"),
    headerNote: document.getElementById("headerNote"),
    themeOptions: document.querySelectorAll(".theme-option"),
    overviewGrid: document.getElementById("overviewGrid"),
    siteFilter: document.getElementById("siteFilter"),
    nameFilter: document.getElementById("nameFilter"),
    minPrice: document.getElementById("minPrice"),
    maxPrice: document.getElementById("maxPrice"),
    cpuFilter: document.getElementById("cpuFilter"),
    ramFilter: document.getElementById("ramFilter"),
    statusFilter: document.getElementById("statusFilter"),
    activeFiltersList: document.getElementById("activeFiltersList"),
    applyFilters: document.getElementById("applyFilters"),
    sortButtons: document.querySelectorAll(".sort-button"),
    productsTableBody: document.getElementById("productsTableBody"),
    productsMobileGrid: document.getElementById("productsMobileGrid"),
    currentPage: document.getElementById("currentPage"),
    totalPages: document.getElementById("totalPages"),
    prevPage: document.getElementById("prevPage"),
    nextPage: document.getElementById("nextPage"),
    chartSiteFilter: document.getElementById("chartSiteFilter"),
    chartDays: document.getElementById("chartDays"),
    priceChart: document.getElementById("priceChart"),
    chartSummary: document.getElementById("chartSummary"),
    sitesGrid: document.getElementById("sitesGrid"),
    sitesSummary: document.getElementById("sitesSummary"),
    crawlAllBtn: document.getElementById("crawlAllBtn"),
    addSiteBtn: document.getElementById("addSiteBtn"),
    runAllMonitorBtn: document.getElementById("runAllMonitorBtn"),
    saveMonitorSettingsBtn: document.getElementById("saveMonitorSettingsBtn"),
    monitorEnabled: document.getElementById("monitorEnabled"),
    monitorPollSeconds: document.getElementById("monitorPollSeconds"),
    monitorNotifyTiming: document.getElementById("monitorNotifyTiming"),
    telegramEnabled: document.getElementById("telegramEnabled"),
    telegramBotToken: document.getElementById("telegramBotToken"),
    telegramChatId: document.getElementById("telegramChatId"),
    qqEnabled: document.getElementById("qqEnabled"),
    qqWebhookUrl: document.getElementById("qqWebhookUrl"),
    wecomEnabled: document.getElementById("wecomEnabled"),
    wecomWebhookUrl: document.getElementById("wecomWebhookUrl"),
    monitorTemplate: document.getElementById("monitorTemplate"),
    monitorSitesGrid: document.getElementById("monitorSitesGrid"),
    monitorScansTableBody: document.getElementById("monitorScansTableBody"),
    monitorNotificationsTableBody: document.getElementById("monitorNotificationsTableBody"),
    siteModal: document.getElementById("siteModal"),
    modalTitle: document.getElementById("modalTitle"),
    siteForm: document.getElementById("siteForm"),
    closeModal: document.getElementById("closeModal"),
    cancelModal: document.getElementById("cancelModal"),
    siteId: document.getElementById("siteId"),
    siteName: document.getElementById("siteName"),
    siteUrl: document.getElementById("siteUrl"),
    siteEnabled: document.getElementById("siteEnabled"),
    confirmModal: document.getElementById("confirmModal"),
    confirmTitle: document.getElementById("confirmTitle"),
    confirmMessage: document.getElementById("confirmMessage"),
    closeConfirmModal: document.getElementById("closeConfirmModal"),
    cancelConfirm: document.getElementById("cancelConfirm"),
    confirmDelete: document.getElementById("confirmDelete"),
    refreshBtn: document.getElementById("refreshBtn"),
    toastStack: document.getElementById("toastStack")
};

document.addEventListener("DOMContentLoaded", () => {
    init();
});

async function init() {
    initTheme();
    ensureMonitorSchedulerUI();
    setupEventListeners();
    renderIcons();
    renderSortButtons();
    updateOverview();
    renderActiveFilters();
    renderChartSummary();
    renderSitesSummary();
    await loadSites();
    await loadProducts();
}

function ensureMonitorSchedulerUI() {
    if (elements.runAllMonitorBtn) {
        const label = elements.runAllMonitorBtn.querySelector("span:last-child");
        if (label) {
            label.textContent = "立即扫描一次";
        }
    }

    if (document.getElementById("monitorSchedulerStatus")) {
        return;
    }

    const monitorSettingsGrid = document.querySelector("#monitorView .monitor-settings-grid");
    if (!monitorSettingsGrid) {
        return;
    }

    monitorSettingsGrid.insertAdjacentHTML("afterend", `
        <div class="monitor-scheduler-status" id="monitorSchedulerStatus">
            <span class="monitor-scheduler-badge" id="monitorSchedulerBadge">未启用</span>
            <span id="monitorSchedulerMessage">手动点击“立即扫描一次”只会执行一次。开启后，全局设置只负责检查哪些站点已到期，实际扫描频率仍以各站点自己的扫描间隔为准。</span>
        </div>
    `);
}

function renderMonitorSchedulerStatus(settings) {
    const badge = document.getElementById("monitorSchedulerBadge");
    const message = document.getElementById("monitorSchedulerMessage");
    if (!badge || !message) {
        return;
    }

    const enabled = settings?.enabled === true;
    const pollSeconds = Math.max(Number(settings?.scheduler_poll_seconds || 30), 5);
    badge.textContent = enabled ? "自动扫描已启用" : "自动扫描未启用";
    badge.classList.toggle("active", enabled);
    message.textContent = enabled
        ? `当前已开启后台自动定时扫描。系统每 ${pollSeconds} 秒检查一次哪些站点到期；站点一旦到期，就按该站点自己的扫描间隔执行扫描。`
        : "当前仅支持手动触发一次扫描。开启后，全局设置只负责检查到期站点，实际扫描频率仍以各站点自己的扫描间隔为准。";
}

function setupEventListeners() {
    document.addEventListener("mouseup", () => {
        if (!draggedSiteId) {
            dragHandleArmedSiteId = null;
            syncSiteCardDragState();
        }
    });

    elements.navItems.forEach((item) => {
        item.addEventListener("click", (event) => {
            event.preventDefault();
            switchView(item.dataset.view);
        });
    });

    elements.applyFilters.addEventListener("click", async () => {
        await triggerProductsQuery();
    });

    elements.themeOptions.forEach((button) => {
        button.addEventListener("click", () => {
            applyThemeMode(button.dataset.themeMode);
        });
    });

    elements.sortButtons.forEach((button) => {
        button.addEventListener("click", async () => {
            const sortBy = button.dataset.sortBy;
            if (!sortBy) {
                return;
            }

            if (currentSort.by === sortBy) {
                currentSort.order = currentSort.order === "asc" ? "desc" : "asc";
            } else {
                currentSort.by = sortBy;
                currentSort.order = "asc";
            }

            renderSortButtons();
            await triggerProductsQuery();
        });
    });

    [elements.nameFilter, elements.minPrice, elements.maxPrice, elements.cpuFilter, elements.ramFilter].forEach((input) => {
        input.addEventListener("input", () => {
            renderActiveFilters();
            scheduleProductsQuery();
        });

        input.addEventListener("keydown", async (event) => {
            if (event.key === "Enter") {
                event.preventDefault();
                cancelScheduledProductsQuery();
                await triggerProductsQuery();
            }
        });
    });

    elements.siteFilter.addEventListener("change", async () => {
        cancelScheduledProductsQuery();
        renderActiveFilters();
        await triggerProductsQuery();
    });

    if (elements.statusFilter) {
        elements.statusFilter.addEventListener("change", async () => {
            cancelScheduledProductsQuery();
            renderActiveFilters();
            await triggerProductsQuery();
        });
    }

    elements.prevPage.addEventListener("click", async () => {
        if (currentPage > 1) {
            currentPage -= 1;
            await loadProducts();
        }
    });

    elements.nextPage.addEventListener("click", async () => {
        if (currentPage < totalPages) {
            currentPage += 1;
            await loadProducts();
        }
    });

    elements.chartSiteFilter.addEventListener("change", loadPriceHistory);
    elements.chartDays.addEventListener("change", loadPriceHistory);

    elements.crawlAllBtn.addEventListener("click", () => startCrawlTask());
    elements.addSiteBtn.addEventListener("click", () => openModal());
    elements.closeModal.addEventListener("click", closeModal);
    elements.cancelModal.addEventListener("click", closeModal);
    elements.siteForm.addEventListener("submit", handleSiteSubmit);
    elements.closeConfirmModal.addEventListener("click", closeConfirmModal);
    elements.cancelConfirm.addEventListener("click", closeConfirmModal);
    elements.confirmDelete.addEventListener("click", handleConfirmAction);

    elements.refreshBtn.addEventListener("click", async () => {
        setButtonLoading(elements.refreshBtn, true);
        try {
            if (currentView === "products") {
                await loadProducts();
                showToast("success", "产品已刷新", "当前列表已重新拉取。");
            } else if (currentView === "chart") {
                await loadPriceHistory();
                showToast("success", "图表已刷新", "价格走势数据已更新。");
            } else if (currentView === "sites") {
                await Promise.all([loadSites(), loadSitesConfig()]);
                showToast("success", "网站管理已刷新", "站点配置和统计已更新。");
            } else if (currentView === "monitor") {
                await loadMonitorDashboard();
                showToast("success", "定时监控已刷新", "监控配置和最新记录已更新。");
            }
        } finally {
            setButtonLoading(elements.refreshBtn, false);
        }
    });

    if (elements.runAllMonitorBtn) {
        elements.runAllMonitorBtn.addEventListener("click", () => startMonitorTask());
    }
    if (elements.saveMonitorSettingsBtn) {
        elements.saveMonitorSettingsBtn.addEventListener("click", saveMonitorSettings);
    }
    if (elements.monitorEnabled) {
        elements.monitorEnabled.addEventListener("change", () => {
            renderMonitorSchedulerStatus({
                enabled: elements.monitorEnabled.checked,
                scheduler_poll_seconds: Number(elements.monitorPollSeconds.value || 30)
            });
        });
    }
    if (elements.monitorPollSeconds) {
        elements.monitorPollSeconds.addEventListener("input", () => {
            renderMonitorSchedulerStatus({
                enabled: elements.monitorEnabled.checked,
                scheduler_poll_seconds: Number(elements.monitorPollSeconds.value || 30)
            });
        });
    }

    elements.siteModal.addEventListener("click", (event) => {
        if (event.target === elements.siteModal) {
            closeModal();
        }
    });

    elements.confirmModal.addEventListener("click", (event) => {
        if (event.target === elements.confirmModal) {
            closeConfirmModal();
        }
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !elements.siteModal.classList.contains("hidden")) {
            closeModal();
        }
        if (event.key === "Escape" && !elements.confirmModal.classList.contains("hidden")) {
            closeConfirmModal();
        }
    });

    if (typeof themeMediaQuery.addEventListener === "function") {
        themeMediaQuery.addEventListener("change", handleSystemThemeChange);
    } else if (typeof themeMediaQuery.addListener === "function") {
        themeMediaQuery.addListener(handleSystemThemeChange);
    }
}

function initTheme() {
    applyThemeMode(getStoredThemeMode(), false);
}

function getStoredThemeMode() {
    try {
        return localStorage.getItem(THEME_STORAGE_KEY) || document.documentElement.getAttribute("data-theme-mode") || DEFAULT_THEME_MODE;
        renderMonitorSchedulerStatus({
            enabled: elements.monitorEnabled.checked,
            scheduler_poll_seconds: Number(elements.monitorPollSeconds.value || 30)
        });
    } catch (error) {
        return document.documentElement.getAttribute("data-theme-mode") || DEFAULT_THEME_MODE;
    }
}

function resolveTheme(mode) {
    if (mode === "light" || mode === "dark") {
        return mode;
    }
    return themeMediaQuery.matches ? "light" : "dark";
}

function applyThemeMode(mode, persist = true) {
    const normalizedMode = ["system", "light", "dark"].includes(mode) ? mode : DEFAULT_THEME_MODE;
    const resolvedTheme = resolveTheme(normalizedMode);

    document.documentElement.setAttribute("data-theme-mode", normalizedMode);
    document.documentElement.setAttribute("data-theme", resolvedTheme);
    document.documentElement.style.colorScheme = resolvedTheme;

    if (persist) {
        try {
            if (normalizedMode === DEFAULT_THEME_MODE) {
                localStorage.removeItem(THEME_STORAGE_KEY);
            } else {
                localStorage.setItem(THEME_STORAGE_KEY, normalizedMode);
            }
        } catch (error) {
            console.warn("Failed to persist theme mode:", error);
        }
    }

    renderThemeOptions();
}

function renderThemeOptions() {
    const currentMode = document.documentElement.getAttribute("data-theme-mode") || DEFAULT_THEME_MODE;
    elements.themeOptions.forEach((button) => {
        const isActive = button.dataset.themeMode === currentMode;
        button.classList.toggle("active", isActive);
        button.setAttribute("aria-pressed", isActive ? "true" : "false");
    });
}

function handleSystemThemeChange() {
    const currentMode = document.documentElement.getAttribute("data-theme-mode") || DEFAULT_THEME_MODE;
    if (currentMode === "system") {
        applyThemeMode("system", false);
    }
}

function switchView(view) {
    currentView = view;

    const titles = {
        products: "产品列表",
        chart: "价格走势",
        sites: "网站管理",
        monitor: "定时监控"
    };

    const notes = {
        products: "聚焦当前 VPS 在售数据与筛选结果。",
        chart: "观察各站点最近一段时间的价格变化。",
        sites: "管理站点配置，并支持后台重新抓取。",
        monitor: "定时扫描 IDC 站点库存状态，并按规则发送通知。"
    };

    elements.navItems.forEach((item) => {
        const isActive = item.dataset.view === view;
        item.classList.toggle("active", isActive);
        item.setAttribute("aria-current", isActive ? "page" : "false");
    });

    document.querySelectorAll(".view").forEach((node) => node.classList.add("hidden"));
    document.getElementById(`${view}View`).classList.remove("hidden");

    elements.pageTitle.textContent = titles[view];
    elements.headerNote.textContent = notes[view];
    updateOverview();

    if (view === "products") {
        loadProducts();
    } else if (view === "chart") {
        loadPriceHistory();
    } else if (view === "sites") {
        loadSitesConfig();
    } else if (view === "monitor") {
        loadMonitorDashboard();
    }
}

async function loadProducts() {
    setButtonLoading(elements.applyFilters, true);
    elements.totalCount.textContent = "正在加载产品数据...";
    renderActiveFilters();
    renderProductsLoading();

    try {
        const params = new URLSearchParams({
            page: currentPage,
            page_size: 20,
            sort_by: currentSort.by,
            sort_order: currentSort.order
        });

        if (elements.siteFilter.value) {
            params.append("site_id", elements.siteFilter.value);
        }
        if (elements.nameFilter.value.trim()) {
            params.append("name", elements.nameFilter.value.trim());
        }
        if (elements.minPrice.value) {
            params.append("min_price", elements.minPrice.value);
        }
        if (elements.maxPrice.value) {
            params.append("max_price", elements.maxPrice.value);
        }
        if (elements.cpuFilter.value.trim()) {
            params.append("cpu", elements.cpuFilter.value.trim());
        }
        if (elements.ramFilter.value.trim()) {
            params.append("ram", elements.ramFilter.value.trim());
        }
        if (elements.statusFilter?.value) {
            params.append("availability_status", elements.statusFilter.value);
        }

        const response = await fetch(API_BASE + "/api/vps?" + params);
        if (!response.ok) {
            throw new Error("Failed to load products");
        }

        renderProducts(await response.json());
    } catch (error) {
        console.error("Failed to load products:", error);
        productsState = { total: 0, filtered: 0, items: [] };
        totalPages = 1;
        elements.currentPage.textContent = "1";
        elements.totalPages.textContent = "1";
        elements.totalCount.textContent = "产品数据加载失败";
        renderTableStatus("加载失败", "请稍后重试，或检查后端接口是否正常。");
        renderMobileStatus("加载失败", "无法获取产品数据。");
        updateOverview();
        showToast("error", "产品加载失败", "接口没有返回有效数据。");
    } finally {
        setButtonLoading(elements.applyFilters, false);
    }
}

function renderProductsLoading() {
    elements.productsTableBody.innerHTML = `
        <tr class="loading-row">
            <td colspan="10">正在加载产品...</td>
        </tr>
    `;

    elements.productsMobileGrid.innerHTML = `
        <div class="status-panel">
            <div class="empty-state-icon"><i data-lucide="loader-circle"></i></div>
            <div class="empty-state-title">正在加载产品</div>
            <div class="empty-state-copy">请稍候，当前页数据正在从后端接口拉取。</div>
        </div>
    `;
    renderIcons();
}

function renderProducts(data) {
    const items = Array.isArray(data.items) ? data.items : [];
    const total = Number(data.total || 0);
    const page = Number(data.page || 1);
    const pages = Math.max(Number(data.total_pages || 1), 1);

    totalPages = pages;
    productsState = { total, filtered: items.length, items };

    elements.currentPage.textContent = String(page);
    elements.totalPages.textContent = String(pages);
    elements.prevPage.disabled = page <= 1;
    elements.nextPage.disabled = page >= pages;
    elements.totalCount.textContent = `共 ${total} 条产品记录，当前页显示 ${items.length} 条`;

    renderActiveFilters();
    updateOverview();

    if (!items.length) {
        renderTableStatus("暂无结果", "当前筛选条件下没有匹配的产品记录。");
        renderMobileStatus("暂无结果", "可以调整筛选条件后重试。");
        return;
    }

    elements.productsTableBody.innerHTML = items.map((item) => `
        <tr>
            <td class="product-name">
                <span>${escapeHtml(item.name || "-")}</span>
                <span class="product-status-badge ${item.availability_status === "in_stock" ? "enabled" : item.availability_status === "out_of_stock" ? "disabled" : ""}">
                    ${escapeHtml(formatProductAvailabilityLabel(item.availability_status))}
                </span>
            </td>
            <td><span class="site-badge">${escapeHtml(item.site_name || "-")}</span></td>
            <td class="price-cell">${formatPrice(item)}</td>
            <td class="spec-cell">${escapeHtml(item.cpu || "-")}</td>
            <td class="spec-cell">${escapeHtml(item.ram || "-")}</td>
            <td class="spec-cell">${escapeHtml(item.disk || "-")}</td>
            <td class="spec-cell">${escapeHtml(item.bandwidth || "-")}</td>
            <td class="location-cell">${escapeHtml(item.location || "-")}</td>
            <td class="time-cell">${formatDateTime(item.created_at)}</td>
            <td class="action-cell">
                ${item.link ? `<a class="action-link" href="${escapeAttribute(item.link)}" target="_blank" rel="noopener">查看详情</a>` : '<span class="action-ghost">无链接</span>'}
                ${item.id ? `<button type="button" class="action-button danger" onclick="deleteProduct(${Number(item.id)})">删除</button>` : ""}
            </td>
        </tr>
    `).join("");

    elements.productsMobileGrid.innerHTML = items.map((item) => `
        <article class="product-card">
            <div class="product-card-header">
                <div>
                    <div class="product-card-name">${escapeHtml(item.name || "-")}</div>
                    <div class="product-card-site">
                        <span class="site-badge">${escapeHtml(item.site_name || "-")}</span>
                        <span class="product-status-badge ${item.availability_status === "in_stock" ? "enabled" : item.availability_status === "out_of_stock" ? "disabled" : ""}">
                            ${escapeHtml(formatProductAvailabilityLabel(item.availability_status))}
                        </span>
                    </div>
                </div>
                <div class="product-card-price">${formatPrice(item)}</div>
            </div>
            <div class="product-card-specs">
                <div class="product-card-spec">
                    <div class="product-card-spec-label">CPU</div>
                    <div class="product-card-spec-value">${escapeHtml(item.cpu || "-")}</div>
                </div>
                <div class="product-card-spec">
                    <div class="product-card-spec-label">内存</div>
                    <div class="product-card-spec-value">${escapeHtml(item.ram || "-")}</div>
                </div>
                <div class="product-card-spec">
                    <div class="product-card-spec-label">纭洏</div>
                    <div class="product-card-spec-value">${escapeHtml(item.disk || "-")}</div>
                </div>
                <div class="product-card-spec">
                    <div class="product-card-spec-label">甯﹀</div>
                    <div class="product-card-spec-value">${escapeHtml(item.bandwidth || "-")}</div>
                </div>
            </div>
            <div class="product-card-footer">
                <div class="product-card-meta">
                    <div class="location-cell">${escapeHtml(item.location || "未知位置")}</div>
                    <div class="time-cell">${formatDateTime(item.created_at)}</div>
                </div>
                <div class="product-card-actions">
                    ${item.link ? `<a class="action-link" href="${escapeAttribute(item.link)}" target="_blank" rel="noopener">打开原页</a>` : '<span class="action-ghost">无详情链接</span>'}
                    ${item.id ? `<button type="button" class="action-button danger" onclick="deleteProduct(${Number(item.id)})">删除</button>` : ""}
                </div>
            </div>
        </article>
    `).join("");
}

async function loadSites() {
    try {
        const response = await fetch(API_BASE + "/api/sites");
        if (!response.ok) {
            throw new Error("Failed to load sites");
        }

        const sites = await response.json();
        const normalizedSites = Array.isArray(sites) ? sites : [];
        siteStats = {
            total: normalizedSites.length,
            enabled: normalizedSites.filter((site) => site.enabled !== false).length
        };

        const options = '<option value="">全部站点</option>' +
            normalizedSites
                .filter((site) => site.enabled !== false)
                .map((site) => `<option value="${escapeAttribute(site.site_id)}">${escapeHtml(site.site_name)}</option>`)
                .join("");

        elements.siteFilter.innerHTML = options;
        elements.chartSiteFilter.innerHTML = options;
        updateOverview();
        renderActiveFilters();
        renderSitesSummary();
    } catch (error) {
        console.error("Failed to load sites:", error);
        siteStats = { total: 0, enabled: 0 };
        updateOverview();
        renderSitesSummary(true);
    }
}

async function loadPriceHistory() {
    elements.totalCount.textContent = `最近 ${elements.chartDays.value} 天价格走势`;
    chartState.days = Number(elements.chartDays.value);
    renderChartSummary();

    try {
        const params = new URLSearchParams({ days: elements.chartDays.value });
        if (elements.chartSiteFilter.value) {
            params.append("site_id", elements.chartSiteFilter.value);
        }

        const response = await fetch(API_BASE + "/api/price-history?" + params);
        if (!response.ok) {
            throw new Error("Failed to load price history");
        }

        renderChart(await response.json());
    } catch (error) {
        console.error("Failed to load price history:", error);
        chartState.siteCount = 0;
        updateOverview();
        renderChartSummary();
        renderChart([]);
        showToast("error", "图表加载失败", "价格历史数据暂时不可用。");
    }
}

function renderChart(data) {
    const siteData = {};
    (Array.isArray(data) ? data : []).forEach((item) => {
        if (!item.recorded_at || !item.site_name) {
            return;
        }
        if (!siteData[item.site_name]) {
            siteData[item.site_name] = [];
        }
        siteData[item.site_name].push({
            date: item.recorded_at.split("T")[0],
            price: Number(item.price || 0)
        });
    });

    const series = Object.entries(siteData).map(([siteName, prices]) => {
        const grouped = {};
        prices.forEach((entry) => {
            if (!grouped[entry.date]) {
                grouped[entry.date] = { sum: 0, count: 0 };
            }
            grouped[entry.date].sum += entry.price;
            grouped[entry.date].count += 1;
        });

        return {
            name: siteName,
            data: Object.entries(grouped)
                .map(([date, info]) => [date, info.sum / info.count])
                .sort((left, right) => left[0].localeCompare(right[0]))
        };
    });

    chartState.siteCount = series.length;
    updateOverview();
    renderChartSummary();

    if (!chartInstance) {
        chartInstance = echarts.init(elements.priceChart);
        window.addEventListener("resize", () => {
            if (chartInstance) {
                chartInstance.resize();
            }
        });
    }

    const hasSeries = series.length > 0;
    elements.totalCount.textContent = hasSeries
        ? `最近 ${elements.chartDays.value} 天共有 ${series.length} 个站点具备历史价格数据`
        : `最近 ${elements.chartDays.value} 天暂无历史价格数据`;

    const colors = ["#36e4da", "#6ef2a3", "#52c7ff", "#ffca5c", "#ff7d7d", "#84a8ff", "#a4f4c7", "#ffd98c"];
    chartInstance.setOption({
        backgroundColor: "transparent",
        color: colors,
        title: hasSeries ? undefined : {
            text: "暂无历史价格数据",
            subtext: "请先抓取产品数据，或缩小筛选范围。",
            left: "center",
            top: "center",
            textStyle: { color: "#b2bccb", fontSize: 18, fontWeight: 600 },
            subtextStyle: { color: "#6f7b8f", fontSize: 13 }
        },
        tooltip: {
            trigger: "axis",
            backgroundColor: "#0c1118",
            borderColor: "rgba(122, 156, 210, 0.2)",
            textStyle: { color: "#f5f7fb" },
            formatter(params) {
                if (!params.length) {
                    return "";
                }
                let result = `<strong>${params[0].axisValue}</strong><br>`;
                params.forEach((point) => {
                    result += `${point.marker} ${escapeHtml(point.seriesName)}: $${Number(point.value[1]).toFixed(2)}<br>`;
                });
                return result;
            }
        },
        legend: {
            data: hasSeries ? Object.keys(siteData) : [],
            type: "scroll",
            top: 0,
            textStyle: { color: "#b2bccb" }
        },
        grid: {
            left: "4%",
            right: "4%",
            bottom: "5%",
            top: hasSeries ? 54 : "12%",
            containLabel: true
        },
        xAxis: {
            type: "time",
            axisLine: { lineStyle: { color: "rgba(141, 161, 194, 0.22)" } },
            axisLabel: { color: "#6f7b8f" },
            splitLine: { show: false }
        },
        yAxis: {
            type: "value",
            axisLine: { lineStyle: { color: "rgba(141, 161, 194, 0.22)" } },
            axisLabel: { color: "#6f7b8f", formatter: "${value}" },
            splitLine: { lineStyle: { color: "rgba(141, 161, 194, 0.16)", type: "dashed" } }
        },
        series: series.map((entry, index) => ({
            name: entry.name,
            type: "line",
            smooth: true,
            symbol: "circle",
            symbolSize: 7,
            lineStyle: { width: 2.5, color: colors[index % colors.length] },
            itemStyle: { color: colors[index % colors.length] },
            areaStyle: {
                color: {
                    type: "linear",
                    x: 0,
                    y: 0,
                    x2: 0,
                    y2: 1,
                    colorStops: [
                        { offset: 0, color: `${colors[index % colors.length]}44` },
                        { offset: 1, color: `${colors[index % colors.length]}00` }
                    ]
                }
            },
            data: entry.data
        }))
    }, true);
}

async function loadSitesConfig() {
    elements.totalCount.textContent = "正在加载网站配置...";

    try {
        const response = await fetch(API_BASE + "/api/sites/config");
        if (!response.ok) {
            throw new Error("Failed to load sites config");
        }

        configuredSites = await response.json();
        configuredSites = Array.isArray(configuredSites) ? configuredSites : [];
        elements.totalCount.textContent = `共 ${configuredSites.length} 个站点配置`;
        updateOverview();
        renderSitesSummary();

        if (!configuredSites.length) {
            elements.sitesGrid.innerHTML = `
                <div class="empty-state">
                    <div class="empty-state-icon"><i data-lucide="globe-lock"></i></div>
                    <div class="empty-state-title">还没有站点配置</div>
                    <div class="empty-state-copy">先新增一个站点，之后即可开始抓取并展示 VPS 数据。</div>
                </div>
            `;
            renderIcons();
            return;
        }

        renderSitesConfigCards();
    } catch (error) {
        console.error("Failed to load sites config:", error);
        elements.totalCount.textContent = "网站配置加载失败";
        renderSitesSummary(true);
        elements.sitesGrid.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon"><i data-lucide="triangle-alert"></i></div>
                <div class="empty-state-title">网站配置加载失败</div>
                <div class="empty-state-copy">请稍后重试，或检查后端服务是否正常。</div>
            </div>
        `;
        renderIcons();
        showToast("error", "站点配置加载失败", "无法获取站点配置列表。");
    }
}

function renderSitesConfigCards() {
    const orderedSites = getOrderedConfiguredSites(configuredSites);
    elements.sitesGrid.innerHTML = orderedSites.map((site) => `
            <article
                class="site-card${draggedSiteId === site.id ? " is-dragging" : ""}${dragHandleArmedSiteId === site.id ? " is-drag-armed" : ""}${dragOverSiteId === site.id ? " drag-over" : ""}${dragOverSiteId === site.id && dragOverPosition === "before" ? " drag-before" : ""}${dragOverSiteId === site.id && dragOverPosition === "after" ? " drag-after" : ""}"
                data-site-id="${escapeAttribute(site.id || "")}"
                draggable="${dragHandleArmedSiteId === site.id ? "true" : "false"}"
                ondragstart="handleSiteCardDragStart(event, '${escapeJs(site.id)}')"
                ondragover="handleSiteCardDragOver(event, '${escapeJs(site.id)}')"
                ondragleave="handleSiteCardDragLeave(event, '${escapeJs(site.id)}')"
                ondrop="handleSiteCardDrop(event, '${escapeJs(site.id)}')"
                ondragend="handleSiteCardDragEnd()"
            >
                <div class="site-card-header">
                    <div>
                        <div class="site-card-name">${escapeHtml(site.name || "-")}</div>
                        <div class="site-card-id">${escapeHtml(site.id || "-")}</div>
                    </div>
                    <div class="site-card-header-side">
                        <span class="site-card-status ${site.enabled ? "enabled" : "disabled"}">
                            ${site.enabled ? "已启用" : "已停用"}
                        </span>
                        <span
                            class="site-card-drag-handle"
                            data-site-drag-handle="true"
                            title="拖拽调整顺序"
                            aria-label="拖拽调整顺序"
                            onmousedown="armSiteCardDrag(event, '${escapeJs(site.id)}')"
                            onmouseup="disarmSiteCardDrag()"
                        >
                            <i data-lucide="grip-vertical"></i>
                        </span>
                    </div>
                </div>
                <a class="site-card-url" href="${escapeAttribute(site.url || "#")}" target="_blank" rel="noopener">${escapeHtml(site.url || "-")}</a>
                <div class="site-card-meta">
                    <div class="site-card-meta-item">
                        <div class="site-card-meta-label">站点域名</div>
                        <div class="site-card-meta-value">${escapeHtml(getHostname(site.url))}</div>
                    </div>
                    <div class="site-card-meta-item">
                        <div class="site-card-meta-label">已抓取产品数</div>
                        <div class="site-card-meta-value">${escapeHtml(String(site.product_count || 0))}</div>
                    </div>
                    <div class="site-card-meta-item">
                        <div class="site-card-meta-label">选择器字段数</div>
                        <div class="site-card-meta-value">${escapeHtml(String(getSelectorCount(site)))}</div>
                    </div>
                </div>
                <div class="site-card-actions">
                    <button type="button" onclick="crawlSite('${escapeJs(site.id)}')" class="crawl">
                        <i data-lucide="scan-search"></i>
                        <span>抓取</span>
                    </button>
                    <button type="button" onclick="clearSiteProducts('${escapeJs(site.id)}', '${escapeJs(site.name || site.id)}')" class="warn">
                        <i data-lucide="eraser"></i>
                        <span>清空</span>
                    </button>
                    <button type="button" onclick="editSite('${escapeJs(site.id)}')">
                        <i data-lucide="square-pen"></i>
                        <span>编辑</span>
                    </button>
                    <button type="button" onclick="deleteSite('${escapeJs(site.id)}')" class="delete">
                        <i data-lucide="trash-2"></i>
                        <span>删除</span>
                    </button>
                </div>
            </article>
        `).join("");

    renderIcons();
}

function openModal(siteId = null) {
    elements.siteModal.classList.remove("hidden");
    elements.siteModal.setAttribute("aria-hidden", "false");

    if (siteId) {
        const site = configuredSites.find((entry) => entry.id === siteId);
        elements.modalTitle.textContent = "编辑网站";
        if (site) {
            elements.siteId.value = site.id || "";
            elements.siteId.disabled = true;
            elements.siteName.value = site.name || "";
            elements.siteUrl.value = site.url || "";
            elements.siteEnabled.checked = site.enabled !== false;
        }
        return;
    }

    elements.modalTitle.textContent = "新增网站";
    elements.siteForm.reset();
    elements.siteId.disabled = false;
    elements.siteEnabled.checked = true;
}

function closeModal() {
    elements.siteModal.classList.add("hidden");
    elements.siteModal.setAttribute("aria-hidden", "true");
    elements.siteForm.reset();
    elements.siteId.disabled = false;
    elements.siteEnabled.checked = true;
}

function openConfirmModal(action) {
    pendingConfirmAction = action;
    elements.confirmTitle.textContent = action.title;
    elements.confirmMessage.textContent = action.message;
    setButtonLoading(elements.confirmDelete, false);
    elements.confirmModal.classList.remove("hidden");
    elements.confirmModal.setAttribute("aria-hidden", "false");
}

function closeConfirmModal() {
    pendingConfirmAction = null;
    elements.confirmModal.classList.add("hidden");
    elements.confirmModal.setAttribute("aria-hidden", "true");
    setButtonLoading(elements.confirmDelete, false);
}

async function handleSiteSubmit(event) {
    event.preventDefault();

    const siteId = elements.siteId.value.trim().toLowerCase();
    const siteName = elements.siteName.value.trim();
    const siteUrl = elements.siteUrl.value.trim();
    const isEdit = elements.siteId.disabled;
    const existingSite = isEdit ? configuredSites.find((site) => site.id === siteId) : null;

    if (!/^[a-z0-9_-]+$/.test(siteId)) {
        showToast("error", "网站 ID 不合法", "只能包含小写字母、数字、连字符和下划线。");
        return;
    }

    const siteData = {
        ...(existingSite || {}),
        id: siteId,
        name: siteName,
        url: siteUrl,
        enabled: elements.siteEnabled.checked,
        selectors: existingSite?.selectors ? { ...existingSite.selectors } : { ...DEFAULT_SELECTORS }
    };
    delete siteData.product_count;

    const method = isEdit ? "PUT" : "POST";
    const url = API_BASE + "/api/sites/config" + (isEdit ? "/" + siteData.id : "");
    const submitButton = elements.siteForm.querySelector('button[type="submit"]');
    setButtonLoading(submitButton, true);

    try {
        const response = await fetch(url, {
            method,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(siteData)
        });

        const data = await safeJson(response);
        if (!response.ok) {
            showToast("error", "保存失败", data.error || "站点配置未能成功保存。");
            return;
        }

        closeModal();
        await Promise.all([loadSites(), loadSitesConfig()]);
        if (currentView === "products") {
            await loadProducts();
        } else if (currentView === "chart") {
            await loadPriceHistory();
        }

        showToast("success", isEdit ? "网站已更新" : "网站已新增", "配置已保存并刷新当前视图。");
    } catch (error) {
        console.error("Failed to save site:", error);
        showToast("error", "保存失败", "无法提交网站配置。");
    } finally {
        setButtonLoading(submitButton, false);
    }
}

window.editSite = function(siteId) {
    openModal(siteId);
};

window.deleteSite = function(siteId) {
    if (!siteId) {
        return;
    }
    openConfirmModal({
        type: "delete-site-config",
        siteId,
        title: "删除网站配置",
        message: "确认后将从当前配置中移除 " + siteId + "，该操作会立即刷新站点视图。"
    });
};

window.clearSiteProducts = function(siteId, siteName) {
    if (!siteId) {
        return;
    }
    const label = siteName || siteId;
    openConfirmModal({
        type: "clear-site-products",
        siteId,
        title: "清空站点抓取数据",
        message: "确认后将清空 " + label + " 的全部抓取结果和价格历史，该操作不可撤销。"
    });
};

window.deleteProduct = function(vpsId) {
    if (!vpsId) {
        return;
    }
    openConfirmModal({
        type: "delete-product",
        vpsId,
        title: "删除产品数据",
        message: "确认后将删除这条抓取结果，并同步移除对应的历史记录。"
    });
};

window.crawlSite = function(siteId) {
    if (!siteId) {
        return;
    }
    startCrawlTask(siteId);
};

window.handleSiteCardDragStart = function(event, siteId) {
    if (dragHandleArmedSiteId !== siteId) {
        event.preventDefault();
        disarmSiteCardDrag();
        return;
    }

    draggedSiteId = siteId;
    dragOverSiteId = null;
    dragOverPosition = "before";
    if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", siteId);
    }
    syncSiteCardDragState();
};

window.handleSiteCardDragOver = function(event, siteId) {
    if (!draggedSiteId || draggedSiteId === siteId) {
        return;
    }

    const sourceSite = configuredSites.find((site) => site.id === draggedSiteId);
    const targetSite = configuredSites.find((site) => site.id === siteId);
    if (!sourceSite || !targetSite || isSiteEnabled(sourceSite) !== isSiteEnabled(targetSite)) {
        return;
    }

    event.preventDefault();
    if (event.dataTransfer) {
        event.dataTransfer.dropEffect = "move";
    }
    const nextPosition = getSiteDragPosition(event);
    if (dragOverSiteId !== siteId || dragOverPosition !== nextPosition) {
        dragOverSiteId = siteId;
        dragOverPosition = nextPosition;
        syncSiteCardDragState();
    }
};

window.handleSiteCardDragLeave = function(event, siteId) {
    const relatedTarget = event.relatedTarget;
    if (relatedTarget && event.currentTarget?.contains(relatedTarget)) {
        return;
    }

    if (dragOverSiteId === siteId) {
        dragOverSiteId = null;
        dragOverPosition = "before";
        syncSiteCardDragState();
    }
};

window.handleSiteCardDrop = async function(event, siteId) {
    event.preventDefault();

    if (!draggedSiteId || draggedSiteId === siteId) {
        resetSiteCardDragState();
        return;
    }

    const nextSites = reorderConfiguredSites(draggedSiteId, siteId, dragOverPosition);
    if (!nextSites) {
        resetSiteCardDragState();
        showToast("info", "分组顺序已固定", "已启用和已停用站点会分组显示，拖拽仅调整各自分组内的顺序。");
        return;
    }

    configuredSites = nextSites;
    resetSiteCardDragState();
    renderSitesConfigCards();

    try {
        await saveConfiguredSitesOrder(configuredSites.map((site) => site.id).filter(Boolean));
        showToast("success", "排序已更新", "站点卡片顺序已保存。");
    } catch (error) {
        console.error("Failed to reorder site cards:", error);
        await loadSitesConfig();
        showToast("error", "排序保存失败", "拖拽顺序未能写入配置文件，已恢复最新配置。");
    }
};

window.handleSiteCardDragEnd = function() {
    resetSiteCardDragState();
    syncSiteCardDragState();
};

window.armSiteCardDrag = function(event, siteId) {
    const card = event.currentTarget?.closest(".site-card[data-site-id]");
    dragHandleArmedSiteId = siteId;
    if (card) {
        card.setAttribute("draggable", "true");
    }
    syncSiteCardDragState();
};

window.disarmSiteCardDrag = function() {
    if (!draggedSiteId) {
        document.querySelectorAll(".site-card[data-site-id]").forEach((card) => {
            card.setAttribute("draggable", "false");
        });
        dragHandleArmedSiteId = null;
        syncSiteCardDragState();
    }
};

async function handleConfirmAction() {
    if (!pendingConfirmAction) {
        closeConfirmModal();
        return;
    }

    const action = pendingConfirmAction;
    setButtonLoading(elements.confirmDelete, true);

    try {
        if (action.type === "delete-site-config") {
            await confirmDeleteSiteConfig(action.siteId);
        } else if (action.type === "clear-site-products") {
            await confirmClearSiteProducts(action.siteId);
        } else if (action.type === "delete-product") {
            await confirmDeleteProduct(action.vpsId);
        } else {
            showToast("error", "操作失败", "未识别的确认操作。");
        }
    } catch (error) {
        console.error("Failed to handle confirm action:", error);
        showToast("error", "操作失败", "提交删除请求时发生错误。");
    } finally {
        setButtonLoading(elements.confirmDelete, false);
    }
}

async function confirmDeleteSiteConfig(siteId) {
    const response = await fetch(API_BASE + "/api/sites/config/" + siteId, { method: "DELETE" });
    const data = await safeJson(response);
    if (!response.ok) {
        showToast("error", "删除失败", data.error || "站点配置未能删除。");
        return;
    }

    closeConfirmModal();
    await Promise.all([loadSites(), loadSitesConfig()]);
    if (currentView === "products") {
        currentPage = 1;
        await loadProducts();
    } else if (currentView === "chart") {
        await loadPriceHistory();
    }

    showToast("success", "网站已删除", siteId + " 已从配置列表移除。");
}

async function confirmClearSiteProducts(siteId) {
    const response = await fetch(API_BASE + "/api/sites/" + encodeURIComponent(siteId) + "/products", { method: "DELETE" });
    const data = await safeJson(response);
    if (!response.ok) {
        showToast("error", "清空失败", data.error || "站点抓取数据未能清空。");
        return;
    }

    closeConfirmModal();
    await Promise.all([loadSites(), loadSitesConfig()]);
    if (currentView === "products") {
        currentPage = 1;
        await loadProducts();
    } else if (currentView === "chart") {
        await loadPriceHistory();
    }

    showToast("success", "站点数据已清空", siteId + " 共清除了 " + Number(data.removed || 0) + " 条产品记录。");
}

async function confirmDeleteProduct(vpsId) {
    const shouldGoPrevPage = productsState.items.length === 1 && currentPage > 1;
    const response = await fetch(API_BASE + "/api/vps/" + vpsId, { method: "DELETE" });
    const data = await safeJson(response);
    if (!response.ok) {
        showToast("error", "删除失败", data.error || "产品数据未能删除。");
        return;
    }

    closeConfirmModal();
    if (shouldGoPrevPage) {
        currentPage -= 1;
    }

    await Promise.all([loadSites(), loadSitesConfig()]);
    await loadProducts();
    if (currentView === "chart") {
        await loadPriceHistory();
    }

    showToast("success", "产品已删除", "产品记录 #" + vpsId + " 已移除。");
}

async function startCrawlTask(siteId = null) {
    const button = siteId ? null : elements.crawlAllBtn;
    if (button) {
        setButtonLoading(button, true);
    }

    try {
        const endpoint = siteId
            ? API_BASE + "/api/crawl/run/" + encodeURIComponent(siteId)
            : API_BASE + "/api/crawl/run";
        const response = await fetch(endpoint, { method: "POST" });
        const data = await safeJson(response);

        if (!response.ok) {
            showToast("error", "抓取启动失败", data.error || "无法启动抓取任务。");
            return;
        }

        activeCrawlTasks.add(data.task_id);
        updateOverview();
        showToast(
            "info",
            siteId ? "单站抓取已启动" : "全部抓取已启动",
            siteId ? (siteId + " 正在后台抓取。") : "全部启用网站正在后台抓取。"
        );

        pollCrawlTask(data.task_id, siteId);
    } catch (error) {
        console.error("Failed to start crawl task:", error);
        showToast("error", "抓取启动失败", "后台抓取任务没有成功启动。");
    } finally {
        if (button) {
            setButtonLoading(button, false);
        }
    }
}

async function pollCrawlTask(taskId, siteId = null) {
    const maxAttempts = 180;
    let attempts = 0;

    while (attempts < maxAttempts && activeCrawlTasks.has(taskId)) {
        attempts += 1;
        try {
            const response = await fetch(API_BASE + "/api/crawl/tasks/" + encodeURIComponent(taskId));
            const data = await safeJson(response);

            if (!response.ok) {
                activeCrawlTasks.delete(taskId);
                updateOverview();
                showToast("error", "抓取状态失败", data.error || "无法读取抓取任务状态。");
                return;
            }

            if (data.status === "success") {
                activeCrawlTasks.delete(taskId);
                updateOverview();
                await refreshDataAfterCrawl();
                showToast(
                    "success",
                    siteId ? "单站抓取完成" : "全部抓取完成",
                    "本次共抓取 " + Number(data.product_count || 0) + " 条产品数据。"
                );
                return;
            }

            if (data.status === "failed") {
                activeCrawlTasks.delete(taskId);
                updateOverview();
                showToast("error", "抓取失败", data.message || "后台抓取任务执行失败。");
                return;
            }
        } catch (error) {
            console.error("Failed to poll crawl task:", error);
        }

        await delay(2000);
    }

    if (activeCrawlTasks.has(taskId)) {
        activeCrawlTasks.delete(taskId);
        updateOverview();
        showToast("error", "抓取超时", "任务状态等待超时，请稍后手动刷新确认结果。");
    }
}

async function refreshDataAfterCrawl() {
    await Promise.all([loadSites(), loadSitesConfig()]);
    if (currentView === "products") {
        await loadProducts();
    } else if (currentView === "chart") {
        await loadPriceHistory();
    }
}

function updateOverview() {
    const cards = getOverviewCards();
    elements.overviewGrid.classList.toggle("compact", currentView === "sites");
    elements.overviewGrid.innerHTML = cards.map((card) =>
        '<article class="overview-card">' +
            '<div class="overview-label">' + escapeHtml(card.label) + '</div>' +
            '<div class="overview-value">' + escapeHtml(card.value) + '</div>' +
            '<div class="overview-meta">' + escapeHtml(card.meta) + '</div>' +
        '</article>'
    ).join("");
}

function getOverviewCards() {
    if (currentView === "chart") {
        return [
            { label: "监测站点", value: String(siteStats.enabled), meta: "当前已启用并可用于走势分析" },
            { label: "走势范围", value: String(chartState.days) + " 天", meta: "当前图表所选时间窗口" },
            { label: "可用曲线", value: String(chartState.siteCount), meta: "具备历史价格数据的站点数" },
            { label: "图表视图", value: "Price Trend", meta: "用于观察站点平均价格走势" }
        ];
    }

    if (currentView === "monitor") {
        return [
            { label: "监控任务", value: String(activeMonitorTasks.size), meta: "当前正在后台执行的监控扫描数" },
            { label: "启用监控", value: String(monitorSitesState.filter((site) => site.enabled === true).length), meta: "已开启定时监控的站点数量" },
            { label: "启用站点", value: String(siteStats.enabled), meta: "当前可参与监控的有效站点" },
            { label: "通知模式", value: "Monitor", meta: "支持有货检测、通知时机和渠道覆盖" }
        ];
    }

    if (currentView === "sites") {
        return [
            { label: "站点总数", value: String(configuredSites.length || siteStats.total), meta: "当前配置文件中的站点数量" },
            { label: "启用站点", value: String(siteStats.enabled), meta: "会参与抓取和展示的站点" },
            { label: "进行中任务", value: String(activeCrawlTasks.size), meta: "当前后台抓取任务数量" },
            { label: "管理视图", value: "Sites", meta: "支持单站或全部站点重新抓取" }
        ];
    }

    return [
        { label: "总产品数", value: String(productsState.total), meta: "后端接口返回的当前总记录数" },
        { label: "当前页结果", value: String(productsState.filtered), meta: "第 " + currentPage + " 页，共 " + totalPages + " 页" },
        { label: "启用站点", value: String(siteStats.enabled), meta: "当前可参与抓取和筛选的站点" },
        { label: "当前视图", value: "Products", meta: "当前排序：" + getSortLabel(currentSort.by) + " " + (currentSort.order === "asc" ? "↑" : "↓") }
    ];
}

function renderActiveFilters() {
    const filters = [];
    if (elements.siteFilter.value) {
        filters.push("站点: " + (elements.siteFilter.options[elements.siteFilter.selectedIndex]?.text || elements.siteFilter.value));
    }
    if (elements.nameFilter.value.trim()) {
        filters.push("名称: " + elements.nameFilter.value.trim());
    }
    if (elements.minPrice.value || elements.maxPrice.value) {
        filters.push("价格: " + (elements.minPrice.value || "0") + " - " + (elements.maxPrice.value || "不限"));
    }
    if (elements.cpuFilter.value.trim()) {
        filters.push("CPU: " + elements.cpuFilter.value.trim());
    }
    if (elements.ramFilter.value.trim()) {
        filters.push("内存: " + elements.ramFilter.value.trim());
    }
    if (elements.statusFilter?.value) {
        filters.push("状态: " + formatProductAvailabilityLabel(elements.statusFilter.value));
    }

    if (!filters.length) {
        elements.activeFiltersList.innerHTML = '<span class="filter-chip muted">未应用筛选</span>';
        updateOverview();
        return;
    }

    elements.activeFiltersList.innerHTML = filters.map((filter) =>
        '<span class="filter-chip">' + escapeHtml(filter) + '</span>'
    ).join("");
    updateOverview();
}

function renderSortButtons() {
    elements.sortButtons.forEach((button) => {
        const sortBy = button.dataset.sortBy;
        const isActive = currentSort.by === sortBy;
        const tableHeader = button.closest("th");
        button.classList.toggle("active", isActive);
        button.setAttribute(
            "aria-label",
            getSortLabel(sortBy) + "，当前" + (isActive ? (currentSort.order === "asc" ? "升序" : "降序") : "未排序")
        );

        if (tableHeader) {
            tableHeader.classList.toggle("active-sort-column", isActive);
            tableHeader.setAttribute(
                "aria-sort",
                isActive ? (currentSort.order === "asc" ? "ascending" : "descending") : "none"
            );
        }

        const label = getSortLabel(sortBy);
        const indicator = isActive ? (currentSort.order === "asc" ? "↑" : "↓") : "";
        button.innerHTML = indicator
            ? escapeHtml(label) + ' <span class="sort-indicator">' + indicator + '</span>'
            : escapeHtml(label);
    });
}

function getSortLabel(sortBy) {
    const labels = {
        name: "产品名称",
        site_name: "厂商",
        price: "价格",
        location: "位置",
        created_at: "抓取时间"
    };
    return labels[sortBy] || sortBy;
}

function renderChartSummary() {
    const selectedSiteLabel = elements.chartSiteFilter.value
        ? elements.chartSiteFilter.options[elements.chartSiteFilter.selectedIndex]?.text || elements.chartSiteFilter.value
        : "全部站点";

    elements.chartSummary.innerHTML =
        '<div class="summary-pill">' +
            '<span class="summary-pill-label">当前站点</span>' +
            '<span class="summary-pill-value">' + escapeHtml(selectedSiteLabel) + '</span>' +
        '</div>' +
        '<div class="summary-pill">' +
            '<span class="summary-pill-label">时间窗口</span>' +
            '<span class="summary-pill-value">最近 ' + escapeHtml(String(chartState.days)) + ' 天</span>' +
        '</div>' +
        '<div class="summary-pill">' +
            '<span class="summary-pill-label">可用曲线</span>' +
            '<span class="summary-pill-value">' + escapeHtml(String(chartState.siteCount)) + '</span>' +
        '</div>';
}

function formatAvailabilityLabel(status) {
    const labels = {
        in_stock: "有货",
        out_of_stock: "无货",
        unknown: "未知"
    };
    return labels[status] || status || "-";
}

function formatNotifyTimingLabel(value) {
    const labels = {
        back_in_stock: "无货转有货",
        every_scan_if_in_stock: "每次有货都通知"
    };
    return labels[value] || value || "-";
}

function renderSitesSummary(isError = false) {
    const total = configuredSites.length || siteStats.total;
    const enabled = siteStats.enabled;
    const mode = isError ? "读取失败" : "启用优先";
    const note = isError ? "站点配置读取异常" : "已启用自动靠前，同组支持拖拽排序";

    elements.sitesSummary.innerHTML =
        '<div class="summary-pill">' +
            '<span class="summary-pill-label">总配置</span>' +
            '<span class="summary-pill-value">' + escapeHtml(String(total)) + '</span>' +
        '</div>' +
        '<div class="summary-pill">' +
            '<span class="summary-pill-label">启用中</span>' +
            '<span class="summary-pill-value">' + escapeHtml(String(enabled)) + '</span>' +
        '</div>' +
        '<div class="summary-pill">' +
            '<span class="summary-pill-label">当前模式</span>' +
            '<span class="summary-pill-value">' + escapeHtml(mode) + '</span>' +
        '</div>' +
        '<div class="summary-pill">' +
            '<span class="summary-pill-label">排序规则</span>' +
            '<span class="summary-pill-value">' + escapeHtml(note) + '</span>' +
        '</div>';
}

async function loadMonitorDashboard() {
    elements.totalCount.textContent = "正在加载监控配置...";
    await Promise.all([
        loadMonitorSettings(),
        loadMonitorSites(),
        loadMonitorScans(),
        loadMonitorNotifications()
    ]);
    elements.totalCount.textContent = "监控配置和最新记录已同步";
    updateOverview();
}

async function loadMonitorSettings() {
    try {
        const response = await fetch(API_BASE + "/api/monitor/settings");
        if (!response.ok) {
            throw new Error("Failed to load monitor settings");
        }
        const settings = await response.json();
        elements.monitorEnabled.checked = settings.enabled === true;
        elements.monitorPollSeconds.value = String(settings.scheduler_poll_seconds || 30);
        elements.monitorNotifyTiming.value = settings.default_notify_timing || "back_in_stock";
        elements.monitorTemplate.value = settings.default_template || "";
        renderMonitorSchedulerStatus(settings);

        const telegram = settings.default_channels?.telegram || {};
        const qq = settings.default_channels?.qq || {};
        const wecom = settings.default_channels?.wecom || {};

        elements.telegramEnabled.checked = telegram.enabled === true;
        elements.telegramBotToken.value = telegram.bot_token || "";
        elements.telegramChatId.value = telegram.chat_id || "";
        elements.qqEnabled.checked = qq.enabled === true;
        elements.qqWebhookUrl.value = qq.webhook_url || "";
        elements.wecomEnabled.checked = wecom.enabled === true;
        elements.wecomWebhookUrl.value = wecom.webhook_url || "";
    } catch (error) {
        console.error("Failed to load monitor settings:", error);
        renderMonitorSchedulerStatus({ enabled: false, scheduler_poll_seconds: 30 });
        showToast("error", "监控配置加载失败", "无法读取全局监控设置。");
    }
}

async function saveMonitorSettings() {
    setButtonLoading(elements.saveMonitorSettingsBtn, true);
    try {
        const response = await fetch(API_BASE + "/api/monitor/settings", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                enabled: elements.monitorEnabled.checked,
                scheduler_poll_seconds: Number(elements.monitorPollSeconds.value || 30),
                default_notify_timing: elements.monitorNotifyTiming.value,
                default_template: elements.monitorTemplate.value.trim(),
                default_channels: {
                    telegram: {
                        enabled: elements.telegramEnabled.checked,
                        bot_token: elements.telegramBotToken.value.trim(),
                        chat_id: elements.telegramChatId.value.trim()
                    },
                    qq: {
                        enabled: elements.qqEnabled.checked,
                        webhook_url: elements.qqWebhookUrl.value.trim()
                    },
                    wecom: {
                        enabled: elements.wecomEnabled.checked,
                        webhook_url: elements.wecomWebhookUrl.value.trim()
                    }
                }
            })
        });
        const data = await safeJson(response);
        if (!response.ok) {
            showToast("error", "保存失败", data.error || "监控设置未能保存。");
            return;
        }
        showToast("success", "监控设置已保存", "全局监控配置已更新。");
    } catch (error) {
        console.error("Failed to save monitor settings:", error);
        showToast("error", "保存失败", "无法提交监控设置。");
    } finally {
        setButtonLoading(elements.saveMonitorSettingsBtn, false);
    }
}

async function loadMonitorSites() {
    try {
        const response = await fetch(API_BASE + "/api/monitor/sites");
        if (!response.ok) {
            throw new Error("Failed to load monitor sites");
        }
        const items = await response.json();
        monitorSitesState = Array.isArray(items) ? items : [];
        renderMonitorSites(monitorSitesState);
        updateOverview();
    } catch (error) {
        console.error("Failed to load monitor sites:", error);
        monitorSitesState = [];
        elements.monitorSitesGrid.innerHTML =
            '<div class="empty-state">' +
                '<div class="empty-state-icon"><i data-lucide="radar"></i></div>' +
                '<div class="empty-state-title">监控站点加载失败</div>' +
                '<div class="empty-state-copy">请稍后重试，或检查后端服务是否正常。</div>' +
            '</div>';
        renderIcons();
    }
}

function renderMonitorSites(items) {
    if (!items.length) {
        expandedMonitorSites.clear();
        elements.monitorSitesGrid.innerHTML =
            '<div class="empty-state">' +
                '<div class="empty-state-icon"><i data-lucide="radar"></i></div>' +
                '<div class="empty-state-title">还没有可监控站点</div>' +
                '<div class="empty-state-copy">先在网站管理页配置站点，再回来设置监控规则。</div>' +
            '</div>';
        renderIcons();
        return;
    }

    const validSiteIds = new Set(items.map((site) => String(site.site_id || "")));
    Array.from(expandedMonitorSites).forEach((siteId) => {
        if (!validSiteIds.has(siteId)) {
            expandedMonitorSites.delete(siteId);
        }
    });

    elements.monitorSitesGrid.innerHTML = items.map((site) => {
        const siteId = String(site.site_id || "");
        const isExpanded = expandedMonitorSites.has(siteId);

        const statusClass = site.current_availability_status === "in_stock"
            ? "enabled"
            : site.current_availability_status === "out_of_stock"
                ? "disabled"
                : "";
        const statusLabel = formatAvailabilityLabel(site.current_availability_status);
        const enabledLabel = site.enabled ? "已启用" : "已停用";
        const lastScanned = site.last_scanned_at ? formatDateTime(site.last_scanned_at) : "未扫描";
        const nextScan = site.next_scan_at ? formatDateTime(site.next_scan_at) : "待调度";

        return (
            '<article class="monitor-site-card ' + (isExpanded ? 'expanded' : '') + '" data-monitor-site-id="' + escapeAttribute(siteId) + '">' +
                '<div class="monitor-site-summary">' +
                    '<button type="button" class="monitor-site-toggle" aria-expanded="' + (isExpanded ? 'true' : 'false') + '" onclick="toggleMonitorSite(\'' + escapeJs(siteId) + '\')">' +
                        '<span class="monitor-site-toggle-icon"><i data-lucide="' + (isExpanded ? 'chevron-down' : 'chevron-right') + '"></i></span>' +
                        '<span class="monitor-site-toggle-copy">' +
                            '<span class="site-card-name">' + escapeHtml(site.site_name || "-") + '</span>' +
                            '<span class="site-card-id">' + escapeHtml(siteId || "-") + '</span>' +
                        '</span>' +
                    '</button>' +
                    '<div class="monitor-site-summary-meta">' +
                        '<span class="site-card-status ' + statusClass + '">' + escapeHtml(statusLabel) + '</span>' +
                        '<span class="monitor-summary-pill">间隔 ' + escapeHtml(String(site.interval_seconds || 1800)) + 's</span>' +
                        '<span class="monitor-summary-pill">' + enabledLabel + '</span>' +
                        '<span class="monitor-summary-pill">上次 ' + escapeHtml(lastScanned) + '</span>' +
                    '</div>' +
                    '<div class="monitor-site-summary-actions">' +
                        '<button type="button" class="action-btn secondary action-btn-inline" onclick="runMonitorSite(\'' + escapeJs(siteId) + '\')">' +
                            '<span class="btn-icon"><i data-lucide="play"></i></span>' +
                            '<span>立即扫描</span>' +
                        '</button>' +
                        '<button type="button" class="action-btn primary action-btn-inline" onclick="saveMonitorSite(\'' + escapeJs(siteId) + '\')">' +
                            '<span class="btn-icon"><i data-lucide="save"></i></span>' +
                            '<span>保存</span>' +
                        '</button>' +
                    '</div>' +
                '</div>' +
                '<div class="monitor-site-details">' +
                    '<div class="monitor-site-grid">' +
                        '<label class="checkbox-label">' +
                            '<input type="checkbox" data-field="enabled" ' + (site.enabled ? "checked" : "") + '>' +
                            '<span>启用该站点监控</span>' +
                        '</label>' +
                        '<div class="form-group"><label>扫描间隔（秒）</label><input type="number" data-field="interval_seconds" min="60" value="' + escapeAttribute(String(site.interval_seconds || 1800)) + '"></div>' +
                        '<div class="form-group"><label>有货判断规则</label><select class="filter-select" data-field="availability_rule_type">' +
                            '<option value="exists" ' + (site.availability_rule?.type === "exists" ? "selected" : "") + '>抓到产品即有货</option>' +
                            '<option value="selector_text" ' + (site.availability_rule?.type === "selector_text" ? "selected" : "") + '>按页面文本判断</option>' +
                            '<option value="custom_parser" ' + (site.availability_rule?.type === "custom_parser" ? "selected" : "") + '>站点专用逻辑</option>' +
                        '</select></div>' +
                        '<div class="form-group"><label>文本选择器</label><input type="text" data-field="selector" value="' + escapeAttribute(site.availability_rule?.selector || "") + '" placeholder=".stock-status, .buy-button"></div>' +
                        '<div class="form-group"><label>有货关键词</label><input type="text" data-field="in_stock_keywords" value="' + escapeAttribute(site.availability_rule?.in_stock_keywords || "") + '" placeholder="buy now, in stock, order"></div>' +
                        '<div class="form-group"><label>无货关键词</label><input type="text" data-field="out_of_stock_keywords" value="' + escapeAttribute(site.availability_rule?.out_of_stock_keywords || "") + '" placeholder="out of stock, sold out"></div>' +
                        '<div class="form-group"><label>通知时机</label><select class="filter-select" data-field="notify_timing">' +
                            '<option value="" ' + (!site.notify_timing ? "selected" : "") + '>继承全局默认</option>' +
                            '<option value="back_in_stock" ' + (site.notify_timing === "back_in_stock" ? "selected" : "") + '>无货转有货</option>' +
                            '<option value="every_scan_if_in_stock" ' + (site.notify_timing === "every_scan_if_in_stock" ? "selected" : "") + '>每次有货都通知</option>' +
                        '</select></div>' +
                        '<div class="form-group"><label>渠道覆盖</label><input type="text" data-field="channel_override" value="' + escapeAttribute((site.channel_override || []).join(",")) + '" placeholder="telegram,qq,wecom，留空继承全局"></div>' +
                        '<div class="form-group monitor-site-template"><label>站点模板覆盖</label><textarea class="monitor-textarea" rows="4" data-field="template_override" placeholder="留空继承全局模板">' + escapeHtml(site.template_override || "") + '</textarea></div>' +
                    '</div>' +
                    '<div class="monitor-site-footer"><div class="monitor-site-meta"><span>上次扫描：' + escapeHtml(lastScanned) + '</span><span>下次扫描：' + escapeHtml(nextScan) + '</span></div></div>' +
                '</div>' +
            '</article>'
        );
    }).join("");
    renderIcons();
}

window.toggleMonitorSite = function(siteId) {
    const normalizedSiteId = String(siteId || "");
    if (!normalizedSiteId) {
        return;
    }

    if (expandedMonitorSites.has(normalizedSiteId)) {
        expandedMonitorSites.delete(normalizedSiteId);
    } else {
        expandedMonitorSites.add(normalizedSiteId);
    }

    renderMonitorSites(monitorSitesState);
};

window.saveMonitorSite = async function(siteId) {
    const card = elements.monitorSitesGrid.querySelector('[data-monitor-site-id="' + siteId + '"]');
    if (!card) {
        return;
    }

    const payload = {
        enabled: card.querySelector('[data-field="enabled"]').checked,
        interval_seconds: Number(card.querySelector('[data-field="interval_seconds"]').value || 1800),
        notify_timing: card.querySelector('[data-field="notify_timing"]').value,
        channel_override: splitCommaValues(card.querySelector('[data-field="channel_override"]').value),
        template_override: card.querySelector('[data-field="template_override"]').value.trim(),
        availability_rule: {
            type: card.querySelector('[data-field="availability_rule_type"]').value,
            selector: card.querySelector('[data-field="selector"]').value.trim(),
            in_stock_keywords: card.querySelector('[data-field="in_stock_keywords"]').value.trim(),
            out_of_stock_keywords: card.querySelector('[data-field="out_of_stock_keywords"]').value.trim()
        }
    };

    try {
        const response = await fetch(API_BASE + "/api/monitor/sites/" + encodeURIComponent(siteId), {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await safeJson(response);
        if (!response.ok) {
            showToast("error", "保存失败", data.error || "站点监控配置未能保存。");
            return;
        }
        await loadMonitorSites();
        showToast("success", "站点监控已保存", siteId + " 的监控配置已更新。");
    } catch (error) {
        console.error("Failed to save monitor site:", error);
        showToast("error", "保存失败", "无法提交站点监控配置。");
    }
};

window.runMonitorSite = function(siteId) {
    if (!siteId) {
        return;
    }
    startMonitorTask(siteId);
};

async function loadMonitorScans() {
    try {
        const response = await fetch(API_BASE + "/api/monitor/scans?limit=30");
        if (!response.ok) {
            throw new Error("Failed to load monitor scans");
        }
        const items = await response.json();
        renderMonitorScans(Array.isArray(items) ? items : []);
    } catch (error) {
        console.error("Failed to load monitor scans:", error);
        elements.monitorScansTableBody.innerHTML = '<tr class="loading-row"><td colspan="6">扫描记录加载失败</td></tr>';
    }
}

function renderMonitorScans(items) {
    if (!items.length) {
        elements.monitorScansTableBody.innerHTML = '<tr class="loading-row"><td colspan="6">暂无扫描记录</td></tr>';
        return;
    }
    elements.monitorScansTableBody.innerHTML = items.map((item) =>
        '<tr>' +
            '<td>' + escapeHtml(item.site_name || item.site_id || "-") + '</td>' +
            '<td>' + escapeHtml(item.status === "success" ? "成功" : "失败") + '</td>' +
            '<td>' + escapeHtml(formatAvailabilityLabel(item.availability_status)) + '</td>' +
            '<td>' + escapeHtml(String(item.matched_product_count || 0)) + '</td>' +
            '<td>' + escapeHtml(item.finished_at ? formatDateTime(item.finished_at, { withSeconds: true }) : "-") + '</td>' +
            '<td>' + escapeHtml(item.error_message || "-") + '</td>' +
        '</tr>'
    ).join("");
}

async function loadMonitorNotifications() {
    try {
        const response = await fetch(API_BASE + "/api/monitor/notifications?limit=30");
        if (!response.ok) {
            throw new Error("Failed to load monitor notifications");
        }
        const items = await response.json();
        renderMonitorNotifications(Array.isArray(items) ? items : []);
    } catch (error) {
        console.error("Failed to load monitor notifications:", error);
        elements.monitorNotificationsTableBody.innerHTML = '<tr class="loading-row"><td colspan="6">通知记录加载失败</td></tr>';
    }
}

function renderMonitorNotifications(items) {
    if (!items.length) {
        elements.monitorNotificationsTableBody.innerHTML = '<tr class="loading-row"><td colspan="6">暂无通知记录</td></tr>';
        return;
    }
    elements.monitorNotificationsTableBody.innerHTML = items.map((item) =>
        '<tr>' +
            '<td>' + escapeHtml(item.site_name || item.site_id || "-") + '</td>' +
            '<td>' + escapeHtml(item.channel || "-") + '</td>' +
            '<td>' + escapeHtml(formatNotifyTimingLabel(item.trigger_reason)) + '</td>' +
            '<td>' + escapeHtml(item.send_status === "success" ? "成功" : "失败") + '</td>' +
            '<td>' + escapeHtml(item.sent_at ? formatDateTime(item.sent_at) : "-") + '</td>' +
            '<td>' + escapeHtml(item.error_message || "-") + '</td>' +
        '</tr>'
    ).join("");
}

async function startMonitorTask(siteId = null) {
    const button = siteId ? null : elements.runAllMonitorBtn;
    if (button) {
        setButtonLoading(button, true);
    }

    try {
        const endpoint = siteId
            ? API_BASE + "/api/monitor/run/" + encodeURIComponent(siteId)
            : API_BASE + "/api/monitor/run";
        const response = await fetch(endpoint, { method: "POST" });
        const data = await safeJson(response);
        if (!response.ok) {
            showToast("error", "监控扫描启动失败", data.error || "无法启动监控扫描任务。");
            return;
        }

        activeMonitorTasks.add(data.task_id);
        updateOverview();
        showToast("info", siteId ? "单站监控已启动" : "全部监控已启动", siteId ? (siteId + " 正在后台扫描。") : "全部监控站点正在后台扫描。");
        pollMonitorTask(data.task_id, siteId);
    } catch (error) {
        console.error("Failed to start monitor task:", error);
        showToast("error", "监控扫描启动失败", "后台监控任务没有成功启动。");
    } finally {
        if (button) {
            setButtonLoading(button, false);
        }
    }
}

async function pollMonitorTask(taskId, siteId = null) {
    const maxAttempts = 180;
    let attempts = 0;

    while (attempts < maxAttempts && activeMonitorTasks.has(taskId)) {
        attempts += 1;
        try {
            const response = await fetch(API_BASE + "/api/monitor/tasks/" + encodeURIComponent(taskId));
            const data = await safeJson(response);
            if (!response.ok) {
                activeMonitorTasks.delete(taskId);
                updateOverview();
                showToast("error", "监控状态读取失败", data.error || "无法读取监控任务状态。");
                return;
            }

            if (data.status === "success") {
                activeMonitorTasks.delete(taskId);
                updateOverview();
                await loadMonitorDashboard();
                showToast("success", siteId ? "单站监控完成" : "全部监控完成", "本次完成 " + Number(data.scan_count || 0) + " 个站点扫描，触发 " + Number(data.notification_count || 0) + " 次通知。");
                return;
            }

            if (data.status === "failed") {
                activeMonitorTasks.delete(taskId);
                updateOverview();
                showToast("error", "监控扫描失败", data.message || "后台监控任务执行失败。");
                return;
            }
        } catch (error) {
            console.error("Failed to poll monitor task:", error);
        }

        await delay(2000);
    }

    activeMonitorTasks.delete(taskId);
    updateOverview();
}

function scheduleProductsQuery() {
    cancelScheduledProductsQuery();
    filterDebounceTimer = window.setTimeout(() => {
        triggerProductsQuery();
    }, 500);
}

function cancelScheduledProductsQuery() {
    if (filterDebounceTimer) {
        window.clearTimeout(filterDebounceTimer);
        filterDebounceTimer = null;
    }
}

async function triggerProductsQuery() {
    cancelScheduledProductsQuery();
    currentPage = 1;
    await loadProducts();
}

function renderTableStatus(title, copy) {
    elements.productsTableBody.innerHTML =
        '<tr class="loading-row">' +
            '<td colspan="10">' +
                '<div class="status-panel">' +
                    '<div class="empty-state-title">' + escapeHtml(title) + '</div>' +
                    '<div class="empty-state-copy">' + escapeHtml(copy) + '</div>' +
                '</div>' +
            '</td>' +
        '</tr>';
}

function renderMobileStatus(title, copy) {
    elements.productsMobileGrid.innerHTML =
        '<div class="status-panel">' +
            '<div class="empty-state-icon"><i data-lucide="table-properties"></i></div>' +
            '<div class="empty-state-title">' + escapeHtml(title) + '</div>' +
            '<div class="empty-state-copy">' + escapeHtml(copy) + '</div>' +
        '</div>';
    renderIcons();
}

function setButtonLoading(button, isLoading) {
    if (!button) {
        return;
    }
    button.disabled = isLoading;
    button.classList.toggle("is-loading", isLoading);
}

function showToast(type, title, copy) {
    const toast = document.createElement("div");
    toast.className = "toast " + type;
    toast.innerHTML =
        '<div class="toast-title">' + escapeHtml(title) + '</div>' +
        '<div class="toast-copy">' + escapeHtml(copy) + '</div>';
    elements.toastStack.appendChild(toast);
    window.setTimeout(() => toast.remove(), 3200);
}

function formatPrice(itemOrCurrency, price, billingCycle) {
    if (itemOrCurrency && typeof itemOrCurrency === "object" && !Array.isArray(itemOrCurrency)) {
        return formatProductPrice(itemOrCurrency);
    }

    const code = escapeHtml(itemOrCurrency || "USD");
    const numeric = Number(price || 0).toFixed(2);
    const cycleLabel = formatBillingCycle(billingCycle);
    return cycleLabel ? (code + " " + numeric + " / " + cycleLabel) : (code + " " + numeric);
}

function formatProductPrice(item) {
    const code = escapeHtml(item?.currency || "USD");
    const numeric = Number(item?.price || 0).toFixed(2);
    const billingCycle = item?.billing_cycle || "";

    if (item?.site_id === "rabisu") {
        if (billingCycle === "monthly") {
            return code + " " + numeric + " / 月";
        }

        const termLabel = formatPaymentTermLabel(billingCycle);
        return termLabel
            ? (code + " " + numeric + " / 月均 (" + termLabel + ")")
            : (code + " " + numeric + " / 月");
    }

    const cycleLabel = formatBillingCycle(billingCycle);
    return cycleLabel ? (code + " " + numeric + " / " + cycleLabel) : (code + " " + numeric);
}

function formatBillingCycle(billingCycle) {
    const labels = {
        daily: "天",
        weekly: "周",
        monthly: "月",
        quarterly: "季",
        semiannually: "半年",
        yearly: "年",
        annually: "年"
    };
    return labels[billingCycle] || "";
}

function formatPaymentTermLabel(billingCycle) {
    const labels = {
        monthly: "月付",
        quarterly: "季付",
        semiannually: "半年付",
        yearly: "年付",
        annually: "年付"
    };
    return labels[billingCycle] || "";
}

function formatProductAvailabilityLabel(status) {
    const labels = {
        in_stock: "有货",
        out_of_stock: "售罄",
        unknown: "未知"
    };
    return labels[status] || labels.unknown;
}

function formatDateTime(value, options = {}) {
    if (!value) {
        return "-";
    }

    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
        return escapeHtml(String(value));
    }

    return new Intl.DateTimeFormat("zh-CN", {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: options.withSeconds ? "2-digit" : undefined,
        hour12: false
    }).format(date);
}

function splitCommaValues(value) {
    return String(value || "")
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean);
}

function hasActiveFilters() {
    return Boolean(
        elements.siteFilter.value ||
        elements.nameFilter.value.trim() ||
        elements.minPrice.value ||
        elements.maxPrice.value ||
        elements.cpuFilter.value.trim() ||
        elements.ramFilter.value.trim() ||
        elements.statusFilter?.value
    );
}

async function safeJson(response) {
    try {
        return await response.json();
    } catch (error) {
        return {};
    }
}

function renderIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
        window.lucide.createIcons();
    }
}

function getHostname(url) {
    try {
        return new URL(url).hostname;
    } catch (error) {
        return "未知";
    }
}

function getSelectorCount(site) {
    if (!site || typeof site !== "object" || !site.selectors || typeof site.selectors !== "object") {
        return 0;
    }
    return Object.keys(site.selectors).length;
}

function isSiteEnabled(site) {
    return site && site.enabled !== false;
}

function getOrderedConfiguredSites(items = configuredSites) {
    const list = Array.isArray(items) ? items.slice() : [];
    const orderMap = new Map(list.map((site, index) => [site?.id || String(index), index]));
    return list.sort((left, right) => {
        const enabledDiff = Number(!isSiteEnabled(left)) - Number(!isSiteEnabled(right));
        if (enabledDiff !== 0) {
            return enabledDiff;
        }

        return (orderMap.get(left?.id) ?? 0) - (orderMap.get(right?.id) ?? 0);
    });
}

function reorderConfiguredSites(sourceId, targetId, position = "before") {
    const orderedSites = getOrderedConfiguredSites(configuredSites);
    const sourceIndex = orderedSites.findIndex((site) => site.id === sourceId);
    const targetIndex = orderedSites.findIndex((site) => site.id === targetId);
    if (sourceIndex === -1 || targetIndex === -1) {
        return null;
    }

    const sourceSite = orderedSites[sourceIndex];
    const targetSite = orderedSites[targetIndex];
    if (isSiteEnabled(sourceSite) !== isSiteEnabled(targetSite)) {
        return null;
    }

    orderedSites.splice(sourceIndex, 1);
    const nextTargetIndex = orderedSites.findIndex((site) => site.id === targetId);
    const insertIndex = position === "after" ? nextTargetIndex + 1 : nextTargetIndex;
    orderedSites.splice(insertIndex, 0, sourceSite);
    return orderedSites;
}

function resetSiteCardDragState() {
    document.querySelectorAll(".site-card[data-site-id]").forEach((card) => {
        card.setAttribute("draggable", "false");
    });
    draggedSiteId = null;
    dragOverSiteId = null;
    dragOverPosition = "before";
    dragHandleArmedSiteId = null;
}

function syncSiteCardDragState() {
    document.querySelectorAll(".site-card[data-site-id]").forEach((card) => {
        const siteId = card.dataset.siteId || "";
        card.classList.toggle("is-dragging", siteId === draggedSiteId);
        card.classList.toggle("is-drag-armed", siteId === dragHandleArmedSiteId);
        card.classList.toggle("drag-over", siteId === dragOverSiteId);
        card.classList.toggle("drag-before", siteId === dragOverSiteId && dragOverPosition === "before");
        card.classList.toggle("drag-after", siteId === dragOverSiteId && dragOverPosition === "after");
    });
}

function getSiteDragPosition(event) {
    const currentCard = event.currentTarget;
    if (!currentCard) {
        return "before";
    }

    const rect = currentCard.getBoundingClientRect();
    const midpoint = rect.top + rect.height / 2;
    return event.clientY >= midpoint ? "after" : "before";
}

async function saveConfiguredSitesOrder(siteIds) {
    const response = await fetch(API_BASE + "/api/sites/config/reorder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ site_ids: siteIds })
    });
    const data = await safeJson(response);
    if (!response.ok) {
        throw new Error(data.error || "Failed to persist site order");
    }
}

function delay(ms) {
    return new Promise((resolve) => {
        window.setTimeout(resolve, ms);
    });
}

function escapeHtml(text) {
    if (text === null || text === undefined) {
        return "";
    }
    const div = document.createElement("div");
    div.textContent = String(text);
    return div.innerHTML;
}

function escapeAttribute(text) {
    return escapeHtml(text).replace(/"/g, "&quot;");
}

function escapeJs(text) {
    return String(text).replace(/\\/g, "\\\\").replace(/'/g, "\\'");
}

