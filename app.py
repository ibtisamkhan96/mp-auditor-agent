import os

import gradio as gr
import anthropic
from src.agent import run_agent_stream

MODELS = ["claude-sonnet-4-6", "claude-opus-4-8"]
EXAMPLES = [
    "Audit Fe2O3. Which of its Materials Project values can I trust?",
    "Audit TiO2 and tell me exactly which polymorph I should cite for a solar application.",
    "Audit GaAs. Has it actually been made, according to the database evidence?",
    "Audit MgSiO3 and flag anything suspicious.",
]
INTRO = """
# Materials Project Auditor
Give it a material, and it investigates that material's records in the
[Materials Project](https://materialsproject.org) like a careful scientist would: suspect band
gaps, metastable polymorphs, missing fields, and whether the material has ever actually been
made. The data is fetched live from the Materials Project first, then six deterministic checks
run on it, and the model writes the verdict. Part of the **Agentic Matter** series by
[Ibtisam Ahmed Khan](https://linkedin.com/in/ibtisam-ahmed-khan).
Every question fetches fresh data from the Materials Project, analyses it, writes the report,
and discards the data. Nothing is bundled or stored between runs.
You need two free keys: an [Anthropic API key](https://console.anthropic.com) for the agent,
and a [Materials Project API key](https://materialsproject.org/api) for the live data. Both
are used only for your request and never stored.
"""


def go(api_key, mp_key, question, model):
    key = (api_key or "").strip()
    mp = (mp_key or "").strip()
    q = (question or "").strip()
    if not key.startswith("sk-"):
        yield ("Paste your Anthropic API key (it starts with sk-ant-). "
               "It is used only for this request and never stored."), ""
        return
    if not mp and not os.environ.get("MP_API_KEY"):
        yield ("Paste your Materials Project API key too: every audit fetches live data, "
               "nothing is bundled. Get a free key at materialsproject.org/api."), ""
        return
    if not q:
        yield "Type a question first, for example: Audit Fe2O3.", ""
        return
    try:
        for log, answer in run_agent_stream(q, api_key=key, model=model,
                                            mp_api_key=mp or None):
            yield log, answer
    except anthropic.AuthenticationError:
        yield "That API key was rejected. Check that it is correct and has credit.", ""
    except Exception as e:
        yield f"Something went wrong: {e}", ""


with gr.Blocks(title="Materials Project Auditor") as demo:
    gr.Markdown(INTRO)
    with gr.Row():
        api_key = gr.Textbox(label="Anthropic API key (required)", type="password",
                             placeholder="sk-ant-...", scale=2)
        mp_key = gr.Textbox(label="Materials Project API key (for live data on any formula)",
                            type="password", placeholder="your MP key", scale=2)
        model = gr.Dropdown(MODELS, value=MODELS[0], label="Model", scale=1)
    question = gr.Textbox(label="Question", lines=2, placeholder=EXAMPLES[0])
    run_btn = gr.Button("Fetch live data and run the audit", variant="primary")
    gr.Examples(examples=[[e] for e in EXAMPLES], inputs=question)
    gr.Markdown("Both keys are used only for this request and are never stored.")
    with gr.Row():
        steps = gr.Textbox(label="Agent steps (live)", lines=14, max_lines=30)
        answer = gr.Markdown(label="Audit report")
    run_btn.click(go, [api_key, mp_key, question, model], [steps, answer])

if __name__ == "__main__":
    demo.launch()
