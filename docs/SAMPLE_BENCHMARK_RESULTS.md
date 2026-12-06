# Sample Benchmark Run — Build Environment

This is a real run of the five-case offline benchmark performed while assembling Phase 10. It is **not** a result collected on the user's Windows machine. Re-run the benchmark locally and use that report for the final academic submission.

## Environment

- Python: 3.13.5
- Platform: Linux-6.18.57-x86_64-with-glibc2.41
- Mode: offline deterministic; no Gemini request

## Results

| Metric | Observed value |
|---|---:|
| Application cases | 5 / 5 passed |
| Generation success rate | 100% |
| End-to-end success rate | 100% |
| Generated API tests | 70 / 70 passed |
| API test pass rate | 100% |
| Mean expected-source recall@k | 1.000 |
| Mean retrieval cosine score | 0.1813 |
| Mean end-to-end time | 1.76 seconds per case |
| Total suite elapsed time | 8.81 seconds |
| Requirement-understanding accuracy | Not measured |
| Debugging success rate | Not applicable; no failures entered debugging |

All five benchmark applications generated, passed the preflight validator and passed their generated API tests. The source-recall metric uses a curated expected-document list and is not a human relevance score. The retrieval score is from feature-hashed lexical vectors, not transformer semantic embeddings.

## Important qualification

These metrics are from the build container and will vary by machine, Python version, filesystem and dependencies. They test the offline architecture/RAG/generation/testing path using curated Pydantic `ApplicationSpec` fixtures. They do not measure Gemini Requirement Agent accuracy, domain-specific business correctness, production security, or usability. Use the JSON/CSV/Markdown report produced by the local benchmark run as the authoritative final-machine evidence.
