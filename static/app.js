document.addEventListener("DOMContentLoaded", init);

const dbSelector = document.getElementById("db-selector");
const mainApp = document.getElementById("main-app");

// Tabulator instance and client-side filter state
var table = null;
var allItems = [];
var activeTags = new Set();

function showView(view) {
    dbSelector.style.display = view === "selector" ? "" : "none";
    mainApp.style.display = view === "main" ? "" : "none";
}

async function api(method, url, body) {
    var opts = { method: method, headers: {} };
    if (body !== undefined) {
        opts.headers["Content-Type"] = "application/json";
        opts.body = JSON.stringify(body);
    }
    var res = await fetch(url, opts);
    var data = await res.json();
    if (!res.ok) {
        var err = new Error(data.error || "Request failed");
        err.status = res.status;
        throw err;
    }
    return data;
}

// --- Tabulator setup ---

function initTable() {
    if (table) {
        table.destroy();
    }

    table = new Tabulator("#items-table", {
        data: [],
        layout: "fitColumns",
        reactiveData: false,
        placeholder: "No subscriptions yet.",
        columns: [
            {
                title: "Name",
                field: "name",
                sorter: "string",
                editor: "input",
                headerSortTristate: true,
            },
            {
                title: "Price (\u20AC)",
                field: "price",
                sorter: "number",
                editor: "number",
                editorParams: { min: 0.01, step: 0.01 },
                formatter: function (cell) {
                    return parseFloat(cell.getValue()).toFixed(2) + " \u20AC";
                },
                headerSortTristate: true,
                width: 120,
            },
            {
                title: "Payments/Year",
                field: "payments_per_year",
                sorter: "number",
                editor: "number",
                editorParams: { min: 1, step: 1 },
                headerSortTristate: true,
                width: 140,
            },
            {
                title: "Annual Cost (\u20AC)",
                field: "annual_cost",
                sorter: "number",
                formatter: function (cell) {
                    return parseFloat(cell.getValue()).toFixed(2) + " \u20AC";
                },
                headerSortTristate: true,
                width: 140,
            },
            {
                title: "Tags",
                field: "tags",
                sorter: function (a, b) {
                    return a.join(", ").localeCompare(b.join(", "));
                },
                formatter: function (cell) {
                    var tags = cell.getValue();
                    if (!tags || tags.length === 0) return "";
                    return tags
                        .map(function (t) {
                            return '<span class="tag">' + escapeHtml(t) + "</span>";
                        })
                        .join(" ");
                },
                editor: function (cell, onRendered, success, cancel) {
                    var tags = cell.getValue() || [];
                    var input = document.createElement("input");
                    input.type = "text";
                    input.value = tags.join(", ");
                    input.style.width = "100%";
                    input.style.padding = "0.3rem 0.5rem";
                    input.style.border = "1px solid #ccc";
                    input.style.borderRadius = "3px";
                    input.style.fontSize = "0.9rem";

                    onRendered(function () {
                        input.focus();
                        input.select();
                    });

                    input.addEventListener("blur", function () {
                        success(input.value);
                    });
                    input.addEventListener("keydown", function (e) {
                        if (e.key === "Enter") {
                            success(input.value);
                        }
                        if (e.key === "Escape") {
                            cancel();
                        }
                    });

                    return input;
                },
                headerSortTristate: true,
            },
            {
                title: "Actions",
                field: "id",
                headerSort: false,
                width: 90,
                hozAlign: "center",
                formatter: function () {
                    return '<button class="btn-delete-row">Delete</button>';
                },
                cellClick: function (e, cell) {
                    if (e.target.classList.contains("btn-delete-row")) {
                        deleteItem(cell.getValue());
                    }
                },
            },
        ],
        cellEdited: function (cell) {
            onCellEdited(cell);
        },
        dataFiltered: function (filters, rows) {
            updateTotals(rows);
        },
        dataLoaded: function () {
            // Update totals after initial data load
            if (table) {
                updateTotalsFromTable();
            }
        },
    });
}

