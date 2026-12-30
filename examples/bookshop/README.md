# The Bookshop

This small sample product shows how to test an agent application with agent-evals. Customers of a bookshop can ask the agent about their orders and about books. The agent can also cancel an order. The tests are in an `evals/` folder, as [Getting Started](../../docs/getting-started.md#the-folder) describes.

I recommend that you start with the [notebook](walkthrough.ipynb). It starts with a bad conversation and makes a case from it. Then it changes the agent and compares the two versions. You can read the notebook and its output on GitHub.

| Path | What it contains |
| --- | --- |
| `bookshop/` | The product, with a LangChain agent, a shop in SQLite and a chat in the terminal. It does not import agent-evals |
| `evals/evals.py` | The code that connects the agent |
| `evals/mock_tools.py` | A mock of each of the three tools |
| `evals/cases/` | Six cases, and the data that they share in `setup.yaml`. Three of them have examples that test the case |
| `evals/AGENTS.md` | The instructions that a coding agent follows to write cases. `CLAUDE.md` imports it |
| `pyproject.toml` | Lists agent-evals as a development dependency |

## Run It

You must have Python 3.10 or later and [uv](https://docs.astral.sh/uv/). If you do not have uv, install the packages in `pyproject.toml` with pip. Then use the commands without `uv run`.

```bash
git clone https://github.com/noahruiz416/SPAR-agent-evals
cd SPAR-agent-evals/examples/bookshop

uv run python -m bookshop           # chat with the agent
uv run agent-evals validate --examples      # check the cases, without the agent
uv run agent-evals run              # test it
uv run jupyter lab walkthrough.ipynb
```

These commands are free, because the default model is a script that follows fixed rules.

## Use a Real Model

To test the agent with a real model, set `BOOKSHOP_MODEL` to a name that LangChain knows. The agent, the tools and the cases stay the same, so you can see how the model affects the behavior of the agent:

```bash
export BOOKSHOP_MODEL=openai:MODEL      # needs OPENAI_API_KEY and costs money
uv run agent-evals run --runs 1
```

`langchain-openai` also works with a local server that has the same interface. One example is Ollama, which is free:

```bash
ollama pull qwen3:4b
export OPENAI_BASE_URL=http://localhost:11434/v1 OPENAI_API_KEY=none BOOKSHOP_MODEL=openai:qwen3:4b
```
