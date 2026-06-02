"""
Generate a minimal two-page test PDF for the discharge-agent pipeline.
Requires: pip install reportlab
"""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

PAGE_1 = """
<b>ADMISSION NOTE</b><br/>
<br/>
Date of Admission: 26/02/2026<br/>
Patient: Test Patient, 45 years old, Male<br/>
<br/>
<b>Presenting Complaint:</b><br/>
Patient presented with polyuria, polydipsia, and vomiting for 2 days.<br/>
<br/>
<b>Diagnosis:</b> DKA (Diabetic Ketoacidosis)<br/>
<br/>
<b>Medications on Admission:</b><br/>
INJ INSULIN 10 units SC TDS<br/>
INJ PANTOP 40mg IV OD<br/>
INJ EMESET 4mg IV TDS<br/>
<br/>
<b>Allergies:</b> No known drug allergies.<br/>
<br/>
<b>Hospital Course:</b><br/>
Patient was admitted to the ICU and started on IV fluids and insulin infusion.
Blood sugars were monitored hourly. Ketones cleared by day 2.
Patient was stepped down to the ward on day 3 and transitioned to subcutaneous insulin.
Oral intake resumed on day 4 with no further vomiting.
"""

PAGE_2 = """
<b>DISCHARGE SUMMARY</b><br/>
<br/>
Date of Discharge: 01/03/2026<br/>
<br/>
<b>Discharge Diagnosis:</b> Gastroenteritis<br/>
<br/>
<b>Secondary Diagnoses:</b> T2DM, B/L lower limb oedema<br/>
<br/>
<b>Discharge Medications:</b><br/>
TAB PANTOP 40mg OD 14 days<br/>
TAB EMESET 4mg TDS 5 days<br/>
(Note: INJ INSULIN not continued — patient discharged on diet control)<br/>
<br/>
<b>Pending Results:</b><br/>
HbA1c result awaited — follow up with GP.<br/>
<br/>
<b>Discharge Condition:</b> Stable, ambulating independently.<br/>
<br/>
<b>Follow-up:</b><br/>
Review after 1 week with GP. Return to ED if symptoms worsen.<br/>
<br/>
<b>Clinician:</b> Dr. Test Clinician, MBBS MD<br/>
"""


def create_test_pdf(out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)

    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    body.leading = 16

    doc = SimpleDocTemplate(str(out_path), pagesize=A4)
    story = []

    for page_text in (PAGE_1, PAGE_2):
        for line in page_text.strip().split("<br/>"):
            cleaned = line.strip()
            if cleaned:
                story.append(Paragraph(cleaned, body))
                story.append(Spacer(1, 4))
        # Force a page break between pages
        from reportlab.platypus import PageBreak
        story.append(PageBreak())

    doc.build(story)
    print(f"Test PDF created: {out_path}")


if __name__ == "__main__":
    create_test_pdf(Path("data/patients/test_patient/test_notes.pdf"))
