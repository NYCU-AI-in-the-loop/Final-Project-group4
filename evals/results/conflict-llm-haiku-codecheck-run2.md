# Prompt test suite — conflict-llm-haiku-codecheck-run2

- Date: 2026-12-15 · Model: claude / claude-haiku-5-5 · Repo: https://github.com/simonw/llm at `each case's merge commit` · code check
- Tokens: 142,148 in, 6,133 out (14 calls)
- **Passed 3/7**
- Replay cases (7): mean recall **0.71**, mean precision **0.86** (pass = recall ≥ 0.6); lenient precision 0.86; recall incl. 'check' files 0.79; files marked edit 1.7

| Case | Kind | Description | Result | Note | Predicted (top 5) |
|---|---|---|---|---|---|
| S1 | replay (2 files, issue) | Tool schema cleanup removes "title" keys from literal JSON values (default, const, enum, examples)

Constructing a `Tool` from a Pydantic schema removes `title` keys from literal JSON values. Schema annotation cleanup descends into `default`, `const`, `enum` and `examples`, changing the data rather than just removing schema annotations.
Reproduced on main `8b475ffdfc2d33aa86c9518baff3ac94bcea409e`, Windows, Python 3.13.5, Pydantic 2.14.3:
```python
import llm
from pydantic import BaseModel
class Record(BaseModel):
    payload: dict = {'title': 'A document', 'nested': {'title': 'Section'}, 'id': 1}
original = Record.model_json_schema()['properties']['payload']['default']
actual = llm.Tool(name='parse_document', input_schema=Record).input_schema['properties']['payload']['default']
print(original)
print(actual)
assert actual == original
```
Expected: `{'title': 'A document', 'nested': {'title': 'Section'}, 'id': 1}`.
Actual: `{'nested': {}, 'id': 1}`.
No provider call or selected LLM output is involved. #1679/#1680 address a schema property named `title`; they do not protect literal JSON data. The repair skips data-valued keywords while still traversing named child schemas in `properties`, `patternProperties`, `$defs`, `definitions`, `dependentSchemas` and legacy `dependencies`, including child names that happen to be `default`, `const`, `enum` or `examples`.
The final `tests/test_tools.py` gives 33 failed/59 passed on main and 92 passed fixed. An independent schema-location traversal plus real Pydantic/Tool checks covers 1,106 cases: 706 corrected, 400 unchanged and correct, zero regressions or remaining mismatches. Local changed-file Ruff, Black and changed-source Mypy pass; full CI is unverified. Custom schema vocabularies remain outside the reference coverage.
Found and validated with AI assistance (GPT-6.1 via OpenAI Codex). | **FAIL** | recall 0.5, precision 1.0 | `tests/test_tools.py`, `llm/utils.py`, `llm/tools.py`, `docs/tools.md`, `tests/test_tools_streaming.py` |
| S2 | replay (2 files, issue) | `llm embed` with an unknown model says no default is set, or shows a traceback

