# Starrydata structure annotation

Reclassifying the Starrydata thermoelectric dataset by **crystal structure
prototype**, and using that classification to attach Materials Project
structures, identify dopants and compute doping levels.

> **Status: every host system is annotated, but the assignments are
> model-generated and unverified.** All 3,648 host systems (52,027 samples)
> have a record; 346 samples are explicitly labelled as an unresolved
> structure. `experimentally_confirmed` is `false` on every record: the
> assignments were made from composition plus materials knowledge, with paper
> titles and curator notes used as hints for 2,641 hosts. No paper was read.
> They are candidate structures, not measured ones. See
> [Limitations](#limitations) before using them.

## What is here

| | |
|---|---|
| `data/annotated/annotations/family_assignments.jsonl` | the annotations — one record per host system |
| `data/annotated/df_annotated_samples.parquet` | 52,027 samples joined to a structure, with a readable `host_formula` |
| `data/annotated/by_family/` | per-prototype shards |
| `data/annotated/taxonomy/prototypes_seed_v3.json` | 228 structure prototypes; 208 more await review in `prototypes_proposed.jsonl` |
| `data/annotated/validation/needs_review.md` | what still needs a paper, with DOI links |
| `data/annotated/validation/` | held-out curator labels, reference comparison |
| `data/annotated/README.md` | **the detailed methodology** |

## Why

The `MaterialFamily` field in the source dataset mixes three incompatible axes —
chemical class (`Oxide`, `Telluride`), structure prototype (`Half-Heusler`,
`Skutterudite`) and specific compound (`Bi2Te3`, `PbTe`). One material carries
several unrelated labels at once, and you cannot look up a structure or reason
about a dopant site from the word "Telluride".

Once reclassified on a single axis, the scale of that problem is measurable:
**"Oxide" splits across 67 prototypes**, while `rocksalt` gathers **12 different
labels** that all describe the same structure.

## The annotation unit

Each composition is split at 5 at.%: elements at or above are the *host*,
below are *dopant candidates*.

```
Zn0.98Al0.02O   -> host O-Zn      dopant Al
Yb0.2Co4Sb12    -> host Co-Sb     filler Yb  (not a dopant)
Bi0.5Sb1.5Te3   -> host Bi-Sb-Te  solid solution, no dopant
```

27,456 composition strings collapse to 3,648 host systems, and the split
produces the dopant analysis input at the same time. Coverage is steep: 50 host
systems cover 47% of samples.

## Reproducing

```bash
pip install -r requirements.txt

# The two structure-reference datasets are not redistributed here.
# This prints where to get them and the terms attached to each:
python scripts/fetch_reference_data.py

python scripts/merge_taxonomy_v3.py            # build the taxonomy
python scripts/generate_annotation_data.py     # host systems + chunk files
python scripts/build_structure_reference.py    # index ICSD/MP references
python scripts/check_annotations.py            # validate the ledger
python scripts/check_taxonomy_against_refs.py  # taxonomy vs measured structures
python scripts/build_annotated_samples.py      # join down to samples
```

Everything is deterministic and safe to re-run. `data/processed/` ships the two
Starrydata inputs, so the pipeline runs without the parent repository — but
`build_structure_reference.py` needs the TEDesignLab and Materials Project files
you fetch yourself, and will stop with instructions if they are absent. The
committed annotation outputs do not depend on re-running it.

## Limitations

Read these before treating the output as reference data.

- **Nothing is verified against a paper.** All assignments rest on composition
  and model knowledge. `validation/needs_review.md` ranks the 1,663 host systems
  (20,639 samples) where this matters most and links the papers that would
  settle each. Against ICSD-backed space groups the taxonomy's
  prototype is *present* among measured structures for 82% of testable host
  systems and is the *best-attested* one for 62%; the 55 disagreements are in
  `data/annotated/validation/taxonomy_vs_references.md`.
- **The taxonomy is LLM-generated.** It merges two independently drafted lists,
  but both came from language models, so their agreement is a weak check rather
  than corroboration.
- **5,096 of 52,027 samples still need a composition-level split** — they sit
  under a host flagged `is_mixed` that has no split rule yet, so one label may
  cover several real structures. `needs_composition_split` marks every one.
- **Structure ids are partial.** 24,125 samples carry an `mp_id` and
  39,387 a space group; both are left empty where nothing fits. Check
  `mp_id_status` before relying on `mp_id`.
- **5,939 samples carry a minor element with no assigned role.**
- **Reference data has holes.** The 2019 Materials Project snapshot contains no
  R-3m Bi2Se3 entry at all, and `e_above_hull` is unusable for layered
  chalcogenides in it — Sb2Te3 R-3m carries 26 ICSD references at hull 1.02.
  Primaries resting on fewer than 5 ICSD references are flagged `low_evidence`.

## Provenance

- **Source data**: Starrydata, DB snapshot 2026-09-04 (renumbered IDs).
- **Structure references**: TEDesignLab and Materials Project. **Cite them if
  you use anything derived from them** — full references and BibTeX in
  [`data/reference/CITATIONS.md`](data/reference/CITATIONS.md). TEDesignLab is
  Gorai et al., *Comput. Mater. Sci.* **112**, 368–376 (2016); its `cite`
  markers [1]–[5] are resolved to five papers there, and the marker travels
  through the pipeline as `tedl_cite` so any borrowed space group or descriptor
  is traceable to its source.
- **Taxonomy lineage**: merges a survey-derived list with the v0.2 ontology in
  `data/lineage/`, itself drafted with ChatGPT. Every prototype records its
  sources in `merged_from`.

## Pre-publication checklist

Not yet resolved; settle these before making the repository public.

- [x] **TEDesignLab redistribution.** Resolved: the file is not redistributed.
      It is untracked, purged from the git history, and users fetch it
      themselves via `scripts/fetch_reference_data.py`, which states the
      citation requirements. Citations are recorded in
      `data/reference/CITATIONS.md`.
- [ ] **Starrydata terms.** Confirm that shipping `data/processed/*.parquet`
      is consistent with how the dataset is released.
- [ ] **Copyright holder** in `LICENSE` and `LICENSE-DATA` — currently
      "Starrydata"; set to the intended holder.
- [ ] **Citation.** Add `CITATION.cff` with authors and a DOI.
- [x] **Coverage.** Resolved: every host system is annotated.

## Licence

Code MIT (`LICENSE`); annotation data CC BY 4.0 (`LICENSE-DATA`). Third-party
data keeps its own terms.