async function onCellEdited(cell) {
    var row = cell.getRow();
    var data = row.getData();
    var field = cell.getField();
    var value = cell.getValue();

    // For tags, the editor returns a comma-separated string; send as-is to API
    var tagsValue;
    if (field === "tags") {
        // value is the raw string from the editor
        tagsValue = typeof value === "string" ? value : (value || []).join(", ");
    } else {
        tagsValue = (data.tags || []).join(", ");
    }

    var payload = {
        name: field === "name" ? value : data.name,
        price: field === "price" ? parseFloat(value) : data.price,
        payments_per_year:
            field === "payments_per_year" ? parseInt(value, 10) : data.payments_per_year,
        tags: tagsValue,
    };

    try {
        var result = await api("PUT", "/api/items/" + data.id, payload);
        row.update(result);
        // Re-store in allItems
        for (var i = 0; i < allItems.length; i++) {
            if (allItems[i].id === result.id) {
                allItems[i] = result;
                break;
            }
        }
        updateTotalsFromTable();
        refreshTags();
    } catch (err) {
        alert(err.message);
        // Revert: reload data
        await refreshItems();
    }
}

// --- Tag filtering ---

function toggleTagFilter(tag) {
    if (activeTags.has(tag)) {
        activeTags.delete(tag);
    } else {
        activeTags.add(tag);
    }
    renderTagBadges();
    applyTagFilter();
}

function clearTagFilters() {
    activeTags.clear();
    renderTagBadges();
    applyTagFilter();
}

function applyTagFilter() {
    if (!table) return;

    if (activeTags.size === 0) {
        table.clearFilter();
    } else {
        table.setFilter(function (data) {
            var itemTags = data.tags || [];
            for (var i = 0; i < itemTags.length; i++) {
                if (activeTags.has(itemTags[i])) {
                    return true;
                }
            }
            return false;
        });
    }
    updateTotalsFromTable();
}

function renderTagBadges() {
    var container = document.getElementById("tag-filter-badges");
    if (!container) return;
    var badges = container.querySelectorAll(".tag-filter-btn");
    badges.forEach(function (badge) {
        if (activeTags.has(badge.dataset.tag)) {
            badge.classList.add("active");
        } else {
            badge.classList.remove("active");
        }
    });
}

// --- Totals ---

function updateTotals(rows) {
    var total = 0;
    rows.forEach(function (row) {
        var data = typeof row.getData === "function" ? row.getData() : row;
        total += data.annual_cost || 0;
    });
    document.getElementById("total-annual-cost").textContent = total.toFixed(2);
    document.getElementById("total-monthly-cost").textContent = (total / 12).toFixed(2);
}

function updateTotalsFromTable() {
    if (!table) return;
    var rows = table.getRows("active");
    updateTotals(rows);
}

// --- Data refresh ---

async function refreshItems() {
    try {
        var data = await api("GET", "/api/items");
        allItems = data.items;
        table.setData(allItems);
        applyTagFilter();
    } catch {
        allItems = [];
        if (table) table.clearData();
    }
}

async function refreshTags() {
    try {
        var data = await api("GET", "/api/tags");
        var container = document.getElementById("tag-filter-badges");
        container.innerHTML = "";
        data.tags.forEach(function (tag) {
            var badge = document.createElement("span");
            badge.className = "tag-filter-btn";
            badge.textContent = tag;
            badge.dataset.tag = tag;
            if (activeTags.has(tag)) {
                badge.classList.add("active");
            }
            badge.addEventListener("click", function () {
                toggleTagFilter(tag);
            });
            container.appendChild(badge);
        });
        // Remove active tags that no longer exist
        var validTags = new Set(data.tags);
        var changed = false;
        activeTags.forEach(function (t) {
            if (!validTags.has(t)) {
                activeTags.delete(t);
                changed = true;
            }
        });
        if (changed) {
            applyTagFilter();
        }
    } catch {
        // ignore
    }
}

async function refreshAll() {
    await Promise.all([refreshTags(), refreshItems()]);
}

// --- Init ---

async function init() {
    try {
        var current = await api("GET", "/api/databases/current");
        if (current.path) {
            showMainApp(current);
        } else {
            showSelector();
        }
    } catch {
        showSelector();
    }

    // Event listeners
    document.getElementById("btn-create-db").addEventListener("click", onCreateDb);
    document.getElementById("btn-open-path").addEventListener("click", onOpenPath);
    document.getElementById("btn-switch-db").addEventListener("click", onSwitchDb);
    document.getElementById("add-form").addEventListener("submit", onAddItem);
    document.getElementById("btn-clear-tags").addEventListener("click", clearTagFilters);

    document.getElementById("new-db-name").addEventListener("keydown", function (e) {
        if (e.key === "Enter") onCreateDb();
    });
    document.getElementById("open-db-path").addEventListener("keydown", function (e) {
        if (e.key === "Enter") onOpenPath();
    });
}

