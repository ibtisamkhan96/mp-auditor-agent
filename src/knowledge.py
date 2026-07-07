"""Reference knowledge for the audit checks.

KNOWN_EXPERIMENTAL_GAPS holds approximate room-temperature experimental band gaps (eV) for
common materials, from standard textbook and handbook values. They are reference points for
sanity-checking computed values, not precision data. DFT with the PBE functional is well known
to underestimate band gaps, often by 30 to 50 percent, and to report some semiconductors as
metals (gap = 0). That systematic error is exactly what the band gap check looks for.
"""

# formula (reduced, alphabetical-insensitive lookup handled by the engine) -> approx. exp. gap in eV
KNOWN_EXPERIMENTAL_GAPS = {
    "Fe2O3": 2.2,     # hematite, a well studied charge-transfer semiconductor
    "TiO2": 3.0,      # rutile ~3.0, anatase ~3.2
    "Si": 1.12,
    "Ge": 0.66,
    "GaAs": 1.42,
    "GaN": 3.4,
    "ZnO": 3.37,
    "MgO": 7.8,
    "Al2O3": 8.8,
    "CdTe": 1.5,
    "SiC": 3.0,       # polytype dependent, 2.4 to 3.3
    "ZnS": 3.6,
    "CdS": 2.42,
    "Cu2O": 2.1,
    "NiO": 3.6,       # another famous DFT failure case, often computed near 0
    "MnO": 3.9,
    "CoO": 2.4,
    "FeO": 2.4,
    "Cr2O3": 3.4,
    "V2O5": 2.3,
    "WO3": 2.6,
    "SnO2": 3.6,
    "In2O3": 2.9,
    "BN": 6.0,        # hexagonal
    # note: carbon is deliberately NOT listed. Its stable polymorph (graphite) is a real
    # near-zero-gap material, so a formula-level diamond reference would false-flag it.
    "MgSiO3": 7.5,    # enstatite/perovskite, wide gap insulator
}

# Rough physical plausibility limits, used only to catch absurd values, not to judge accuracy.
LIMITS = {
    "band_gap": (0.0, 16.0),          # eV
    "density": (0.3, 25.0),           # g/cm3, osmium is ~22.6
    "bulk_modulus": (0.5, 500.0),     # GPa, diamond is ~440
    "shear_modulus": (0.5, 550.0),    # GPa
    "formation_energy_per_atom": (-6.0, 4.0),   # eV/atom
}

# Above this energy above hull (eV/atom), an entry is very unlikely to be synthesizable.
HULL_UNLIKELY = 0.10
# Between zero and this value, an entry is metastable but plausibly makeable.
HULL_METASTABLE_OK = 0.05


def normalise_formula(formula):
    """A light formula signature so Fe2O3 and O3Fe2 hit the same reference entry.

    Parses element+count tokens, sorts them, and rejoins. Not a full chemistry parser,
    it only needs to be consistent between the lookup key and the stored keys.
    """
    import re
    tokens = re.findall(r"([A-Z][a-z]?)(\d*\.?\d*)", formula.replace(" ", ""))
    parts = sorted((el, cnt or "1") for el, cnt in tokens if el)
    return "".join(el + (cnt if cnt != "1" else "") for el, cnt in parts)


_GAPS_BY_SIGNATURE = {normalise_formula(k): (k, v) for k, v in KNOWN_EXPERIMENTAL_GAPS.items()}


def reference_gap(formula):
    """Return (canonical_formula, experimental_gap_eV) or None if not in the reference list."""
    return _GAPS_BY_SIGNATURE.get(normalise_formula(formula))