When `-m` names an embedding model that isn't installed, the error is misleading:
```
$ llm embed -m nope -c hi
Error: You need to specify an embedding model (no default model is set)
$ llm embed-multi newc data.csv -m nope
Error: You need to specify an embedding model (no default model is set)
```
A model was specified, and the problem is that it doesn't exist. The same message appears when the default embedding model is set to a model whose plugin has since been uninstalled.
Embedding into a new collection doesn't catch the error at all:
```
$ llm embed newc id1 -m nope -c hi
Traceback (most recent call last):
  ...
llm.UnknownModelError: 'Unknown model: nope'
```
`llm embed-models default nope` already reports `Error: Unknown embedding model: nope`, so these commands could use the same message. | PASS | recall 1.0, precision 1.0 | `llm/cli.py`, `tests/test_embed_cli.py`, `llm/embeddings.py`, `llm/errors.py`, `tests/test_embed.py` |
| S3 | replay (1 files, issue) | Error in llm chat due to invalid key \e[d from case conversion in key bindings (Windows 11)

## Description:
I'm encountering an error when running the llm chat command on Windows. The error appears to be related to key bindings in the pyreadline3 library, where key descriptions are converted to lowercase, causing certain keys to be unrecognized.
### Error Message:
```
Traceback (most recent call last):
  File "<frozen runpy>", line 198, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Scripts\llm.exe\__main__.py", line 7, in <module>
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Lib\site-packages\click\core.py", line 1157, in __call__
    return self.main(*args, **kwargs)
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Lib\site-packages\click\core.py", line 1078, in main
    rv = self.invoke(ctx)
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Lib\site-packages\click\core.py", line 1688, in invoke
    return _process_result(sub_ctx.command.invoke(sub_ctx))
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Lib\site-packages\click\core.py", line 1434, in invoke
    return ctx.invoke(self.callback, **ctx.params)
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Lib\site-packages\click\core.py", line 783, in invoke
    return __callback(*args, **kwargs)
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Lib\site-packages\llm\cli.py", line 346, in chat
    readline.parse_and_bind("\\e[D: backward-char")
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Lib\site-packages\pyreadline3\rlmain.py", line 114, in parse_and_bind
    self.mode._bind_key(key, func)
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Lib\site-packages\pyreadline3\modes\basemode.py", line 176, in _bind_key
    keyinfo = make_KeyPress_from_keydescr(key.lower()).tuple()
  File "C:\Users\username\AppData\Local\Programs\Python\Python312\Lib\site-packages\pyreadline3\keysyms\common.py", line 191, in make_KeyPress_from_keydescr
    raise IndexError("Not a valid key: '%s'" % keydescr)
IndexError: Not a valid key: '\e[d'
```
## Steps to Reproduce:
Install the llm package on a Windows machine.
Run the command:
```
llm chat -m gpt-4o
```
## Analysis:
The error seems to originate from the llm package attempting to bind key sequences using readline.parse_and_bind. Specifically, in llm/cli.py:
```python
readline.parse_and_bind("\\e[D: backward-char")
```
In the pyreadline3 library used on Windows, the _bind_key method in basemode.py converts the key description to lowercase:
```python
Copy code
keyinfo = make_KeyPress_from_keydescr(key.lower()).tuple()
```
This conversion changes '\e[D' to '\e[d', which is not recognized by pyreadline3, leading to the IndexError.
## Environment:
OS: Windows 11
Python Version: 3.12.7
llm Version: 0.16
pyreadline3 Version: 3.5.4
## Additional I | PASS | recall 1.0, precision 1.0 | `llm/cli.py`, `tests/test_chat.py`, `docs/usage.md` |
| S4 | replay (2 files, issue) | `llm openai endpoint add` writes unparseable YAML when the existing list is indented

`llm openai endpoint add` still breaks `extra-openai-models.yaml` when the existing list is a block list indented by two spaces. `_append_extra_model()` writes the new record at column 0, so the file no longer parses and every `llm` command that loads models fails, the same outcome the 0.37.1 changelog lists as fixed for `[]`.
At `39d3254`, Python 3.15, a fresh `LLM_USER_PATH`:
```
$ printf '  - model_id: local-a\n    model_name: llama3\n    api_base: http://localhost:11434/v1\n' > "$LLM_USER_PATH/extra-openai-models.yaml"
$ llm models \| grep local-a
OpenAI Chat: local-a
$ llm openai endpoint add http://localhost:11434/v1 -m qwen3 --id local-b
Saved local-b to .../extra-openai-models.yaml
Run a prompt with: llm -m local-b 'Hello'
$ llm models
yaml.parser.ParserError: expected '<document start>', but found '<block sequence start>'
  in ".../extra-openai-models.yaml", line 4, column 1
$ cat "$LLM_USER_PATH/extra-openai-models.yaml"
  - model_id: local-a
    model_name: llama3
    api_base: http://localhost:11434/v1
- model_id: local-b
  model_name: qwen3
  api_base: http://localhost:11434/v1
```
A file that ends with a `...` document end marker fails the same way. The `SequenceStartEvent` the flow branch already reads also carries `start_mark.column`, which would give the indent for the block case. LLM itself never writes this layout, since `yaml.safe_dump` puts a top-level list at column 0, so this only hits hand-edited files.
@simonw should `endpoint add` match the indent it finds, or refuse with a clear error and leave the file alone? I'd match it, since the docstring promises to preserve existing content. | **FAIL** | recall 0.5, precision 0.5 | `llm/cli.py`, `tests/test_openai_endpoint_add.py`, `docs/changelog.md`, `tests/test_openai_endpoint.py`, `docs/openai-models.md` |
| S5 | replay (2 files, issue) | Enable mac clipboard via pngpaste (Support unseekable attachments)

It would be so lovely if this would just work (on macos):
```
llm -m gemma3:27b "Transcribe to markdown" -a <(pngpaste -)
```
but unfortunately it doesn't (see below for the error output).
Background: pngpaste outputs what is currently on the clipboard, so pressing shift-cmd-4 and outlining an area (shortcut for "copy part of screen to clipboard as an image") and running the above command would be a pretty neat hack.
The reason for the exception is that the process substitution input file "<()"  is not seekable. My proposal: if the input file for -a is not seekable, read it into a buffer for up to 1GB, then use that buffer with bytesio.
I can make a PR if this sounds ok.
Another alternative: read and save the first bytes, use those to do the magic check, and then stream all the rest of the bytes in. If that works for all filetypes, that could even just be the default.
```
Traceback (most recent call last):
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/puremagic/main.py", line 214, in _file_details
    fin.seek(-max_foot, os.SEEK_END)
    ~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^
io.UnsupportedOperation: File or stream is not seekable.
During handling of the above exception, another exception occurred:
Traceback (most recent call last):
  File "/Users/tjl/.local/bin/llm", line 8, in <module>
    sys.exit(cli())
             ~~~^^
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/click/core.py", line 1161, in __call__
    return self.main(*args, **kwargs)
           ~~~~~~~~~^^^^^^^^^^^^^^^^^
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/click/core.py", line 1082, in main
    rv = self.invoke(ctx)
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/click/core.py", line 1695, in invoke
    sub_ctx = cmd.make_context(cmd_name, args, parent=ctx)
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/click/core.py", line 949, in make_context
    self.parse_args(ctx, args)
    ~~~~~~~~~~~~~~~^^^^^^^^^^^
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/click/core.py", line 1417, in parse_args
    value, args = param.handle_parse_result(ctx, opts, args)
                  ~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/click/core.py", line 2403, in handle_parse_result
    value = self.process_value(ctx, value)
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/click/core.py", line 2359, in process_value
    value = self.type_cast_value(ctx, value)
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/click/core.py", line 2345, in type_cast_value
    return tuple(convert(x) for x in check_iter(value))
  File "/Users/tjl/.local/pipx/venvs/llm/lib/python3.13/site-packages/click/core.py", line 2345, in <genexpr>
    return tuple(convert(x) for x in check_iter(value))
                  | PASS | recall 1.0, precision 0.5 | `llm/cli.py`, `llm/utils.py`, `llm/models.py`, `tests/test_attachments.py`, `docs/usage.md` |
| S6 | replay (2 files, issue) | Bug: Embedding store suppresses distinct content due to `content_hash` collisions

**Description:**
While reviewing the embedding workflow architecture, I identified a logic flaw in how the embedding store handles content hashing. When a collection already contains one content item and a different item resolves to the same `content_hash`, the second item is treated as a duplicate and is not stored.
**Impact:**
Because the embedding store suppresses this second write, distinct content is silently omitted from persistence and later similarity search. This results in unexpected data loss for the user, as they will be missing records they assumed were successfully embedded and stored in their collection.
**Evidence & Reproduction:**
This architectural risk was flagged during a code map analysis using UnvibeCode, which categorized it as a flaw with "strong evidence".
Upon manual validation of the code, the issue originates here:
* **File:** `llm/embeddings.py`
* **Lines:** 163–168
* **Code Snippet:**
```python
value = self._materialize(value)
content_hash = self.content_hash(value)
if self.db["embeddings"].count_where(
    "content_hash = ? and collection_id = ?", [content_hash, self.id]
):
    return
```
**Proposed Solution:**
To prevent distinct items from being omitted, the storage logic needs a mechanism to handle `content_hash` collisions gracefully. Potential solutions include:
1. Appending a secondary unique identifier (like a UUID or timestamp) to the hash.
2. Implementing a collision check that compares the actual content string, not just the hash, before rejecting the write as a duplicate.
---
4. **Attach your evidence:** Before clicking "Submit new issue", drag and drop your UnvibeCode risk report screenshot (the one showing the "llm business flaw report") into the bottom of the GitHub text box. | **FAIL** | recall 0.5, precision 1.0 | `llm/embeddings.py`, `llm/embeddings_migrations.py`, `tests/test_embed.py`, `tests/test_embed_cli.py`, `docs/embeddings/storage.md` |
| S7 | replay (2 files, issue) | Response.reply() skips conversation tool callbacks when auto-executing tools

### What happens?
A `Response` returned from `conversation.prompt()` carries the conversation's `before_call` and `after_call` callbacks. When a pending tool call is continued with `response.reply()`, both sync and async implementations automatically execute the tool without forwarding those callbacks. The follow-up response also drops them, so later `reply()` rounds lose them too.
With a `before_call` that raises `llm.CancelToolCall` for one tool, `response.reply()` still runs that tool's implementation. The callback is not invoked, and the rejected tool's side effect occurs. `Conversation.chain()` does invoke the same callbacks and cancels the call.
### Expected behavior
Automatic tool execution from `Response.reply()` should use the callbacks already attached to the originating response and retain them on the returned response for subsequent reply rounds.
### Reproduction
This is reproducible offline with a mock model. The regression tests exercise sync and async responses, a rejected and permitted tool in the first round, and a permitted tool in the second reply round. No provider credentials or network access are required. | **FAIL** | recall 0.5, precision 1.0 | `llm/models.py`, `tests/test_tools.py`, `tests/test_chain_callbacks.py`, `llm/tools.py`, `llm/__init__.py` |

S1 missed: `llm/models.py`

S4 missed: `llm/default_plugins/openai_models.py`

S7 missed: `tests/test_parts.py`
