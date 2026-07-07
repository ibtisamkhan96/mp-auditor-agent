"""The deterministic audit engine. No LLM, no key, fully checkable.

Given one formula's Materials Project records (from mp_client.MPData), it runs six checks and
returns structured findings. Each finding has a severity:

  HIGH     using this value as-is would likely mislead you
  MEDIUM   worth verifying before you rely on it
  INFO     context you should know, not a defect

The engine never edits or hides a value. It flags and explains, a person decides.
"""

from .knowledge import (KNOWN_EXPERIMENTAL_GAPS, LIMITS, HULL_UNLIKELY, HULL_METASTABLE_OK,
                        reference_gap)
from .mp_client import MPData


def _vrh(x):
    if isinstance(x, dict):
        return x.get("vrh")
    return x


def _fmt(x, nd=2):
    return "n/a" if x is None else f"{x:.{nd}f}"


class AuditEngine:
    def __init__(self, api_key=None):
        self.data = MPData(api_key=api_key)

    # ------------------------------------------------------------------ checks

    def _check_polymorphs(self, entries):
        findings = []
        stable = [e for e in entries if e.get("is_stable")]
        gaps = [e.get("band_gap") for e in entries if e.get("band_gap") is not None]
        dens = [e.get("density") for e in entries if e.get("density") is not None]
        findings.append({"severity": "INFO", "code": "polymorph_count",
            "message": f"{len(entries)} entries share this formula "
                       f"({len(stable)} flagged stable). A property quoted without a "
                       "material_id is ambiguous for this composition."})
        if gaps and max(gaps) - min(gaps) > 1.0:
            findings.append({"severity": "MEDIUM", "code": "polymorph_gap_spread",
                "message": f"Band gap varies from {min(gaps):.2f} to {max(gaps):.2f} eV across "
                           "polymorphs. Quoting 'the band gap' of this formula without naming "
                           "the polymorph can be off by more than 1 eV."})
        if dens and min(dens) > 0 and (max(dens) - min(dens)) / min(dens) > 0.25:
            findings.append({"severity": "MEDIUM", "code": "polymorph_density_spread",
                "message": f"Density varies from {min(dens):.2f} to {max(dens):.2f} g/cm3 "
                           "across polymorphs, a spread above 25 percent."})
        if not stable:
            findings.append({"severity": "MEDIUM", "code": "no_stable_entry",
                "message": "No entry among the fetched polymorphs is flagged is_stable. Either "
                           "the ground state sits outside the fetched set or every entry is "
                           "above the hull. Do not treat the lowest fetched entry as the "
                           "ground state without checking."})
        return findings

    def _check_band_gap(self, formula, stable_entry):
        findings = []
        ref = reference_gap(formula)
        if stable_entry is None:
            return findings
        gap = stable_entry.get("band_gap")
        mid = stable_entry.get("material_id")
        if gap is None:
            findings.append({"severity": "MEDIUM", "code": "gap_missing",
                "message": f"The stable entry {mid} reports no band gap value at all."})
            return findings
        if ref:
            canonical, exp_gap = ref
            if gap < 0.1 and exp_gap > 1.0:
                findings.append({"severity": "HIGH", "code": "gap_artifact",
                    "message": f"The stable entry {mid} reports a band gap of {gap:.2f} eV, but "
                               f"{canonical} is an experimentally known semiconductor or "
                               f"insulator with a gap near {exp_gap:.1f} eV. This is almost "
                               "certainly a DFT artifact (correlated oxides are a known failure "
                               "mode). Do not use the computed gap; use an experimental value."})
            elif exp_gap > 0 and gap < 0.75 * exp_gap:
                findings.append({"severity": "MEDIUM", "code": "gap_underestimated",
                    "message": f"The stable entry {mid} reports {gap:.2f} eV against an "
                               f"experimental value near {exp_gap:.1f} eV for {canonical}. "
                               "Standard DFT (PBE) underestimates gaps by 30 to 50 percent, "
                               "so this is expected behaviour, not an error, but quote the "
                               "experimental value for real design work."})
            else:
                findings.append({"severity": "INFO", "code": "gap_plausible",
                    "message": f"The stable entry's gap ({gap:.2f} eV) is broadly consistent "
                               f"with the experimental reference ({exp_gap:.1f} eV for "
                               f"{canonical}), within normal DFT error."})
        else:
            findings.append({"severity": "INFO", "code": "gap_unreferenced",
                "message": f"No experimental reference gap in the audit's knowledge list for "
                           f"{formula}. The computed value ({gap:.2f} eV) carries the usual "
                           "DFT caveat: PBE underestimates gaps, and reports some "
                           "semiconductors as metals."})
        return findings

    def _check_stability(self, entries):
        findings = []
        unlikely = [e for e in entries if (e.get("energy_above_hull") or 0) > HULL_UNLIKELY]
        theoretical = [e for e in entries if e.get("theoretical")]
        if unlikely:
            worst = max(unlikely, key=lambda e: e.get("energy_above_hull") or 0)
            findings.append({"severity": "MEDIUM", "code": "high_hull_entries",
                "message": f"{len(unlikely)} of {len(entries)} entries sit more than "
                           f"{HULL_UNLIKELY:.2f} eV/atom above the hull (worst: "
                           f"{worst.get('material_id')} at "
                           f"{_fmt(worst.get('energy_above_hull'))} eV/atom). These are "
                           "computed structures that are very unlikely to be synthesizable. "
                           "Citing their properties as if they belong to a real material "
                           "is the classic predicted-versus-made trap."})
        if theoretical:
            findings.append({"severity": "INFO", "code": "theoretical_entries",
                "message": f"{len(theoretical)} of {len(entries)} entries are flagged "
                           "'theoretical', meaning they have no matched experimental "
                           "structure in external databases."})
        return findings

    def _check_evidence(self, blob, entries):
        findings = []
        recipes = blob.get("synthesis") or []
        prov = blob.get("provenance") or {}
        n_refs = sum(v.get("n_references") or 0 for v in prov.values())
        experimental_stable = [mid for mid, v in prov.items() if v.get("theoretical") is False]

        if recipes:
            types = sorted({r.get("synthesis_type") for r in recipes if r.get("synthesis_type")})
            dois = [r.get("doi") for r in recipes if r.get("doi")][:3]
            findings.append({"severity": "INFO", "code": "synthesis_found",
                "message": f"{len(recipes)} text-mined synthesis recipes exist for this target "
                           f"(types: {', '.join(types) or 'unspecified'}). Example DOIs: "
                           f"{'; '.join(dois) if dois else 'none listed'}. This material has "
                           "been made."})
        elif experimental_stable or n_refs > 0:
            findings.append({"severity": "INFO", "code": "synthesis_absent_but_known",
                "message": f"No text-mined synthesis recipes were found, but the stable entry "
                           f"is experimentally matched ({n_refs} literature references in "
                           "provenance). The synthesis dataset is text-mined and incomplete, "
                           "so absence of recipes here does not mean the material has never "
                           "been made."})
        else:
            findings.append({"severity": "HIGH", "code": "predicted_only",
                "message": "No synthesis recipes, no experimental structure match, and no "
                           "literature references were found. Treat this composition as "
                           "predicted-only: it exists in simulation, with no evidence in this "
                           "database that anyone has ever made it."})
        return findings

    def _check_completeness(self, stable_entry):
        findings = []
        if stable_entry is None:
            return findings
        wanted = ["band_gap", "density", "bulk_modulus", "shear_modulus",
                  "formation_energy_per_atom", "total_magnetization"]
        missing = [f for f in wanted if stable_entry.get(f) is None]
        if missing:
            findings.append({"severity": "INFO", "code": "fields_missing",
                "message": f"The stable entry has no value for: {', '.join(missing)}. "
                           "These properties are not computed for every material; absence "
                           "means 'not calculated', not 'zero'."})
        return findings

    def _check_value_sanity(self, entries):
        findings = []
        for e in entries:
            mid = e.get("material_id")
            for field, (lo, hi) in LIMITS.items():
                v = _vrh(e.get(field))
                if v is None:
                    continue
                if v < lo or v > hi:
                    findings.append({"severity": "HIGH", "code": "value_out_of_range",
                        "message": f"{mid}: {field} = {v:.2f} is outside the plausible "
                                   f"physical range ({lo} to {hi}). Treat as suspect."})
            bm = e.get("bulk_modulus")
            if isinstance(bm, dict) and bm.get("voigt") and bm.get("reuss"):
                v, r = bm["voigt"], bm["reuss"]
                if r > 0 and (v - r) / r > 0.5:
                    findings.append({"severity": "MEDIUM", "code": "modulus_bound_spread",
                        "message": f"{mid}: the Voigt ({v:.0f} GPa) and Reuss ({r:.0f} GPa) "
                                   "bulk modulus bounds differ by more than 50 percent, "
                                   "signalling strong elastic anisotropy. The single VRH "
                                   "average hides that."})
        return findings

    # ------------------------------------------------------------------ public

    def audit(self, formula):
        """Run every check. Returns a structured dict, or {"error": ...}."""
        blob = self.data.load(formula)
        if blob.get("error"):
            return {"error": blob["error"]}
        entries = blob.get("summary", [])
        stable = next((e for e in entries if e.get("is_stable")), None)

        findings = []
        findings += self._check_polymorphs(entries)
        findings += self._check_band_gap(formula, stable)
        findings += self._check_stability(entries)
        findings += self._check_evidence(blob, entries)
        findings += self._check_completeness(stable)
        findings += self._check_value_sanity(entries)

        order = {"HIGH": 0, "MEDIUM": 1, "INFO": 2}
        findings.sort(key=lambda f: order.get(f["severity"], 3))

        stable_summary = None
        if stable:
            stable_summary = {
                "material_id": stable.get("material_id"),
                "band_gap_eV": stable.get("band_gap"),
                "density_g_cm3": stable.get("density"),
                "formation_energy_eV_atom": stable.get("formation_energy_per_atom"),
                "bulk_modulus_vrh_GPa": _vrh(stable.get("bulk_modulus")),
                "shear_modulus_vrh_GPa": _vrh(stable.get("shear_modulus")),
                "theoretical": stable.get("theoretical"),
                "spacegroup": (stable.get("symmetry") or {}).get("symbol"),
            }

        return {
            "formula": formula,
            "source": blob.get("source"),
            "n_entries": len(entries),
            "stable_entry": stable_summary,
            "n_synthesis_recipes": len(blob.get("synthesis") or []),
            "findings": findings,
            "counts": {s: sum(1 for f in findings if f["severity"] == s)
                       for s in ("HIGH", "MEDIUM", "INFO")},
        }

    def format_text(self, result):
        """Plain-text report of an audit result, for the CLI and examples."""
        if result.get("error"):
            return f"AUDIT FAILED: {result['error']}"
        lines = [
            f"MATERIALS PROJECT AUDIT: {result['formula']}",
            f"Data source: {result['source']}",
            f"Entries with this formula: {result['n_entries']}   "
            f"Text-mined synthesis recipes: {result['n_synthesis_recipes']}",
            "",
        ]
        s = result.get("stable_entry")
        if s:
            lines += [
                f"Stable entry: {s['material_id']}  (spacegroup {s['spacegroup'] or 'n/a'}, "
                f"theoretical: {s['theoretical']})",
                f"  band gap: {_fmt(s['band_gap_eV'])} eV   density: "
                f"{_fmt(s['density_g_cm3'])} g/cm3   bulk modulus (VRH): "
                f"{_fmt(s['bulk_modulus_vrh_GPa'], 1)} GPa",
                "",
            ]
        else:
            lines += ["Stable entry: none among the fetched polymorphs.", ""]
        c = result["counts"]
        lines.append(f"Findings: {c['HIGH']} high, {c['MEDIUM']} medium, {c['INFO']} info")
        lines.append("")
        for f in result["findings"]:
            lines.append(f"[{f['severity']}] ({f['code']})")
            lines.append(f"  {f['message']}")
            lines.append("")
        return "\n".join(lines)
