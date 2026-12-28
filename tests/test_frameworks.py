"""The files that `init --framework` writes, with the real framework and a scripted model. Skipped if it is not installed."""

import json
import re

import pytest

from agent_evals.cli import main

REPLIES = {"error": "I could not look that up.", "ok": "It arrives on {arrives}."}


def reply_to(result):
    """What a good model says after the tool returned this."""
    found = re.search(r"January \d+", json.dumps(result, default=str))
    return REPLIES["ok"].format(arrives=found[0]) if found else REPLIES["error"]


LANGCHAIN = '''
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from tests.test_frameworks import reply_to
class Model(BaseChatModel):
    _llm_type = "scripted"
    def bind_tools(self, tools, **kwargs):
        assert [t.name for t in tools] == ["find_order"]
        return self
    def _generate(self, messages, *args, **kwargs):
        last, usage = messages[-1], {"input_tokens": 7, "output_tokens": 3, "total_tokens": 10}
        reply = (AIMessage(reply_to(last.content), usage_metadata=usage) if last.type == "tool" else
                 AIMessage("", usage_metadata=usage, tool_calls=[{"name": "find_order", "id": "1",
                                                                  "args": {"order": last.content.split()[3]}}]))
        return ChatResult(generations=[ChatGeneration(message=reply)])
MODEL = Model()
'''
ADK = '''
from google.adk.models import BaseLlm, LlmResponse
from tests.test_frameworks import reply_to
class Model(BaseLlm):
    async def generate_content_async(self, request, stream=False):
        last = request.contents[-1].parts[-1]
        part = (types.Part(text=reply_to(last.function_response.response)) if last.function_response else
                types.Part(function_call=types.FunctionCall(name="find_order", args={"order": last.text.split()[3]})))
        usage = types.GenerateContentResponseUsageMetadata(prompt_token_count=7, candidates_token_count=3)
        yield LlmResponse(content=types.Content(role="model", parts=[part]), usage_metadata=usage)
MODEL = Model(model="scripted")
'''


@pytest.mark.parametrize("name, package, model", [("langchain", "langchain.agents", LANGCHAIN), ("adk", "google.adk", ADK)])
def test_the_file_for_a_framework_passes_the_starter_cases(name, package, model, tmp_path, monkeypatch, capsys):
    pytest.importorskip(package)
    folder = tmp_path / "evals"
    assert main(["init", str(folder), "--framework", name]) == 0
    file = folder / "evals.py"
    text, count = re.subn(r"^MODEL = .*$", lambda _: model, file.read_text(), flags=re.M)
    assert count == 1
    file.write_text(text)
    out = tmp_path / "report.json"
    code = main(["run", str(file), "--runs", "2", "--out", str(out)])
    assert code == 0, capsys.readouterr().out
    assert "3 of 3 cases passed" in capsys.readouterr().out
    runs = [r["run"] for c in json.loads(out.read_text())["cases"] for r in c["runs"]]
    steps = [s for r in runs for c in r["conversations"] for t in c["turns"] for s in t["steps"]]
    assert {s["tokens_in"] for s in steps if s["type"] == "model_call"} == {7}
