import mammoth


with open("Revised_Report.docx", "rb") as handle:
    result = mammoth.convert_to_html(handle)

css = """
@page { size: A4; margin: 14mm 14mm 14mm 14mm; }
body { font-family: 'Times New Roman', serif; font-size: 10.5pt; line-height: 1.15; }
h1 { color: #1f3f5f; font-size: 16pt; margin-top: 14pt; page-break-after: avoid; }
h2 { color: #1f3f5f; font-size: 13.5pt; margin-top: 12pt; page-break-after: avoid; }
h3 { font-size: 11.5pt; page-break-after: avoid; }
p { margin: 4pt 0; }
table { border-collapse: collapse; width: 100%; font-size: 7.7pt; margin: 6pt 0; page-break-inside: avoid; }
td, th { border: 0.6pt solid #555; padding: 3pt 4pt; vertical-align: top; }
tr { page-break-inside: avoid; }
th { background-color: #e8eef5; }
img { max-width: 100%; height: auto; }
pre, code { font-family: Consolas, monospace; }
"""
full = (
    '<!DOCTYPE html><html><head><meta charset="utf-8"><style>'
    + css
    + "</style></head><body>"
    + result.value
    + "</body></html>"
)
with open("Revised_Report.html", "w", encoding="utf-8") as out:
    out.write(full)
print("html chars", len(full), "messages", len(result.messages))
