"""Detailed HTML, PDF, and JSON backup & verification report generator."""

from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import BackupManifest, VerificationResult, utc_now_iso


def _fmt_bytes(num: int) -> str:
    val = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0:
            return f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{val:.2f} PB"


class ReportGenerator:
    """Generates audit-ready JSON, HTML, and PDF reports for backup vaults."""

    @staticmethod
    def build_summary_dict(
        manifest: BackupManifest,
        verification: VerificationResult | None = None,
    ) -> dict[str, Any]:
        cat_counts = Counter(item.category for item in manifest.items)
        cat_bytes: dict[str, int] = {}
        for item in manifest.items:
            cat_bytes[item.category] = cat_bytes.get(item.category, 0) + item.original_size

        return {
            "generated_at": utc_now_iso(),
            "backup_id": manifest.backup_id,
            "status": manifest.status,
            "created_at": manifest.created_at,
            "completed_at": manifest.completed_at,
            "encrypted": manifest.encrypted,
            "cipher": manifest.cipher if manifest.encrypted else "None",
            "manifest_sha256": manifest.manifest_sha256,
            "device": manifest.device,
            "consent": manifest.consent,
            "total_items": len(manifest.items),
            "total_original_bytes": manifest.total_original_bytes,
            "total_stored_bytes": manifest.total_stored_bytes,
            "category_breakdown": {
                cat: {"count": cat_counts[cat], "bytes": cat_bytes.get(cat, 0)}
                for cat in sorted(cat_counts)
            },
            "warnings": manifest.warnings,
            "verification": verification.to_dict() if verification else None,
        }

    def export_json(
        self,
        output_path: Path,
        manifest: BackupManifest,
        verification: VerificationResult | None = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        summary = self.build_summary_dict(manifest, verification)
        summary["items"] = [i.to_dict() for i in manifest.items]
        output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return output_path

    def export_html(
        self,
        output_path: Path,
        manifest: BackupManifest,
        verification: VerificationResult | None = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        summary = self.build_summary_dict(manifest, verification)
        dev = manifest.device
        con = manifest.consent

        cat_rows = "\n".join(
            f"<tr><td>{html.escape(cat)}</td><td>{info['count']}</td><td>{_fmt_bytes(info['bytes'])}</td></tr>"
            for cat, info in summary["category_breakdown"].items()
        )
        warn_html = (
            "<ul>" + "".join(f"<li>{html.escape(w)}</li>" for w in manifest.warnings) + "</ul>"
            if manifest.warnings
            else "<p>No warnings recorded.</p>"
        )
        ver_html = (
            f"<p><strong>Result:</strong> {'PASSED' if verification.passed else 'FAILED'} — "
            f"{html.escape(verification.summary)}</p>"
            if verification
            else "<p>Verification not yet executed for this report.</p>"
        )
        item_rows = "\n".join(
            f"<tr><td>{html.escape(i.relative_path)}</td><td>{html.escape(i.category)}</td>"
            f"<td>{html.escape(i.source_channel)}</td><td>{_fmt_bytes(i.original_size)}</td>"
            f"<td><code>{i.sha256[:16]}...</code></td></tr>"
            for i in manifest.items[:500]
        )

        doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Backup Report - {html.escape(manifest.backup_id)}</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; margin: 32px; color: #1e293b; background: #f8fafc; }}
  h1, h2 {{ color: #0f172a; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 20px; margin-bottom: 20px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; font-size: 13px; }}
  th {{ background: #f1f5f9; }}
  code {{ background: #f1f5f9; padding: 2px 5px; border-radius: 4px; }}
</style>
</head>
<body>
  <h1>Mobile Data Backup Pro — Audit &amp; Backup Report</h1>
  <div class="card">
    <h2>1. Backup Overview</h2>
    <p><strong>Backup ID:</strong> <code>{html.escape(manifest.backup_id)}</code></p>
    <p><strong>Status:</strong> {html.escape(manifest.status)}</p>
    <p><strong>Created:</strong> {html.escape(manifest.created_at)} | <strong>Completed:</strong> {html.escape(manifest.completed_at)}</p>
    <p><strong>Encryption:</strong> {'AES-256-GCM (PBKDF2-HMAC-SHA256)' if manifest.encrypted else 'Unencrypted'}</p>
    <p><strong>Manifest SHA-256:</strong> <code>{html.escape(manifest.manifest_sha256)}</code></p>
    <p><strong>Total Items:</strong> {len(manifest.items)} | <strong>Original Size:</strong> {_fmt_bytes(manifest.total_original_bytes)} | <strong>Stored Size:</strong> {_fmt_bytes(manifest.total_stored_bytes)}</p>
  </div>
  <div class="card">
    <h2>2. Device &amp; User Consent</h2>
    <p><strong>Device:</strong> {html.escape(str(dev.get('manufacturer', '')))} {html.escape(str(dev.get('model', '')))} (Serial: <code>{html.escape(str(dev.get('serial', '')))}</code>, Android {html.escape(str(dev.get('android_version', '')))})</p>
    <p><strong>Consent ID:</strong> <code>{html.escape(str(con.get('consent_id', '')))}</code> | <strong>Operator:</strong> {html.escape(str(con.get('operator_name', '')))}</p>
    <p><strong>Authorized Categories:</strong> {html.escape(', '.join(con.get('categories', [])))}</p>
  </div>
  <div class="card">
    <h2>3. Verification Status</h2>
    {ver_html}
  </div>
  <div class="card">
    <h2>4. Category Breakdown</h2>
    <table>
      <tr><th>Category</th><th>Items</th><th>Original Size</th></tr>
      {cat_rows}
    </table>
  </div>
  <div class="card">
    <h2>5. Warnings &amp; Notes</h2>
    {warn_html}
  </div>
  <div class="card">
    <h2>6. Backed-Up Items (First {min(len(manifest.items), 500)})</h2>
    <table>
      <tr><th>Relative Path</th><th>Category</th><th>Channel</th><th>Size</th><th>SHA-256</th></tr>
      {item_rows}
    </table>
  </div>
</body>
</html>"""
        output_path.write_text(doc, encoding="utf-8")
        return output_path

    def export_pdf(
        self,
        output_path: Path,
        manifest: BackupManifest,
        verification: VerificationResult | None = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        summary = self.build_summary_dict(manifest, verification)
        styles = getSampleStyleSheet()
        doc = SimpleDocTemplate(str(output_path), pagesize=A4)
        story: list[Any] = []

        story.append(Paragraph("Mobile Data Backup Pro — Backup & Audit Report", styles["Title"]))
        story.append(Spacer(1, 10))

        dev = manifest.device
        con = manifest.consent
        meta_rows = [
            ["Backup ID", manifest.backup_id],
            ["Status", manifest.status],
            ["Created / Completed", f"{manifest.created_at} / {manifest.completed_at}"],
            ["Device", f"{dev.get('manufacturer', '')} {dev.get('model', '')} ({dev.get('serial', '')})"],
            ["Android Version", str(dev.get("android_version", ""))],
            ["Operator & Consent ID", f"{con.get('operator_name', '')} ({con.get('consent_id', '')})"],
            ["Encryption", "AES-256-GCM" if manifest.encrypted else "Unencrypted"],
            ["Total Items / Size", f"{len(manifest.items)} items / {_fmt_bytes(manifest.total_original_bytes)}"],
            ["Manifest SHA-256", manifest.manifest_sha256[:48] + "..."],
        ]
        if verification:
            meta_rows.append(["Verification", verification.summary])

        t = Table(meta_rows, colWidths=[150, 340])
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(t)
        story.append(Spacer(1, 16))

        story.append(Paragraph("Category Breakdown", styles["Heading2"]))
        cat_rows = [["Category", "Item Count", "Original Size"]]
        for cat, info in summary["category_breakdown"].items():
            cat_rows.append([cat, str(info["count"]), _fmt_bytes(info["bytes"])])
        ct = Table(cat_rows, colWidths=[220, 100, 170])
        ct.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                ]
            )
        )
        story.append(ct)
        doc.build(story)
        return output_path
