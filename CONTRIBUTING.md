# Contributing

This candidate welcomes future fixes to the supervised coordination workflow after publication approval. Keep the core dependency-free and test changes with `python -B -m unittest discover -s tests -v`. Add focused regression cases for state transitions, receipt binding, quota freshness and recovery. Use synthetic examples; do not attach credentials, private logs, private code or real customer data.

Propose automated execution or provider integrations separately. Do not silently add them to the manual CLI. Release decisions are distinct from passing tests. Please document reproducible steps and exact versions when reporting defects.
