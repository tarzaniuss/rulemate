# figdesc A/B

A = current pipeline, B = + figdesc chunks (133 kept descriptions) in the candidate pool; scratch in-memory DB/Qdrant, hrag off, generator = product chat model. 26 answers (13 questions x 2 arms; 1 transient OS memory error on the first try of qd_arknova_01/A, rerun).
No answer cited a figdesc chunk (citation chunk_id); in B every question had 13-26 figdesc chunks in the context. Blind pairs: annotations/figdesc_pairs.md, key annotations/figdesc_key.json.

B2 (amendment_2 in experiments/figure_descriptions.yaml): at most 3 figdesc chunks, rerank-score bar, hedged descriptions dropped (none changed the 133). Pairs: annotations/figdesc_pairs2.md, key figdesc_key2.json.
