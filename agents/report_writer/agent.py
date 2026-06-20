"""
agents/report_writer/agent.py
==============================
Report Writer Agent.
- Ne calcule PAS : il raconte à partir de résultats structurés (JSON)
- Google Gemini API pour génération narrative (tier gratuit)
- Jinja2 pour structure fixe (sections, tableaux)
- Output : Markdown + PDF (WeasyPrint)
- Versioning prompt dans MLflow
"""

from __future__ import annotations
import logging
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from groq import Groq
from jinja2 import Environment, FileSystemLoader, select_autoescape

from contracts.schemas import (
    AgentStatus,
    AnomalyOutput,
    DQOutput,
    ForecastOutput,
    ReportOutput,
    ReportSection,
    ReportStatus,
    RunContext,
)

logger = logging.getLogger(__name__)

PROMPT_VERSION = "report-prompt-v1.2"
MODEL_USED     = "llama-3.3-70b-versatile"

# ─────────────────────────────────────────────
# Prompt templates
# ─────────────────────────────────────────────

SYSTEM_PROMPT = """
You are a senior quantitative analyst at a CIB (Corporate & Investment Bank).
You write concise, precise, and actionable risk reports.
Rules:
- No hallucination: only use the data provided in the JSON context
- Always structure with: What Changed | Why | Risk Assessment | Required Actions
- Use professional financial terminology
- Flag CRITICAL anomalies prominently
- Keep sections under 200 words each
- Numbers: 4 decimal places for rates/prices, 2 for percentages
- Dates: YYYY-MM-DD format
""".strip()

SECTION_PROMPTS = {
    "executive_summary": """
Given this run context and outputs, write a 3-5 sentence executive summary.
Highlight the most important finding (highest severity anomaly or worst forecast metric).
Context: {context_json}
""",
    "data_quality": """
Write a concise Data Quality section (max 150 words) based on these DQ results.
Mention: quality score, number of issues, most critical issues.
DQ Results: {dq_json}
""",
    "anomalies": """
Write an Anomaly Analysis section based on these detected anomalies.
For each HIGH/CRITICAL anomaly: what series, what date, what happened, what action.
Anomalies: {anomaly_json}
""",
    "forecast": """
Write a Forecast section based on these predictions and metrics.
Include: key forecast values (p50 for horizon), model performance (MAE, coverage), confidence.
Forecast: {forecast_json}
""",
    "required_actions": """
Based on ALL the context below, list 2-5 concrete required actions ranked by urgency.
Format each as: [URGENCY] - Action description - Owner (Risk/IT/Front Office/Quant)
Full context: {context_json}
""",
}


# ─────────────────────────────────────────────
# LLM Section Generator
# ─────────────────────────────────────────────

class LLMSectionGenerator:
    def __init__(self, api_key: Optional[str] = None, model: str = MODEL_USED):
        api_key     = api_key or os.environ["GROQ_API_KEY"]
        self.client = Groq(api_key=api_key)
        self.model  = model

    def generate(self, section_name: str, prompt: str) -> tuple[str, int]:
        """Returns (content, tokens_used). Retries on 429 rate limit."""
        for attempt in range(3):
            try:
                response = self.client.chat.completions.create(
                    model      = self.model,
                    max_tokens = 600,
                    messages   = [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user",   "content": prompt},
                    ],
                )
                content     = response.choices[0].message.content
                tokens_used = response.usage.total_tokens
                logger.info(f"[Report] Section '{section_name}' → {tokens_used} tokens")
                return content, tokens_used
            except Exception as e:
                if "429" in str(e) and attempt < 2:
                    wait = 10 * (attempt + 1)
                    logger.warning(f"[Report] Rate limit on '{section_name}', retry in {wait}s...")
                    time.sleep(wait)
                else:
                    logger.error(f"[Report] LLM generation failed for '{section_name}': {e}")
                    return f"[Generation failed: {e}]", 0


# ─────────────────────────────────────────────
# Report Writer Agent
# ─────────────────────────────────────────────

