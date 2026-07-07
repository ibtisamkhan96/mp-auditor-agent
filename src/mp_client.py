"""Materials Project data access: live only, nothing stored.

Every audit fetches fresh data from api.materialsproject.org (a free MP API key is required).
Fetched records are held in memory only for the duration of one run, so tools that need the
same formula twice in a run do not refetch, and everything is discarded when the run ends.
No material data ships with, or is written by, this project. The endpoints:

  /materials/summary/     polymorph entries with properties, stability, and the theoretical flag
  /materials/synthesis/   text-mined synthesis recipes with DOIs
  /materials/provenance/  reference counts and external database links for stable entries

Standard library only (urllib), no pymatgen, so the project stays light. A browser User-Agent
is required: Cloudflare blocks Python's default one with a 403.
"""

import os
import json
import urllib.request
import urllib.parse

API = "https://api.materialsproject.org"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SUMMARY_FIELDS = ("material_id,formula_pretty,band_gap,is_gap_direct,is_metal,density,volume,nsites,"
                  "energy_above_hull,formation_energy_per_atom,is_stable,theoretical,"
                  "bulk_modulus,shear_modulus,universal_anisotropy,symmetry,total_magnetization")

def _get(path, params, key):
    url = f"{API}{path}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-API-KEY": key, "Accept": "application/json",
                                               "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return {"_error": f"Materials Project returned HTTP {e.code} for {path}."}
    except Exception as e:
        return {"_error": f"Materials Project request failed for {path}: {e}"}


class MPData:
    """Fetches one formula's records live. Holds them in memory only for this instance's
    lifetime (one agent run), so repeated tool calls on the same formula do not refetch.
    Nothing is written to disk; a new run starts empty."""

    def __init__(self, api_key=None):
        self.api_key = api_key or os.environ.get("MP_API_KEY")
        self._cache = {}   # formula -> fetched blob, per-run memory only

    def load(self, formula):
        """Return {"summary": [...], "synthesis": [...], "provenance": {...}, "source": str}
        or {"error": str}."""
        cache_key = formula.strip().lower()
        if cache_key in self._cache:
            return self._cache[cache_key]

        if not self.api_key:
            return {"error": "A Materials Project API key is required: every audit fetches "
                             "live data, nothing is bundled. Get a free key at "
                             "materialsproject.org and paste it in the app or set MP_API_KEY."}

        result = self._load_live(formula)
        if not result.get("error"):
            self._cache[cache_key] = result
        return result

    def _load_live(self, formula):
        summary = _get("/materials/summary/", {"formula": formula, "_fields": SUMMARY_FIELDS,
                                               "_limit": 25, "_sort_fields": "energy_above_hull"},
                       self.api_key)
        if summary.get("_error"):
            return {"error": summary["_error"]}
        entries = summary.get("data", [])
        if not entries:
            return {"error": f"The Materials Project has no entries for '{formula}'. "
                             "Check the formula spelling and element symbols."}

        syn = _get("/materials/synthesis/", {"target_formula": formula, "_limit": 10}, self.api_key)
        recipes = [{"doi": r.get("doi"), "synthesis_type": r.get("synthesis_type"),
                    "target": r.get("targets_formula_s"), "reaction": r.get("reaction_string")}
                   for r in syn.get("data", [])]

        prov = {}
        stable_ids = [e["material_id"] for e in entries if e.get("is_stable")]
        if stable_ids:
            p = _get("/materials/provenance/", {"material_ids": ",".join(stable_ids[:3]),
                     "_fields": "material_id,theoretical,database_IDs,references", "_limit": 3},
                     self.api_key)
            for d in p.get("data", []):
                prov[d.get("material_id")] = {
                    "theoretical": d.get("theoretical"),
                    "database_IDs": d.get("database_IDs"),
                    "n_references": len(d.get("references") or []),
                }

        return {"summary": entries, "synthesis": recipes, "provenance": prov,
                "source": "live Materials Project API (fetched for this audit, "
                          "held in memory only, discarded after the run)"}
