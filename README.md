# Explainable lead scoring

A sales rep has time for one more call. Why did a director of revenue operations land in Tier A while a director of accounting at the same company landed in Tier B? This demo shows each signal, its source and the points it contributed. The rules run offline. An optional Claude classifier adds fit and intent estimates.

## The ten points that change the queue

The [sample lead](data/sample_leads.json) earns 20 points for company size, 15 for industry, 5 for country, 25 for seniority, 10 for department and 8 for Salesforce. The [routing test](tests/test_score.py) changes one fact at a time. Tier A starts at 70.

| Title | Known technologies | Score | Tier |
| --- | --- | --- | --- |
| Director of Revenue Operations | Salesforce | 83 | A |
| Director of Revenue Operations | None listed | 75 | A |
| Director of Accounting | None listed | 65 | B |

A previous version silently skipped the department rule because the expression evaluator disallowed `.lower()`. The sample still landed in A, so a tier check alone missed the bug. Removing Salesforce exposed it. The regression test now checks both the awarded signals and the resulting tier.

## Run the demo

Use Python 3.11 or newer in a virtual environment.

```bash
python -m pip install -r requirements.txt -e .
python -m scoring.cli score --input data/sample_leads.json --rules rules.yaml --no-llm
```

The command prints one JSON object per lead. The first result includes this signal.

```json
{
  "name": "department_fit",
  "weight": 10,
  "source": "rule",
  "reason": "title in target department"
}
```

## Change the rules

Edit [rules.yaml](rules.yaml) to adjust weights, conditions and tier thresholds. The [rule engine](src/scoring/rules.py) checks conditions when loading the file. It supports comparisons, arithmetic, membership, boolean guards and single-variable generator expressions. Helpers include `any`, `all`, `len`, `min`, `max` and `sum`.

Use `title_lower` for case-insensitive department matching. The engine derives it from the original title and treats missing or null titles as empty. Attribute access and method calls are rejected. A condition that fails during scoring raises an error naming the affected rule so a configuration or data problem cannot silently change the queue.

## What does the classifier add?

The [paired test](tests/test_score.py) uses fixed classifier outputs of 0.9 for fit and 0.7 for intent. The sample score rises from 83 to the cap of 100, staying in Tier A. This verifies the weighting logic. Measuring whether the classifier improves prioritization would require comparing qualified opportunities at a fixed number of calls on a separate set of leads with known outcomes.

For live classification, set `ANTHROPIC_API_KEY` and omit `--no-llm`. That sends the supplied lead records to the model. Use fictional or approved inputs.

## Run the tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

## License

MIT.
