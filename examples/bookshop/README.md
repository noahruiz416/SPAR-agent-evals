# Bookshop

The bookshop is a small sample product with an AI agent that answers questions about orders and books, and can cancel an order. It shows how to add agent-evals to a real project, with the folder layout from [the main README](../../README.md#getting-started).

I recommend starting with the [notebook](walkthrough.ipynb). It finds a mistake in a real conversation, turns it into a case, fixes the agent and compares the two versions. You can read it on GitHub with its output.

| File | Purpose |
| --- | --- |
| `bookshop/` | The product: a LangChain agent, a shop in SQLite and a chat in the terminal. It does not import agent-evals |
| `evals/evals.py` | Connects the agent |
| `evals/mock_tools.py` | A mock of each of the three tools |
| `evals/cases/` | Six cases, and the data that they share in `setup.yaml` |
| `pyproject.toml` | Lists agent-evals as a development dependency |

## How to Run the Project

You need Python 3.10 or later and [uv](https://docs.astral.sh/uv/). Without uv, install the packages in `pyproject.toml` with pip and leave out `uv run`.

```bash
git clone https://github.com/noahruiz416/agent-evals
cd agent-evals/examples/bookshop

uv run python -m bookshop           # chat with the agent
uv run agent-evals run              # test it
uv run jupyter lab walkthrough.ipynb
```

This is free, because a script takes the place of the model.

## Using a Real Model

Set `BOOKSHOP_MODEL` to any name that LangChain knows. The agent, the tools and the cases stay the same:

```bash
export BOOKSHOP_MODEL=openai:MODEL      # with OPENAI_API_KEY. This costs money
uv run agent-evals run --runs 1
```

`langchain-openai` also works with a local server that has the same interface, such as Ollama. In this case it is free:

```bash
ollama pull qwen3:4b
export OPENAI_BASE_URL=http://localhost:11434/v1 OPENAI_API_KEY=none BOOKSHOP_MODEL=openai:qwen3:4b
```
