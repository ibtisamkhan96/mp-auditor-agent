"""Claude tool schemas plus the stateful dispatcher wrapping the deterministic audit engine."""

from .audit import AuditEngine
from .knowledge import reference_gap

TOOLS = [
    {
        "name": "run_audit",
        "description": ("Run the full deterministic audit on one chemical formula against the "
                        "Materials Project data. Returns the stable entry's properties plus every "
                        "finding (severity HIGH, MEDIUM, or INFO) from the six checks: polymorph "
                        "ambiguity, band gap sanity against experimental references, stability and "
                        "hull position, synthesis and experimental evidence, field completeness, "
                        "and value plausibility. Call this once per material being audited."),
        "input_schema": {
            "type": "object",
            "properties": {"formula": {"type": "string",
                                       "description": "Chemical formula, e.g. Fe2O3 or TiO2"}},
            "required": ["formula"],
        },
    },
    {
        "name": "get_polymorph_table",
        "description": ("List every Materials Project entry sharing a formula: material_id, band "
                        "gap, density, energy above hull, stability and theoretical flags. Use "
                        "this when you need entry-level detail beyond the audit summary, for "
                        "example to name which specific polymorph a user should cite."),
        "input_schema": {
            "type": "object",
            "properties": {"formula": {"type": "string", "description": "Chemical formula"}},
            "required": ["formula"],
        },
    },
    {
        "name": "lookup_reference_gap",
        "description": ("Look up the approximate experimental band gap for a formula from the "
                        "auditor's reference list of well-characterised materials. Returns the "
                        "value in eV, or reports that the formula is not in the list."),
        "input_schema": {
            "type": "object",
            "properties": {"formula": {"type": "string", "description": "Chemical formula"}},
            "required": ["formula"],
        },
    },
]


class ToolBox:
    """Holds one AuditEngine (and its per-run data cache) across tool calls in one run."""

    def __init__(self, on_event=None, mp_api_key=None):
        self.engine = AuditEngine(api_key=mp_api_key)
        self.on_event = on_event or (lambda *_: None)

    def run(self, name, args):
        if name == "run_audit":
            return self._run_audit(args.get("formula", ""))
        if name == "get_polymorph_table":
            return self._polymorph_table(args.get("formula", ""))
        if name == "lookup_reference_gap":
            return self._reference_gap(args.get("formula", ""))
        return f"Unknown tool: {name}"

    def _run_audit(self, formula):
        try:
            result = self.engine.audit(formula)
        except Exception as e:
            return f"run_audit failed: {e}"
        if result.get("error"):
            self.on_event("run_audit", f"{formula}: {result['error']}")
            return f"Audit could not run: {result['error']}"
        c = result["counts"]
        self.on_event("run_audit", f"{formula}: {c['HIGH']} high, {c['MEDIUM']} medium, "
                                   f"{c['INFO']} info findings")
        return self.engine.format_text(result)

    def _polymorph_table(self, formula):
        try:
            blob = self.engine.data.load(formula)
        except Exception as e:
            return f"get_polymorph_table failed: {e}"
        if blob.get("error"):
            return blob["error"]
        rows = ["material_id | band_gap_eV | density | e_above_hull | stable | theoretical"]
        for e in blob.get("summary", []):
            def n(x, nd=2):
                return "n/a" if x is None else f"{x:.{nd}f}"
            rows.append(f"{e.get('material_id')} | {n(e.get('band_gap'))} | "
                        f"{n(e.get('density'))} | {n(e.get('energy_above_hull'), 3)} | "
                        f"{e.get('is_stable')} | {e.get('theoretical')}")
        self.on_event("get_polymorph_table", f"{formula}: {len(rows) - 1} entries")
        return "\n".join(rows)

    def _reference_gap(self, formula):
        ref = reference_gap(formula)
        if ref:
            canonical, gap = ref
            self.on_event("lookup_reference_gap", f"{canonical}: ~{gap} eV")
            return (f"Approximate experimental band gap for {canonical}: {gap} eV "
                    "(room temperature, standard reference value, indicative only).")
        self.on_event("lookup_reference_gap", f"{formula}: not in reference list")
        return (f"{formula} is not in the auditor's experimental reference list. State clearly "
                "that no experimental reference was available for comparison.")