// --- Database Selector ---

async function showSelector() {
    showView("selector");
    clearErrors();
    try {
        var data = await api("GET", "/api/databases");
        document.getElementById("default-dir").textContent = data.default_dir;
        var list = document.getElementById("db-list");
        var empty = document.getElementById("db-list-empty");
        list.innerHTML = "";
        if (data.databases.length === 0) {
            empty.style.display = "";
        } else {
            empty.style.display = "none";
            data.databases.forEach(function (name) {
                var item = document.createElement("a");
                item.className = "db-item";
                item.textContent = name;
                item.href = "#";
                item.addEventListener("click", function (e) {
                    e.preventDefault();
                    openDatabase(name);
                });
                list.appendChild(item);
            });
        }
    } catch (err) {
        document.getElementById("db-list").innerHTML =
            '<p class="error">Failed to load databases.</p>';
    }
}

async function openDatabase(pathOrName) {
    clearErrors();
    try {
        var data = await api("POST", "/api/databases/open", { path: pathOrName });
        showMainApp(data);
    } catch (err) {
        document.getElementById("open-path-error").textContent = err.message;
    }
}

async function onCreateDb() {
    clearErrors();
    var nameInput = document.getElementById("new-db-name");
    var name = nameInput.value.trim();
    if (!name) {
        document.getElementById("create-db-error").textContent = "Enter a database name.";
        return;
    }
    try {
        var data = await api("POST", "/api/databases", { name: name });
        nameInput.value = "";
        await openDatabase(data.path);
    } catch (err) {
        document.getElementById("create-db-error").textContent = err.message;
    }
}

async function onOpenPath() {
    clearErrors();
    var pathInput = document.getElementById("open-db-path");
    var path = pathInput.value.trim();
    if (!path) {
        document.getElementById("open-path-error").textContent = "Enter a file path.";
        return;
    }
    try {
        await openDatabase(path);
        pathInput.value = "";
    } catch (err) {
        document.getElementById("open-path-error").textContent = err.message;
    }
}

// --- Main App ---

async function showMainApp(dbInfo) {
    showView("main");
    document.getElementById("active-db-info").textContent = dbInfo.path || dbInfo.name;
    document.getElementById("add-form-error").textContent = "";
    document.getElementById("add-form").reset();
    activeTags.clear();
    initTable();
    await refreshAll();
}

async function onAddItem(e) {
    e.preventDefault();
    var errEl = document.getElementById("add-form-error");
    errEl.textContent = "";

    var name = document.getElementById("add-name").value;
    var price = parseFloat(document.getElementById("add-price").value);
    var payments = parseInt(document.getElementById("add-payments").value, 10);
    var tags = document.getElementById("add-tags").value;

    try {
        var result = await api("POST", "/api/items", {
            name: name,
            price: price,
            payments_per_year: payments,
            tags: tags,
        });
        document.getElementById("add-form").reset();
        allItems.push(result);
        table.addRow(result);
        applyTagFilter();
        refreshTags();
    } catch (err) {
        errEl.textContent = err.message;
    }
}

async function deleteItem(id) {
    try {
        await api("DELETE", "/api/items/" + id);
        allItems = allItems.filter(function (item) {
            return item.id !== id;
        });
        table.deleteRow(id);
        updateTotalsFromTable();
        refreshTags();
    } catch (err) {
        alert(err.message);
    }
}

async function onSwitchDb() {
    try {
        await api("POST", "/api/databases/close");
    } catch {
        // ignore
    }
    if (table) {
        table.destroy();
        table = null;
    }
    allItems = [];
    activeTags.clear();
    showSelector();
}

// --- Helpers ---

function clearErrors() {
    document.querySelectorAll(".error").forEach(function (el) {
        el.textContent = "";
    });
}

function escapeHtml(str) {
    var div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}
