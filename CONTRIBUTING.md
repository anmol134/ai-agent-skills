# Contributing

Propose one independently useful skill or change per pull request. Include its purpose, provenance, dependencies, supported hosts and a synthetic example. Identify copied or adapted material and attach its license and redistribution evidence. The maintainer reviews ownership before accepting contributions.

Run the offline suite from the repository root:

```sh
python3 -B -m unittest discover -s skills/ai-resource-optimizer/tests -v
```

Explain changes to state compatibility, retry behavior and output validation. Add a regression fixture for a new failure mode. Use generic paths and sample data.
