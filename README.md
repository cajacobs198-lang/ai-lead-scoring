# ai-lead-scoring

Score leads with YAML rules and inspect the points awarded for each signal. An optional Claude classifier adds fit and intent signals.

## The GTM problem this solves

Most lead scoring lives in marketing automation as a flat point system that nobody can audit and that drifts wildly from sales reality. The opposite extreme — "let an LLM read the lead and give it a number" — is unauditable and rate-limit-exposed. This project takes both halves seriously: rules for the cheap, fast, deterministic part; LLM only for the parts where it adds judgment that rules can't. The output is one number plus an explanation, and the explanation is the asset.

## What does the classifier add?

The [paired test](tests/test_score.py) scores one sample director of revenue operations at 73 with rules alone. Adding fixed classifier responses of 0.9 for fit and 0.7 for intent raises the capped score to 100. Both remain tier A. This checks the weighting logic. It does not measure Claude accuracy. To try live classification, set `ANTHROPIC_API_KEY` and omit `--no-llm`.

## Quick start

```bash
python -m pip install -r requirements.txt
python -m pip install -e .

python -m scoring.cli score --input data/sample_leads.json --rules rules.yaml --no-llm
```

First result from the offline command

```json
{
  "lead": "sara@notion.so",
  "score": 73,
  "tier": "A",
  "signals": [
    {
      "name": "company_size_fit",
      "weight": 20,
      "source": "rule",
      "reason": "800 employees in [200, 5000]"
    },
    {
      "name": "icp_industry",
      "weight": 15,
      "source": "rule",
      "reason": "industry='Productivity Software' in target list"
    },
    {
      "name": "target_country",
      "weight": 5,
      "source": "rule",
      "reason": "country=US in target list"
    },
    {
      "name": "seniority",
      "weight": 25,
      "source": "rule",
      "reason": "title contains decision-maker keyword"
    },
    {
      "name": "tech_signal",
      "weight": 8,
      "source": "rule",
      "reason": "already runs Salesforce (compatible stack)"
    }
  ]
}
```

## How it works

```mermaid
flowchart LR
    A[Lead JSON] --> B[Rule engine]
    A --> C[LLM classifier<br/>fit + intent]
    B --> D[Aggregator]
    C --> D
    D --> E[Score + explanations]
```

The rule engine evaluates a YAML file you control — each rule has a name, a Python expression that returns a bool, a weight, and a reason template. The LLM classifier is asked two things only: a fit score (does this lead look like our customers?) and an intent score (do we have evidence they're actively in-market?). It must justify each in one sentence. The aggregator caps the total at 100 and assigns a tier.

## Why this design and not pure LLM

A pure-LLM scorer is non-deterministic and expensive at volume. A pure-rules scorer can't tell that a job posting for a Sales Engineer is bullish for your CRM product. The hybrid is what real GTM teams end up with anyway — this just makes the seam first-class instead of tribal knowledge.

See `rules.yaml` for the example rule set (industry list, employee bands, title heuristics, technology fit). Tests in `tests/` cover rule evaluation, LLM mocking, and aggregation cap behavior.

## License

MIT.
