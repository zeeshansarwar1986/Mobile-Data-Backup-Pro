"""Detailed PDF, CSV, JSON, and HTML backup, restore, and security audit report generator."""

from __future__ import annotations

import csv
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
    """Generates audit-ready PDF, CSV, JSON, and HTML reports covering all 7 report domains."""

    @staticmethod
    def build_summary_dict(
        manifest: BackupManifest,
        verification: VerificationResult | None = None,
        restore_history: list[dict[str, Any]] | None = None,
        audit_logs: dict[str, list[dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        cat_counts = Counter(item.category for item in manifest.items)
        cat_orig_bytes: dict[str, int] = {}
        cat_stored_bytes: dict[str, int] = {}
        failed_items: list[dict[str, Any]] = []

        for item in manifest.items:
            cat_orig_bytes[item.category] = cat_orig_bytes.get(item.category, 0) + item.original_size
            cat_stored_bytes[item.category] = cat_stored_bytes.get(item.category, 0) + item.stored_size
            if item.status != "ok":
                failed_items.append(
                    {
                        "relative_path": item.relative_path,
                        "category": item.category,
                        "status": item.status,
                        "error_message": item.error_message,
                    }
                )

        return {
            "generated_at": utc_now_iso(),
            "backup_summary": {
                "backup_id": manifest.backup_id,
                "status": manifest.status,
                "created_at": manifest.created_at,
                "completed_at": manifest.completed_at,
                "total_items": len(manifest.items),
                "failed_count": len(failed_items),
            },
            "device_information": manifest.device,
            "category_wise_file_report": {
                cat: {
                    "count": cat_counts[cat],
                    "original_bytes": cat_orig_bytes.get(cat, 0),
                    "stored_bytes": cat_stored_bytes.get(cat, 0),
                }
                for cat in sorted(cat_counts)
            },
            "failed_files_report": {
                "failed_items": failed_items,
                "warnings": manifest.warnings,
            },
            "storage_usage_report": {
                "total_original_bytes": manifest.total_original_bytes,
                "total_stored_bytes": manifest.total_stored_bytes,
                "encrypted": manifest.encrypted,
            },
            "restore_history": restore_history or [],
            "security_audit_report": {
                "encrypted": manifest.encrypted,
                "cipher": manifest.cipher if manifest.encrypted else "None",
                "kdf_algorithm": manifest.kdf_algorithm if manifest.encrypted else "None",
                "kdf_iterations": manifest.kdf_iterations if manifest.encrypted else 0,
                "manifest_sha256": manifest.manifest_sha256,
                "consent": manifest.consent,
                "verification": verification.to_dict() if verification else None,
                "audit_logs": audit_logs or {},
            },
            # Legacy top-level keys preserved for compatibility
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
                cat: {"count": cat_counts[cat], "bytes": cat_orig_bytes.get(cat, 0)}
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
        restore_history: list[dict[str, Any]] | None = None,
        audit_logs: dict[str, list[dict[str, Any]]] | None = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        summary = self.build_summary_dict(manifest, verification, restore_history, audit_logs)
        summary["items"] = [i.to_dict() for i in manifest.items]
        output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return output_path

    def export_csv(
        self,
        output_path: Path,
        manifest: BackupManifest,
        verification: VerificationResult | None = None,
        restore_history: list[dict[str, Any]] | None = None,
        audit_logs: dict[str, list[dict[str, Any]]] | None = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        summary = self.build_summary_dict(manifest, verification, restore_history, audit_logs)
        with output_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Section", "Key / Path", "Category / Field", "Value / Size", "Status / SHA-256"])

            # 1. Backup Summary
            bs = summary["backup_summary"]
            for k, v in bs.items():
                writer.writerow(["Backup Summary", k, "", str(v), ""])

            # 2. Device Information
            for k, v in summary["device_information"].items():
                writer.writerow(["Device Information", k, "", str(v), ""])

            # 3. Category-wise File Report & Storage Usage
            for cat, info in summary["category_wise_file_report"].items():
                writer.writerow(
                    [
                        "Category-wise File Report",
                        cat,
                        f"{info['count']} items",
                        str(info["original_bytes"]),
                        f"stored={info['stored_bytes']}",
                    ]
                )

            # 4. Failed Files & Warnings
            for ff in summary["failed_files_report"]["failed_items"]:
                writer.writerow(
                    ["Failed Files Report", ff["relative_path"], ff["category"], ff["status"], ff["error_message"]]
                )
            for w in summary["failed_files_report"]["warnings"]:
                writer.writerow(["Warnings", "warning", "", w, ""])

            # 5. Backed-Up Items
            for item in manifest.items:
                writer.writerow(
                    [
                        "Backup Items",
                        item.relative_path,
                        item.category,
                        str(item.original_size),
                        f"{item.status} | {item.sha256}",
                    ]
                )

            # 6. Restore History
            for rh in summary["restore_history"]:
                writer.writerow(
                    [
                        "Restore History",
                        rh.get("restore_id", ""),
                        rh.get("device_serial", ""),
                        f"{rh.get('restored_items', 0)}/{rh.get('total_items', 0)}",
                        "PASSED" if rh.get("passed") else "FAILED",
                    ]
                )

            # 7. Security Audit
            sec = summary["security_audit_report"]
            writer.writerow(["Security Audit", "cipher", "", sec["cipher"], sec["manifest_sha256"]])
            if verification:
                writer.writerow(["Security Audit", "verification", "", verification.summary, str(verification.passed)])
        return output_path

    def export_html(
        self,
        output_path: Path,
        manifest: BackupManifest,
        verification: VerificationResult | None = None,
        restore_history: list[dict[str, Any]] | None = None,
        audit_logs: dict[str, list[dict[str, Any]]] | None = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        summary = self.build_summary_dict(manifest, verification, restore_history, audit_logs)
        dev = manifest.device
        con = manifest.consent

        cat_rows = "\n".join(
            f"<tr><td>{html.escape(cat)}</td><td>{info['count']}</td>"
            f"<td>{_fmt_bytes(info['original_bytes'])}</td><td>{_fmt_bytes(info['stored_bytes'])}</td></tr>"
            for cat, info in summary["category_wise_file_report"].items()
        )
        failed_rows = "\n".join(
            f"<tr><td>{html.escape(ff['relative_path'])}</td><td>{html.escape(ff['category'])}</td>"
            f"<td>{html.escape(ff['error_message'])}</td></tr>"
            for ff in summary["failed_files_report"]["failed_items"]
        ) or "<tr><td colspan='3'>No failed files recorded.</td></tr>"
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
        restore_rows = "\n".join(
            f"<tr><td>{html.escape(str(r.get('restore_id', '')))}</td>"
            f"<td>{html.escape(str(r.get('started_at', '')))}</td>"
            f"<td>{r.get('restored_items', 0)}/{r.get('total_items', 0)}</td></tr>"
            for r in summary["restore_history"]
        ) or "<tr><td colspan='3'>No restore operations recorded.</td></tr>"

        doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Backup Report - {html.escape(manifest.backup_id)}</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; margin: 28px; color: #1e293b; background: #f8fafc; }}
  h1, h2 {{ color: #0f172a; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 18px; margin-bottom: 16px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 7px 10px; text-align: left; font-size: 13px; }}
  th {{ background: #f1f5f9; }}
  code {{ background: #f1f5f9; padding: 2px 5px; border-radius: 4px; }}
</style>
</head>
<body>
  <h1>Mobile Data Backup Pro — Comprehensive Report</h1>
  <div class="card">
    <h2>1. Backup Summary &amp; Storage Usage</h2>
    <p><strong>Backup ID:</strong> <code>{html.escape(manifest.backup_id)}</code> | <strong>Status:</strong> {html.escape(manifest.status)}</p>
    <p><strong>Created:</strong> {html.escape(manifest.created_at)} | <strong>Completed:</strong> {html.escape(manifest.completed_at)}</p>
    <p><strong>Total Items:</strong> {len(manifest.items)} | <strong>Original Size:</strong> {_fmt_bytes(manifest.total_original_bytes)} | <strong>Stored Size:</strong> {_fmt_bytes(manifest.total_stored_bytes)}</p>
  </div>
  <div class="card">
    <h2>2. Device Information Report</h2>
    <p><strong>Device:</strong> {html.escape(str(dev.get('manufacturer', '')))} {html.escape(str(dev.get('model', '')))} | <strong>Android:</strong> {html.escape(str(dev.get('android_version', '')))} (SDK {html.escape(str(dev.get('sdk_int', '')))})</p>
  </div>
  <div class="card">
    <h2>3. Category-wise File &amp; Storage Report</h2>
    <table>
      <tr><th>Category</th><th>Items</th><th>Original Size</th><th>Stored Size</th></tr>
      {cat_rows}
    </table>
  </div>
  <div class="card">
    <h2>4. Failed Files &amp; Warnings Report</h2>
    <table><tr><th>File</th><th>Category</th><th>Error</th></tr>{failed_rows}</table>
    {warn_html}
  </div>
  <div class="card">
    <h2>5. Restore History</h2>
    <table><tr><th>Restore ID</th><th>Started At</th><th>Items Restored</th></tr>{restore_rows}</table>
  </div>
  <div class="card">
    <h2>6. Security Audit Report</h2>
    <p><strong>Encryption:</strong> {'AES-256-GCM (PBKDF2-HMAC-SHA256)' if manifest.encrypted else 'Unencrypted'}</p>
    <p><strong>Manifest SHA-256:</strong> <code>{html.escape(manifest.manifest_sha256)}</code></p>
    <p><strong>Consent ID:</strong> <code>{html.escape(str(con.get('consent_id', '')))}</code> | <strong>Operator:</strong> {html.escape(str(con.get('operator_name', '')))}</p>
    {ver_html}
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
        restore_history: list[dict[str, Any]] | None = None,
        audit_logs: dict[str, list[dict[str, Any]]] | None = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        summary = self.build_summary_dict(manifest, verification, restore_history, audit_logs)
        styles = getSampleStyleSheet()
        doc = SimpleDocTemplate(str(output_path), pagesize=A4)
        story: list[Any] = []

        story.append(Paragraph("Mobile Data Backup Pro — Comprehensive Audit Report", styles["Title"]))
        story.append(Spacer(1, 10))

        dev = manifest.device
        con = manifest.consent
        meta_rows = [
            ["Backup ID", manifest.backup_id],
            ["Status", manifest.status],
            ["Created / Completed", f"{manifest.created_at} / {manifest.completed_at}"],
            ["Device", f"{dev.get('manufacturer', '')} {dev.get('model', '')} (Android {dev.get('android_version', '')})"],
            ["Operator & Consent ID", f"{con.get('operator_name', '')} ({con.get('consent_id', '')})"],
            ["Encryption", "AES-256-GCM (PBKDF2-HMAC-SHA256)" if manifest.encrypted else "Unencrypted"],
            ["Storage Usage", f"{len(manifest.items)} items | Orig: {_fmt_bytes(manifest.total_original_bytes)} | Stored: {_fmt_bytes(manifest.total_stored_bytes)}"],
            ["Failed Files", str(summary["backup_summary"]["failed_count"])],
            ["Manifest SHA-256", manifest.manifest_sha256[:48] + "..."],
        ]
        if verification:
            meta_rows.append(["Security Verification", verification.summary])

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
        story.append(Spacer(1, 14))

        story.append(Paragraph("Category-wise File & Storage Report", styles["Heading2"]))
        cat_rows = [["Category", "Item Count", "Original Size", "Stored Size"]]
        for cat, info in summary["category_wise_file_report"].items():
            cat_rows.append(
                [cat, str(info["count"]), _fmt_bytes(info["original_bytes"]), _fmt_bytes(info["stored_bytes"])]
            )
        ct = Table(cat_rows, colWidths=[190, 80, 110, 110])
        ct.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172338")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                ]
            )
        )
        story.append(ct)
        doc.build(story)
        return output_path
