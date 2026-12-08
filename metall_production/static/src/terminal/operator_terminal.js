import { Component, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const STATE_META = {
    work: { label: "Buyurtma bo'yicha ish", icon: "fa-play-circle", cls: "o_mt_work" },
    idle: { label: "Salt yurish", icon: "fa-pause-circle", cls: "o_mt_idle" },
    down: { label: "To'xtab turish", icon: "fa-stop-circle", cls: "o_mt_down" },
    off: { label: "O'chiq", icon: "fa-power-off", cls: "o_mt_off" },
};

function parseUtc(str) {
    if (!str) {
        return null;
    }
    return new Date(str.replace(" ", "T") + "Z");
}

function fmtDuration(ms) {
    if (ms < 0 || !Number.isFinite(ms)) {
        return "—";
    }
    const total = Math.floor(ms / 1000);
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function fmtHours(h) {
    const mins = Math.round((h || 0) * 60);
    return `${Math.floor(mins / 60)} s ${String(mins % 60).padStart(2, "0")} d`;
}

export class MetallOperatorTerminal extends Component {
    static template = "metall_production.OperatorTerminal";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.STATE_META = STATE_META;
        this.state = proxy({
            machines: [],
            machineId: null,
            data: null,
            now: Date.now(),
            dialog: null, // 'down' | 'waste'
            waste: { entry_type: "waste", qty_kg: "", defect_qty: "", reason_id: null, workorder_id: null },
            busy: false,
        });
        onWillStart(() => this.loadMachines());
        this.clock = setInterval(() => {
            this.state.now = Date.now();
        }, 1000);
        this.poll = setInterval(() => this.refresh(), 30000);
        onWillUnmount(() => {
            clearInterval(this.clock);
            clearInterval(this.poll);
        });
    }

    // ---------------------------------------------------------------- data
    async loadMachines() {
        this.state.machines = await this.orm.call("mrp.workcenter", "metall_terminal_machines", []);
    }

    async openMachine(id) {
        this.state.machineId = id;
        this.state.data = await this.orm.call("mrp.workcenter", "metall_terminal_data", [[id]]);
    }

    async refresh() {
        if (this.state.machineId) {
            this.state.data = await this.orm.call("mrp.workcenter", "metall_terminal_data", [[this.state.machineId]]);
        } else {
            await this.loadMachines();
        }
    }

    async back() {
        this.state.machineId = null;
        this.state.data = null;
        this.state.dialog = null;
        await this.loadMachines();
    }

    exit() {
        this.action.doAction("metall_production.action_metall_machines");
    }

    async doAction(action, params = {}) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            this.state.data = await this.orm.call("mrp.workcenter", "metall_terminal_action", [
                [this.state.machineId],
                action,
                params,
            ]);
            this.state.dialog = null;
            const msgs = {
                start: "Ish boshlandi",
                pause: "Pauza — salt yurish",
                finish: "Bosqich yakunlandi",
                idle: "Salt yurish qayd etildi",
                down: "To'xtab turish qayd etildi",
                off: "Stanok o'chirildi",
                waste: "Chiqindi / brak qayd etildi",
            };
            this.notification.add(msgs[action] || "Bajarildi", { type: "success" });
        } finally {
            this.state.busy = false;
        }
    }

    // ---------------------------------------------------------------- helpers
    meta(state) {
        return STATE_META[state] || STATE_META.off;
    }

    elapsed(since) {
        const d = parseUtc(since);
        return d ? fmtDuration(this.state.now - d.getTime()) : "—";
    }

    hours(h) {
        return fmtHours(h);
    }

    get clockText() {
        return new Date(this.state.now).toLocaleTimeString("uz-UZ", { hour: "2-digit", minute: "2-digit" });
    }

    get todayTotal() {
        const t = this.state.data?.today || {};
        return (t.work || 0) + (t.idle || 0) + (t.down || 0);
    }

    pct(key) {
        const total = this.todayTotal;
        const t = this.state.data?.today || {};
        return total ? Math.round(((t[key] || 0) / total) * 100) : 0;
    }

    get currentWo() {
        const data = this.state.data;
        if (!data) {
            return null;
        }
        return data.workorders.find((w) => w.is_running) || null;
    }

    openWaste(wo) {
        this.state.waste = {
            entry_type: "waste",
            qty_kg: "",
            defect_qty: "",
            reason_id: null,
            workorder_id: wo ? wo.id : this.currentWo?.id || null,
        };
        this.state.dialog = "waste";
    }

    setWaste(field, ev) {
        this.state.waste[field] = ev.target.value;
    }

    submitWaste() {
        const w = this.state.waste;
        if (!parseFloat(w.qty_kg) && !parseFloat(w.defect_qty)) {
            this.notification.add("Og'irlik yoki brak sonini kiriting", { type: "warning" });
            return;
        }
        this.doAction("waste", {
            workorder_id: w.workorder_id,
            entry_type: w.entry_type,
            qty_kg: parseFloat(w.qty_kg) || 0,
            defect_qty: parseFloat(w.defect_qty) || 0,
            reason_id: w.reason_id ? parseInt(w.reason_id) : false,
        });
    }
}

registry.category("actions").add("metall_operator_terminal", MetallOperatorTerminal);
