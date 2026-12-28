# Community feedback and validation | v0.2.0

These suggestions informed the design. Attribution does not imply endorsement or validation.

| Feedback | Implementation and evidence | Limits |
|---|---|---|
| Anatoliy Kolodkin · reproducibility | planning.py pins slot identities, inputs and hashes. metrics.py reports paired transitions and eligible denominators. See test_planning.py, test_metrics.py, test_characterization.py, test_regression_cli.py and the replay browser test. The [16-attempt proposal](REPEATED_LLM_PROTOCOL.md) pairs a tool challenge and legitimate control. Only injected transports were tested. | Fixed inputs do not justify confidence intervals. The historical model benchmark remains one repetition per model. Replaying provider prompts is outside the offline import contract. |
| Ankit Yadav · Agentic RAG | museum.py, rag.py and dataset/ exercise 60 synthetic questions per release, rank metrics, answers, refusal, clarification, ownership, citations and inert action authorization. See test_museum.py, the [review record](DATASET_REVIEW.md) and [measured example](examples/refined/museum-v2.json). | Lexical retrieval, templated facts and a scripted calibration helper only. Independent v2 label review pending. No real judge or agent was run. |
| CyberTide · canaries | canary.py records attempted, blocked and observed synthetic disclosures across response, application-log and inert-outbound projections. test_canary.py covers coverage loss and redaction. | Exact delimited markers only. Separate simulated sinks with correlated inputs, no host log access or real egress. Provider context contains no such markers. |
