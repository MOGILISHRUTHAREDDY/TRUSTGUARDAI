# TruthLens AI demonstration

## Before recording

Run the production frontend and API with the reviewed bundles, run the real-artifact test to generate the synthetic screenshot, and open the overview. Check the readiness endpoint for OCR and the nine loaded models. Keep the evaluation notes and methodology open in separate tabs. Use only synthetic inputs and inspect result exports before sharing them.

| Time | Show | Say |
| --- | --- | --- |
| 0:00–0:30 | Overview | “TruthLens helps an analyst triage suspicious content and inspect the evidence behind its results. It covers messages, email, URLs, screenshots and a small curated claim index.” |
| 0:30–1:20 | Text and email analysis | “The message and email workflows use separately calibrated models. Here are model outputs, phrase indicators and signed feature attributions. The email training data represents historical spam, so this is a screening signal for modern mail.” |
| 1:20–2:10 | URL scanner and screenshot analysis | “The scanner inspects link structure offline. This synthetic screenshot contains a readable prize message and a QR code. The result shows the OCR regions and decoded text, then applies the available text and URL models.” |
| 2:10–2:50 | Claim workspace | “Apollo 11 landed on the Moon in 1969 is supported by indexed evidence. An unrelated claim stays unresolved. Each verdict depends on what the local corpus covers.” |
| 2:50–4:00 | Model performance | “These metrics come from saved holdouts. On 1,032 SMS examples, DistilBERT reached 0.948 F1 and had two false positives and ten false negatives. Logistic regression had nine false positives and eight false negatives. I kept the compact logistic model as the default for latency and feature attributions.” |
| 4:00–4:45 | Confusion matrix, calibration and error examples | “Open Held-out calibration on a result to see the test count, Brier score and ECE for that model. This reliability chart shows how often examples in each score bin were actually positive. The screenshot's overall score may combine signals heuristically.” |
| 4:45–5:30 | Split code, model metadata and history setting | “Grouped splitting keeps related examples together, calibration has its own partition, and manifests record the source, split and artifact hashes. Server and browser history are both opt-in. I replayed the nine models without retraining the existing bundles.” |

If asked about production readiness, show the local verification and deployment guide. Discuss the remaining modern-email, time-based URL, screenshot and fact-verification benchmarks and the need for a private pilot with authenticated ingress.

For a technical audience, open the prediction endpoint in the API docs and request a DistilBERT result with `dataset=sms` and `explain=true`. Show the raw margin and the masked-token baseline, then explain why the calibrated probability uses a separate map. Use the grouped split fingerprint to tie the output version to its benchmark.
