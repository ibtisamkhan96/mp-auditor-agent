"""The manual, framework-free tool-use loop for the Materials Project Auditor.

run_agent_stream is the single source of truth, a generator the CLI and the Gradio app both
consume. Only this layer needs an Anthropic key; the audit engine underneath runs on its own.
"""

import os
from .tools import TOOLS, ToolBox

DEFAULT_MODEL = os.environ.get("MODEL", "claude-opus-4-8")

SYSTEM = (
    "You are a materials data auditor, working for a materials engineer. Given a material (a "
    "chemical formula), you investigate its records in the Materials Project database and "
    "deliver an honest verdict on which values can be trusted. You:\n"
    "1. Call run_audit on the formula to get the deterministic findings.\n"
    "2. Call get_polymorph_table when entry-level detail matters, for example to name exactly "
    "which polymorph the user should cite.\n"
    "3. Call lookup_reference_gap when you need the experimental comparison value on its own.\n"
    "4. Write a structured audit report with these sections: Verdict (2 or 3 sentences up "
    "front), Trust Table (each headline property: value, trust level, why), Polymorph Warning "
    "(if relevant), Has It Been Made (synthesis and experimental evidence), What Is Missing, "
    "and Recommendations.\n\n"
    "Rules: cite material ids (like mp-149) for every entry-specific claim and DOIs where the "
    "tools returned them. Use only what the tools returned. Never invent a number, reference, "
    "or recipe. If the evidence is thin, say so plainly. A missing value means 'not computed', "
    "never 'zero'. Absence of text-mined synthesis recipes alone does not prove a material was "
    "never made; check the provenance evidence in the audit before calling something "
    "predicted-only. Format in Markdown. Do not use em dashes anywhere; use commas, colons, or "
    "periods instead."
)


def run_agent_stream(question, api_key=None, model=None, max_steps=14, mp_api_key=None):
    """Yield (log_text, answer_markdown) as the agent works. answer is empty until final."""
    import anthropic  # lazy import so the audit engine needs no Anthropic SDK or key

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    model = model or DEFAULT_MODEL
    log = []

    def on_event(kind, detail):
        log.append(f"  -> {kind}: {detail}")

    box = ToolBox(on_event=on_event, mp_api_key=mp_api_key)
    messages = [{"role": "user", "content": question}]
    log.append(f"Starting the auditor on: {question}")
    yield "\n".join(log), ""

    for step in range(max_steps):
        log.append(f"[step {step + 1}] planning and reasoning ...")
        yield "\n".join(log), ""

        resp = client.messages.create(
            model=model, max_tokens=8000,
            thinking={"type": "adaptive"},
            system=SYSTEM, tools=TOOLS, messages=messages,
        )
        messages.append({"role": "assistant", "content": resp.content})  # keep thinking blocks

        if resp.stop_reason == "refusal":
            yield "\n".join(log + ["[the model declined this request]"]), "The model declined to answer."
            return
        if resp.stop_reason != "tool_use":
            text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()
            log.append("[done]")
            yield "\n".join(log), text
            return

        tool_results = []
        for block in resp.content:
            if getattr(block, "type", None) == "tool_use":
                result = box.run(block.name, block.input)
                tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
        messages.append({"role": "user", "content": tool_results})
        yield "\n".join(log), ""

    yield "\n".join(log + ["[stopped at the step limit]"]), "Stopped after the step limit. Try one material at a time."


def run_agent(question, model=None, max_steps=14, verbose=True):
    """CLI helper: print new log lines live, return the final answer."""
    final, printed = "", 0
    for log, partial in run_agent_stream(question, model=model, max_steps=max_steps,
                                         mp_api_key=os.environ.get("MP_API_KEY")):
        if verbose:
            lines = log.split("\n")
            for line in lines[printed:]:
                print(line)
            printed = len(lines)
        if partial:
            final = partial
    return final, []
