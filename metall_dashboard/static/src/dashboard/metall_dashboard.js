import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useChart } from "@web/core/utils/chart_hook";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const PALETTE = {
    wholesale: "#2563eb",
    retail: "#f59e0b",
    production: "#10b981",
    general: "#94a3b8",
};
const SERIES = ["#2563eb", "#10b981", "#f59e0b", "#8b5cf6", "#ef4444", "#06b6d4", "#84cc16", "#f97316"];

const fmtInt = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const fmt1 = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1, minimumFractionDigits: 1 });

export function money(v) {
    const a = Math.abs(v || 0);
    if (a >= 1e9) {
        return `${fmt1.format(v / 1e9)} mlrd`;
    }
    if (a >= 1e6) {
        return `${fmt1.format(v / 1e6)} mln`;
    }
    return fmtInt.format(v || 0);
}

function dateStr(d) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Bitta Chart.js grafigi: config — funksiya props orqali. */
export class MetallChart extends Component {
    static template = "metall_dashboard.Chart";
    props = useProps({
        config: t.function(),
        height: t.number().optional(),
    });
    chart = useChart(() => this.props.config());
}

export class MetallDashboard extends Component {
    static template = "metall_dashboard.Dashboard";
    static components = { MetallChart };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.money = money;
        this.fmtInt = (v) => fmtInt.format(v || 0);
        this.fmt1 = (v) => fmt1.format(v || 0);
        this.PALETTE = PALETTE;
        this.periods = [
            { key: "7", label: "7 kun" },
            { key: "30", label: "30 kun" },
            { key: "month", label: "Shu oy" },
            { key: "90", label: "90 kun" },
        ];
        this.state = proxy({ period: "30", data: null, loading: true });
        onWillStart(() => this.load());
    }

    range(key) {
        const to = new Date();
        let from;
        if (key === "month") {
            from = new Date(to.getFullYear(), to.getMonth(), 1);
        } else {
            from = new Date(to);
            from.setDate(to.getDate() - (parseInt(key) - 1));
        }
        return [dateStr(from), dateStr(to)];
    }

    async load() {
        this.state.loading = true;
        const [from, to] = this.range(this.state.period);
        this.state.data = await this.orm.call("metall.dashboard", "get_data", [from, to]);
        this.state.loading = false;
    }

    async setPeriod(key) {
        this.state.period = key;
        await this.load();
    }

    get d() {
        return this.state.data;
    }

    // ------------------------------------------------------------ navigation
    open(resModel, name, domain = [], views = [[false, "list"], [false, "form"]], context = {}) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            name,
            domain,
            views,
            context,
        });
    }

    periodDomain(field) {
        const p = this.d.period;
        return [
            [field, ">=", p.from],
            [field, "<=", `${p.to} 23:59:59`],
        ];
    }

    openSales(direction) {
        const domain = [["state", "=", "sale"], ...this.periodDomain("date_order")];
        if (direction) {
            domain.push(["metall_order_type", "=", direction]);
        }
        this.open("sale.order", "Savdo buyurtmalari", domain, [
            [false, "list"],
            [false, "pivot"],
            [false, "form"],
        ]);
    }

    openXml(xmlid) {
        this.action.doAction(xmlid);
    }

    openReceivables() {
        this.open(
            "account.move.line",
            "Debitorlik qarzlari",
            [
                ["account_type", "=", "asset_receivable"],
                ["parent_state", "=", "posted"],
                ["reconciled", "=", false],
            ],
            [
                [false, "list"],
                [false, "pivot"],
            ],
            { group_by: ["partner_id"] }
        );
    }

    openPartner(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "res.partner",
            res_id: id,
            views: [[false, "form"]],
        });
    }

    openMachine(id) {
        this.open(
            "metall.machine.event",
            "Stanok holatlari",
            [["workcenter_id", "=", id], ...this.periodDomain("date_start")],
            [
                [false, "list"],
                [false, "graph"],
                [false, "pivot"],
            ]
        );
    }

    // ------------------------------------------------------------ charts
    baseOptions(extra = {}) {
        return {
            maintainAspectRatio: false,
            responsive: true,
            animation: { duration: 400 },
            plugins: {
                legend: { position: "bottom", labels: { boxWidth: 12, usePointStyle: true } },
                tooltip: {
                    callbacks: {
                        label: (ctx) =>
                            `${ctx.dataset.label || ctx.label}: ${money(ctx.parsed.y ?? ctx.parsed)}`,
                    },
                },
            },
            ...extra,
        };
    }

    trendConfig() {
        const tr = this.d.trend;
        return {
            type: "bar",
            data: {
                labels: tr.labels,
                datasets: tr.series.map((s) => ({
                    label: s.label,
                    data: s.data,
                    backgroundColor: PALETTE[s.key],
                    borderRadius: 4,
                    maxBarThickness: 28,
                })),
            },
            options: this.baseOptions({
                scales: {
                    x: { stacked: true, grid: { display: false } },
                    y: { stacked: true, ticks: { callback: (v) => money(v) } },
                },
            }),
        };
    }

    directionConfig() {
        const dirs = this.d.directions;
        return {
            type: "doughnut",
            data: {
                labels: dirs.map((x) => x.label),
                datasets: [
                    {
                        data: dirs.map((x) => Math.round(x.revenue)),
                        backgroundColor: dirs.map((x) => PALETTE[x.key]),
                        borderWidth: 2,
                    },
                ],
            },
            options: {
                maintainAspectRatio: false,
                cutout: "68%",
                plugins: {
                    legend: { position: "bottom", labels: { boxWidth: 12, usePointStyle: true } },
                    tooltip: { callbacks: { label: (ctx) => `${ctx.label}: ${money(ctx.parsed)}` } },
                },
            },
        };
    }

    machineConfig() {
        const ms = this.d.machines;
        const mk = (label, key, color) => ({
            label,
            data: ms.map((m) => m[key]),
            backgroundColor: color,
            borderRadius: 3,
            maxBarThickness: 22,
        });
        return {
            type: "bar",
            data: {
                labels: ms.map((m) => m.name),
                datasets: [
                    mk("Ish", "work", "#10b981"),
                    mk("Salt yurish", "idle", "#f59e0b"),
                    mk("To'xtab turish", "down", "#ef4444"),
                ],
            },
            options: {
                indexAxis: "y",
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: "bottom", labels: { boxWidth: 12, usePointStyle: true } },
                    tooltip: {
                        callbacks: { label: (ctx) => `${ctx.dataset.label}: ${fmt1.format(ctx.parsed.x)} soat` },
                    },
                },
                scales: {
                    x: { stacked: true, title: { display: true, text: "soat" } },
                    y: { stacked: true, grid: { display: false } },
                },
            },
        };
    }

    stockConfig() {
        const rows = this.d.stock.filter((r) => r.value > 0);
        return {
            type: "bar",
            data: {
                labels: rows.map((r) => r.label),
                datasets: [
                    {
                        label: "Qiymati",
                        data: rows.map((r) => Math.round(r.value)),
                        backgroundColor: rows.map((_r, i) => SERIES[i % SERIES.length]),
                        borderRadius: 4,
                    },
                ],
            },
            options: {
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const r = rows[ctx.dataIndex];
                                return `${money(r.value)} · ${fmt1.format(r.kg / 1000)} t`;
                            },
                        },
                    },
                },
                scales: {
                    x: { grid: { display: false } },
                    y: { ticks: { callback: (v) => money(v) } },
                },
            },
        };
    }

    expenseConfig() {
        const ex = this.d.expenses;
        return {
            type: "bar",
            data: {
                labels: ex.directions,
                datasets: ex.categories.map((c, i) => ({
                    label: c.label,
                    data: c.data,
                    backgroundColor: SERIES[i % SERIES.length],
                    borderRadius: 3,
                    maxBarThickness: 46,
                })),
            },
            options: this.baseOptions({
                scales: {
                    x: { stacked: true, grid: { display: false } },
                    y: { stacked: true, ticks: { callback: (v) => money(v) } },
                },
            }),
        };
    }

    get trendConf() {
        return () => this.trendConfig();
    }
    get directionConf() {
        return () => this.directionConfig();
    }
    get machineConf() {
        return () => this.machineConfig();
    }
    get stockConf() {
        return () => this.stockConfig();
    }
    get expenseConf() {
        return () => this.expenseConfig();
    }

    utilClass(u) {
        if (u >= 70) {
            return "text-success";
        }
        if (u >= 45) {
            return "text-warning";
        }
        return "text-danger";
    }

    stateBadge(state) {
        return (
            {
                work: ["Ishlamoqda", "o_md_badge_work"],
                idle: ["Salt yurish", "o_md_badge_idle"],
                down: ["To'xtagan", "o_md_badge_down"],
                off: ["O'chiq", "o_md_badge_off"],
            }[state] || ["—", "o_md_badge_off"]
        );
    }
}

registry.category("actions").add("metall_dashboard", MetallDashboard);
