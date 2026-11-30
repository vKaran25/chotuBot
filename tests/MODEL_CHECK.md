# Model availability check

This historical check recorded HTTP responses from the configured NVIDIA NIM
models. Each model received two requests through the application. Results are
a snapshot, not a guarantee of current availability or a model benchmark.
Response times include application and network overhead.

| Model | Category | Responses |
| --- | --- | --- |
| Nemotron 3.5 Lightning 30B-A3B | Fast | HTTP 200 (5.3s, 4.8s) |
| Nemotron 3.5 Bolt E4B | Fast | HTTP 200 (3.4s, 3.2s) |
| Laguna XS 2.1 | Fast | HTTP 200 (2.4s, 10.4s) |
| MiniMax M3.1 Flash | Fast | HTTP 502 (47.3s, 33.1s) |
| GLM 5.3 Flash | Fast | HTTP 503 (60.5s, 60.6s) |
| Nemotron 3.5 Super VL 120B-A12B (early access) | Thinking | HTTP 200 (10.3s, 11.8s) |
| Nemotron 3 Nano Omni 30B-A3B Reasoning | Thinking | HTTP 502 (7.1s, 7.6s) |
| Muse Glimmer 30B | Thinking | HTTP 503 (60.2s, 60.3s) |
| Gemma 4 31B IT | Thinking | HTTP 503 (60.3s, 60.3s) |
| Nemotron 3 Ultra 550B-A55B | Flagship | HTTP 200 (9.1s, 18.1s) |
| Kimi K3.1 Pro | Flagship | HTTP 503 (60.5s, 60.5s) |
| Mistral Large 4 | Flagship | HTTP 503 (60.5s, 60.5s) |
| Step 5 Preview | Flagship | HTTP 200 (55.4s, 31.9s) |

To check current availability, configure the provider as documented in the
repository README and send a harmless synthetic prompt through the application
with each model. Provider availability, credentials, rate limits and network
conditions can change, so the same results or timings are not guaranteed.
