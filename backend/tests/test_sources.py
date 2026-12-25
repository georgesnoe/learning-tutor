from io import BytesIO

import pytest
from docx import Document as WordDocument
from fastapi import HTTPException
from openpyxl import Workbook
from PIL import Image
from pptx import Presentation

from app.services.source_service import _validate_file, extract_file_text


def test_extracts_plain_text() -> None:
  assert extract_file_text(b"Learning Tutor", "txt") == "Learning Tutor"


def test_extracts_docx_text_and_tables() -> None:
  document = WordDocument()
  document.add_paragraph("A paragraph")
  table = document.add_table(rows=1, cols=2)
  table.cell(0, 0).text = "Cell A"
  table.cell(0, 1).text = "Cell B"
  output = BytesIO()
  document.save(output)

  text = extract_file_text(output.getvalue(), "docx")
  assert "A paragraph" in text
  assert "Cell A | Cell B" in text


def test_extracts_pptx_text() -> None:
  presentation = Presentation()
  slide = presentation.slides.add_slide(presentation.slide_layouts[5])
  slide.shapes.title.text = "Slide title"
  output = BytesIO()
  presentation.save(output)

  assert "Slide title" in extract_file_text(output.getvalue(), "pptx")


def test_extracts_xlsx_values() -> None:
  workbook = Workbook()
  sheet = workbook.active
  sheet.title = "Revision"
  sheet.append(["Topic", "Score"])
  sheet.append(["Biology", 95])
  output = BytesIO()
  workbook.save(output)

  text = extract_file_text(output.getvalue(), "xlsx")
  assert "[Revision]" in text
  assert "Topic | Score" in text
  assert "Biology | 95" in text


def test_validates_png_but_marks_it_as_non_text() -> None:
  output = BytesIO()
  Image.new("RGB", (2, 2), "white").save(output, format="PNG")
  content = output.getvalue()

  _validate_file(content, ".png")
  assert extract_file_text(content, "png") == ""


def test_rejects_mismatched_file_signature() -> None:
  with pytest.raises(HTTPException) as error:
    _validate_file(b"not a pdf", ".pdf")
  assert error.value.status_code == 422


def test_validates_jpg_but_marks_it_as_non_text() -> None:
  output = BytesIO()
  Image.new("RGB", (2, 2), "white").save(output, format="JPEG")
  content = output.getvalue()

  _validate_file(content, ".jpg")
  assert extract_file_text(content, "jpg") == ""