class ReportWriterAgent:
    """
    Usage:
        agent = ReportWriterAgent()
        output = agent.run(ctx, dq_output, anomaly_output, forecast_output)
    """

    def __init__(
        self,
        api_key:       Optional[str] = None,
        output_dir:    str = "reports/",
        template_dir:  str = "agents/report_writer/templates/",
    ):
        self.llm        = LLMSectionGenerator(api_key=api_key)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.jinja_env  = Environment(
            loader       = FileSystemLoader(template_dir),
            autoescape   = select_autoescape(["html"]),
        )

    def run(
        self,
        ctx:      RunContext,
        dq:       Optional[DQOutput]       = None,
        anomaly:  Optional[AnomalyOutput]  = None,
        forecast: Optional[ForecastOutput] = None,
    ) -> ReportOutput:
        import json

        # Build context JSON for prompts
        context_data = {
            "run_id":    ctx.run_id,
            "run_date":  str(ctx.run_date),
            "perimeter": ctx.perimeter,
        }
        dq_data       = dq.model_dump()       if dq       else {}
        anomaly_data  = anomaly.model_dump()  if anomaly  else {}
        forecast_data = forecast.model_dump() if forecast else {}

        full_context = {**context_data, "dq": dq_data, "anomaly": anomaly_data, "forecast": forecast_data}
        context_json = json.dumps(full_context, default=str, indent=2)

        sections: list[ReportSection] = []
        total_tokens = 0

        # ── Generate each section ────────────────────────────
        sections_config = [
            ("executive_summary", "Executive Summary", SECTION_PROMPTS["executive_summary"].format(
                context_json=context_json)),
            ("data_quality", "Data Quality", SECTION_PROMPTS["data_quality"].format(
                dq_json=json.dumps(dq_data, default=str))),
            ("anomalies", "Anomaly Analysis", SECTION_PROMPTS["anomalies"].format(
                anomaly_json=json.dumps(anomaly_data, default=str))),
            ("forecast", "Forecast", SECTION_PROMPTS["forecast"].format(
                forecast_json=json.dumps(forecast_data, default=str))),
            ("required_actions", "Required Actions", SECTION_PROMPTS["required_actions"].format(
                context_json=context_json)),
        ]

        for section_type, section_title, prompt in sections_config:
            content, tokens = self.llm.generate(section_type, prompt)
            total_tokens   += tokens
            sections.append(ReportSection(
                title        = section_title,
                content      = content,
                section_type = section_type,
            ))

        # ── Render Markdown ───────────────────────────────────
        md_path = self._render_markdown(ctx, sections)

        # ── Try PDF render ────────────────────────────────────
        pdf_path = self._render_pdf(md_path, ctx.run_id)

        artifact_path = str(pdf_path) if pdf_path else str(md_path)

        logger.info(f"[Report] Run={ctx.run_id} | Sections={len(sections)} | "
                    f"Tokens={total_tokens} | Artifact={artifact_path}")

        return ReportOutput(
            run_id         = ctx.run_id,
            status         = ReportStatus.DRAFT,
            sections       = sections,
            artifact_path  = artifact_path,
            prompt_version = PROMPT_VERSION,
            model_used     = MODEL_USED,
            tokens_used    = total_tokens,
        )

    def _render_markdown(self, ctx: RunContext, sections: list[ReportSection]) -> Path:
        md_content = f"# CIB FLOW Report — {ctx.perimeter}\n"
        md_content += f"**Run ID:** `{ctx.run_id}` | **Date:** {ctx.run_date}\n\n"
        md_content += f"> ⚠️ Status: **DRAFT** — Pending compliance review\n\n---\n\n"

        for section in sections:
            md_content += f"## {section.title}\n\n{section.content}\n\n---\n\n"

        md_content += f"\n*Generated at {datetime.utcnow().isoformat()} UTC by CIB FLOW Multi-Agent System*\n"

        path = self.output_dir / f"{ctx.run_id}_report.md"
        path.write_text(md_content, encoding="utf-8")
        logger.info(f"[Report] Markdown saved → {path}")
        return path

    def _render_pdf(self, md_path: Path, run_id: str) -> Optional[Path]:
        """Converts Markdown → HTML → PDF via WeasyPrint. Optional."""
        try:
            import markdown as md_lib
            from weasyprint import HTML

            html_content = md_lib.markdown(md_path.read_text(encoding="utf-8"),
                                           extensions=["tables", "fenced_code"])
            styled_html = f"""
            <html><head><style>
                body {{ font-family: 'Helvetica', sans-serif; margin: 40px; color: #333; }}
                h1   {{ color: #1a237e; border-bottom: 2px solid #1a237e; }}
                h2   {{ color: #283593; margin-top: 30px; }}
                table{{ border-collapse: collapse; width: 100%; }}
                th,td{{ border: 1px solid #ccc; padding: 8px; text-align: left; }}
                th   {{ background-color: #e8eaf6; }}
                blockquote {{ background: #fff3e0; border-left: 4px solid #ff9800;
                              padding: 10px; margin: 10px 0; }}
                code {{ background: #f5f5f5; padding: 2px 4px; border-radius: 3px; }}
            </style></head><body>{html_content}</body></html>
            """
            pdf_path = self.output_dir / f"{run_id}_report.pdf"
            HTML(string=styled_html).write_pdf(str(pdf_path))
            logger.info(f"[Report] PDF saved → {pdf_path}")
            return pdf_path
        except Exception as e:
            logger.warning(f"[Report] PDF generation skipped: {e}")
            return None
