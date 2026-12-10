"""Generate README.md and docs/charts/*.svg from results/. Edit docs/README.template.md, never README.md."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

ORDER = ["always_physics", "ship_on_average", "platform_no_fallback", "platform_no_slices", "platform_no_decision_check", "platform"]
SHORT = {
    "always_physics": "Engineers, every room",
    "ship_on_average": "Ship on the average",
    "platform_no_fallback": "Platform, no fallback",
    "platform_no_slices": "Platform, average gate",
    "platform_no_decision_check": "Platform, no decision check",
    "platform": "Platform",
}
LEAD = "platform"
INK, MUTED, HI, BASE = "#17201d", "#5f6b66", "#2b6a4f", "#c9d1cd"


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def bars(rows, title: str, fmt, w=720, x0=220, log=False) -> str:
    import math

    h = 46 + 30 * len(rows)
    val = (lambda v: math.log10(1 + v)) if log else (lambda v: v)
    maxv = max(val(abs(v)) for _, v, _ in rows) * 1.15 or 1
    body = f'<text x="16" y="26" font-size="15" font-weight="600" fill="{INK}">{_esc(title)}</text>'
    for k, (label, v, hi) in enumerate(rows):
        y = 44 + 30 * k
        bw = (w - x0 - 110) * max(val(v), 0) / maxv
        body += f'<text x="{x0 - 10}" y="{y + 15}" font-size="13" text-anchor="end" fill="{INK if hi else MUTED}" font-weight="{600 if hi else 400}">{_esc(label)}</text>'
        body += f'<rect x="{x0}" y="{y + 3}" width="{max(bw, 1):.1f}" height="18" rx="3" fill="{HI if hi else BASE}"/>'
        body += f'<text x="{x0 + bw + 8:.1f}" y="{y + 16}" font-size="13" fill="{INK}">{fmt(v)}</text>'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{_esc(title)}" '
        f'font-family="Inter, Helvetica, Arial, sans-serif"><rect width="{w}" height="{h}" fill="#ffffff"/>{body}</svg>\n'
    )


def eur(v: float) -> str:
    s = "−" if v < 0 else ""
    a = abs(v)
    return s + (f"€{a / 1e6:,.2f}m" if a >= 1e6 else f"€{a / 1000:,.0f}k")


def render(root: Path) -> None:
    res = root / "results"
    split = "heldout" if (res / "heldout.json").exists() else "dev"
    r = json.loads((res / f"{split}.json").read_text())
    cl = json.loads((res / f"claims-{split}.json").read_text()) if (res / f"claims-{split}.json").exists() else None
    platform = yaml.safe_load((root / "configs/platform.yml").read_text())
    world = yaml.safe_load((root / "configs/world.yml").read_text())
    D, C, X = r["designs"], r["compare"], r["derived"]
    L, P, A = D[LEAD], D["always_physics"], D["ship_on_average"]
    charts = root / "docs/charts"
    charts.mkdir(parents=True, exist_ok=True)
    (charts / "undersized.svg").write_text(bars([(SHORT[k], D[k]["undersized_per_year"], k == LEAD) for k in ORDER], "Undersized plants a year (heating or cooling)", lambda v: f"{v:.1f}", log=True))
    (charts / "hours.svg").write_text(bars([(SHORT[k], D[k]["engineer_hours"], k == LEAD) for k in ORDER], "Engineering hours a year on load calculations", lambda v: f"{v:,.0f} h"))
    (charts / "cost.svg").write_text(bars([(SHORT[k], D[k]["cost_eur"], k == LEAD) for k in ORDER], "Cost a year: hours, redesigns, oversized plant, platform", eur, log=True))

    def row(k: str) -> str:
        x = D[k]
        name = f"**{platform['designs'][k]['label']}**" if k == LEAD else platform["designs"][k]["label"]
        return (
            f"| {name} | {x['undersized_per_year']:.1f} | {x['oversize_kw']:,.0f} | {x['tco2']:,.0f} | {x['engineer_hours']:,.0f} | "
            f"{100 * x['surrogate_share']:.0f}% | {x['promotions']:.1f} | {x['regressions']:.1f} | {x['blocked_by_gate']:.1f} | {x['blocked_by_shadow']:.1f} | {eur(x['cost_eur'])} |"
        )

    cmp_rows = "\n".join(
        f"| {platform['designs'][k]['label']} | {eur(C[f'{LEAD}_vs_{k}']['cost_gain_eur'])} | {C[f'{LEAD}_vs_{k}']['years_cheaper']} of {r['years']} | "
        f"{C[f'{LEAD}_vs_{k}']['years_fewer_undersized']} of {r['years']} |"
        for k in ORDER
        if k != LEAD
    )
    vals = {
        "split": "held-out" if split == "heldout" else "dev",
        "seed": r["seed"],
        "years": r["years"],
        "projects": f"{r['projects']:.0f}",
        "rooms": f"{r['rooms']:,.0f}",
        "table": "\n".join(row(k) for k in ORDER),
        "cmp_table": cmp_rows,
        "claims": "\n".join(f"- {'✅' if x['holds'] else '❌'} **{x['id']}**: {x['text']}" for x in cl["claims"]) if cl else "Not evaluated yet.",
        "held": f"{cl['held']} of {cl['total']}" if cl else "–",
        "designs": "\n".join(f"- **{platform['designs'][k]['label']}**: {platform['designs'][k]['note']}" for k in ORDER),
        "u_l": f"{L['undersized_per_year']:.1f}",
        "u_a": f"{A['undersized_per_year']:.1f}",
        "u_p": f"{P['undersized_per_year']:.1f}",
        "u_nf": f"{D['platform_no_fallback']['undersized_per_year']:.1f}",
        "u_ndc": f"{D['platform_no_decision_check']['undersized_per_year']:.1f}",
        "c_l": eur(L["cost_eur"]),
        "c_a": eur(A["cost_eur"]),
        "c_p": eur(P["cost_eur"]),
        "gain_a": eur(C[f"{LEAD}_vs_ship_on_average"]["cost_gain_eur"]),
        "h_saved": f"{100 * X['hours_saved_share']:.0f}%",
        "h_saved_abs": f"{X['hours_saved']:,.0f}",
        "vs_phys": eur(X["cost_vs_physics_eur"]),
        "break_even": f"{X['break_even_hours_per_room']:.2f}" if X["break_even_hours_per_room"] else "–",
        "reg_l": f"{L['regressions']:.1f}",
        "reg_ns": f"{D['platform_no_slices']['regressions']:.1f}",
        "surr": f"{100 * L['surrogate_share']:.0f}%",
        "hours_room": platform["costs"]["physics_hours_per_room"],
        "seconds": r["seconds"],
        "markets": ", ".join(world["climates"]),
    }
    text = (root / "docs/README.template.md").read_text()
    for k, v in vals.items():
        text = text.replace("{{" + k + "}}", str(v))
    (root / "README.md").write_text(text)
