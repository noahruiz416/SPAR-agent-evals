# The Bookshop

A small product with an AI agent, laid out as in [the main README](../../README.md#install-it-do-not-clone-it). Customers ask the agent about their orders and our books, and it can cancel an order.

**Start with the [notebook](walkthrough.ipynb).** It shows one round of work, from a bad chat to a case, a fix and a comparison. You can read it on GitHub with its output.

| | |
| --- | --- |
| `bookshop/` | The product: a LangChain agent, a shop in SQLite and a chat in the terminal. It does not import agent-evals |
| `evals/evals.py` | Connects the agent |
| `evals/mock_tools.py` | A mock of each of the three tools |
| `evals/cases/` | Six cases, and the data that they share in `setup.yaml` |
| `pyproject.toml` | Lists agent-evals as a development dependency |

## Run It

You need Python 3.10 or later and [uv](https://docs.astral.sh/uv/). Without uv, install the packages in `pyproject.toml` with pip, and leave out `uv run`.

```bash
git clone https://github.com/noahruiz416/agent-evals
cd agent-evals/examples/bookshop

uv run python -m bookshop           # chat with the agent
uv run agent-evals run              # test it
uv run jupyter lab walkthrough.ipynb
```

This is free, because a script stands in for the model.

## Use a Real Model

Set `BOOKSHOP_MODEL` to any name that LangChain knows. The agent, the tools and the cases stay the same:

```bash
export BOOKSHOP_MODEL=openai:MODEL      # with OPENAI_API_KEY. This costs money
uv run agent-evals run --runs 1
```

`langchain-openai` also works with a local server that has the same interface, such as Ollama. Then it is free:

```bash
ollama pull qwen3:4b
export OPENAI_BASE_URL=http://localhost:11434/v1 OPENAI_API_KEY=none BOOKSHOP_MODEL=openai:qwen3:4b
```
