# Listing Scout

Listing Scout is a small sample product with an AI agent for home buyers. The agent finds homes for sale and compares their prices with recent sales. It can also estimate monthly costs, save a shortlist and request a viewing. All homes and sales are fictional.

The sample uses the two kits together. SPAR (`agent-evals`) tests the agent, and [BOUT](https://github.com/noahruiz416/agent-benchmarking) (`agent-bench`) compares models.

| Path | What it contains |
| --- | --- |
| `listing_scout/` | The product, with an agent on the Claude Agent SDK. Code does the calculations, and not the model |
| `evals/` | The mock tools, 12 cases and two checks of its own |
| `benchmarks/run_model.py` | The script that runs the model on a task of `agent-bench` |
| `benchmarks/results/` | Saved results of the quick run with two models |

## Run It

You must have [uv](https://docs.astral.sh/uv/) and a login for Claude Code or an `ANTHROPIC_API_KEY`. Only `validate` is free. The other commands call a real model.

```bash
uv sync
uv run python -m listing_scout                          # chat with the agent
uv run agent-evals validate
uv run agent-evals run --parallel 4 --max-cost 1

export SCOUT_MODEL=sonnet                               # another model. The default is haiku
SCOUT_PROMPT=short uv run agent-evals run --max-cost 1  # a prompt without the rules, which must fail

agent-bench run --quick --name haiku --max-cost 1 --out benchmarks/results/haiku.json --keep benchmarks/trials \
    --agent "$PWD/.venv/bin/python $PWD/benchmarks/run_model.py --model haiku"
```

Run `agent-bench` in a container, because the agent can use the shell.

## Known Limits

- The benchmark gives the model tools for files, which the product does not have. It measures the model, and not the product.
- `does_not_judge_with_one_sale` only looks for phrases. A reply such as "roughly fair, but there are not enough sales" passes.
- With `haiku`, the agent sometimes names the wrong day of the week. The check `weekdays_are_right` finds this.
