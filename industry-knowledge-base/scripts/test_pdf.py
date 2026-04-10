from docling.document_converter import DocumentConverter

converter = DocumentConverter()
result = converter.convert("data_raw/test.pdf")

markdown = result.document.export_to_markdown()

with open("data_clean/test.md", "w", encoding="utf-8") as f:
    f.write(markdown)

print("转换完成")