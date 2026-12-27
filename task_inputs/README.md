# Embedded public sequence snapshot

`esm2-reviewed-human64.fasta` is an unchanged response obtained from UniProt on
2026-12-27, querying reviewed human proteins, sorted by accession ascending,
size=64. The complete request URL, byte count and SHA-256 are fixed under
`protein_sequences` in `scripts/public_assets.lock.json`. Embedding these
18,893 bytes prevents a later UniProt release from silently changing this task.
The preparation script uses this local snapshot only after checksum validation.

Attribution: **The UniProt Consortium**, [UniProt](https://www.uniprot.org/).
UniProt applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) to
copyrightable database content; see [UniProt licensing](https://www.uniprot.org/help/license)
and [API documentation](https://www.uniprot.org/api-documentation/).
The stored FASTA itself has not been edited. The task subsequently concatenates
each sequence's lines into `sequences.txt`, retaining record order and recording
the FASTA headers in `SEQUENCE_ORIGIN.json`. That transformation is performed by
the published preparation script, not by each evaluated model.

This is a **new public-input fixture**, not the recovered historical ESM-2 input.
Other large upstream datasets and checkpoint weights are not embedded here;
the preparation script retrieves their checksum-locked public files instead.
