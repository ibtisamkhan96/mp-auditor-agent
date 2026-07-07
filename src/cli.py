"""CLI for the Materials Project Auditor.

Deterministic checks only (needs a free MP_API_KEY, no Anthropic key):
    python -m src.cli --audit Fe2O3

Full agent (needs ANTHROPIC_API_KEY and MP_API_KEY):
    python -m src.cli --ask "Audit Fe2O3 and tell me which values I can trust"
    python -m src.cli --ask "Audit TiO2" --report audit_tio2.docx

Every run fetches live data from the Materials Project, holds it in memory for that run only,
and discards it afterwards. Nothing is stored.
"""

import argparse
import os
import sys


def main():
    ap = argparse.ArgumentParser(description="Materials Project Auditor (live data, nothing stored)")
    ap.add_argument("--audit", metavar="FORMULA",
                    help="fetch live MP data and run the deterministic audit checks (needs MP_API_KEY)")
    ap.add_argument("--ask", metavar="QUESTION",
                    help="run the full agent (needs ANTHROPIC_API_KEY and MP_API_KEY)")
    ap.add_argument("--report", metavar="OUT.docx", help="also export the agent's answer to a Word report")
    ap.add_argument("--model", default=None, help="override the model id")
    args = ap.parse_args()

    if args.audit:
        if not os.environ.get("MP_API_KEY"):
            sys.exit("MP_API_KEY is not set. Every audit fetches live Materials Project data; "
                     "get a free key at materialsproject.org.")
        from .audit import AuditEngine
        engine = AuditEngine()
        result = engine.audit(args.audit)
        print(engine.format_text(result))
        return

    if args.ask:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit("ANTHROPIC_API_KEY is not set. For the checks alone, use --audit FORMULA.")
        if not os.environ.get("MP_API_KEY"):
            sys.exit("MP_API_KEY is not set. Every audit fetches live Materials Project data; "
                     "get a free key at materialsproject.org.")
        from .agent import run_agent
        answer, _ = run_agent(args.ask, model=args.model)
        print("\n" + "=" * 70 + "\n")
        print(answer)
        if args.report and answer:
            from .report import markdown_to_docx
            path = markdown_to_docx(answer, args.report)
            print(f"\nReport saved to {path}")
        return

    ap.print_help()


if __name__ == "__main__":
    main()
