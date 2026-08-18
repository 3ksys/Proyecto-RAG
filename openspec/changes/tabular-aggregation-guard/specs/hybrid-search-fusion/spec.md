# Delta for hybrid-search-fusion

## MODIFIED Requirements

### Requirement: reranker-node-fusiona-y-computa-confidence

The `reranker` node MUST read `state["semantic_hits"]` (list of `RetrievedChunk`) and
`state["lexical_hits"]` (list of dicts with an `"id"` field) from `RAGState`, extract IDs in
positional order, call `rerank(semantic_ids, lexical_ids, k=60, top_n=state["top_k"])`, and
reconstruct `RetrievedChunk`s exactly as before (using the original chunk for hits present in
`semantic_hits`; building a placeholder with `score=0.0` for lexical-only hits). It MUST compute
`confidence = min(1.0, top1_rrf_score / (2.0/(k+1)))`, `0.0` if there are no hits, and return
`{"reranked_chunks": ..., "confidence": ...}` as a partial state update — none of this
computation changes.

This requirement now explicitly documents `confidence`'s declared semantics: it measures
retrieval-fusion agreement between the semantic and lexical rankings' top-1 chunk. It is NOT a
measure of context completeness, answer correctness, or any arithmetic the LLM performs
downstream on the retrieved chunks — a wrong-but-well-ranked chunk scores exactly as high as a
correct one. No formula change accompanies this delta; every scenario below is unchanged.

(Previously: no requirement text stated what `confidence` measures or what it does not measure.)

#### Scenario: reranker fuses semantic and lexical and returns chunks ordered by RRF score (unchanged)

- GIVEN `state["semantic_hits"]` with chunks "A" (rank 1) and "B" (rank 2)
- AND `state["lexical_hits"]` with "B" (rank 1) and "C" (rank 2)
- AND `state["top_k"] = 3`
- WHEN `await reranker_node(state)`
- THEN `result["reranked_chunks"]` has at most 3 elements, ordered "B", "A", "C"
- AND `result["confidence"]` is a float in `[0.0, 1.0]`

#### Scenario: confidence is 1.0 when top1 has the theoretical maximum score (unchanged)

- GIVEN a chunk ranked 1 in BOTH lists (theoretical max score = `2/(60+1)`)
- WHEN the `reranker` node computes `confidence`
- THEN `confidence == 1.0`

#### Scenario: confidence is 0.0 when there are no hits in either list (unchanged)

- GIVEN `state["semantic_hits"] = []` and `state["lexical_hits"] = []`
- WHEN `await reranker_node(state)`
- THEN `result["reranked_chunks"] == []` and `result["confidence"] == 0.0`

#### Scenario: confidence for a top1 present in only one list is below 1.0 (unchanged)

- GIVEN a chunk ranked 1 in the semantic list but absent from the lexical list
- WHEN the `reranker` node computes `confidence`
- THEN `confidence == min(1.0, (1/61)/(2/61)) == 0.5`

#### Scenario: reranker builds a RetrievedChunk from a lexical-only hit using the dict's fields (unchanged)

- GIVEN `state["semantic_hits"] = []`
- AND `state["lexical_hits"] = [{"id": "chunk-lex-1", "text": "...", "source_url": "...",
  "chunk_index": 3}]`
- WHEN `await reranker_node(state)`
- THEN `result["reranked_chunks"][0]` carries `chunk_id`, `text`, `source_url`, and
  `chunk_index` copied from the lexical-only hit
