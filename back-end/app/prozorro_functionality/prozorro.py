import asyncio
import io
import logging
import os
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List

import docx
import fitz
import ocrmypdf
import requests
from fastapi import HTTPException

from app.services.llm_validator import extract_items_from_text

logger = logging.getLogger(__name__)

BASE_URL = 'https://public.api.openprocurement.org/api/2.5'


def get_contract(contract_id):
    url = f'{BASE_URL}/tenders/{contract_id}'

    try:
        response = requests.get(url)
        response.raise_for_status()
        return response.json().get("data", {})
    except requests.HTTPError as err:
        raise HTTPException(status_code=response.status_code, detail=f"Error: {err}")


_SUPPORTED_FORMATS = {
    'application/pdf': 'pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx',
    'application/msword': 'doc',
}


def get_document_urls(documents):
    """Return list of (url, doc_type) tuples for supported public documents."""
    result = []
    for doc in documents:
        if doc.get('confidentiality') != 'public':
            continue
        fmt = doc.get('format', '')
        doc_type = _SUPPORTED_FORMATS.get(fmt)
        if doc_type:
            result.append((doc.get('url'), doc_type))
    if not result:
        raise Exception("There are no supported documents attached to tender!")
    return result


def ocr_pdf(input_file: str, output_file: str, lang: str = "ukr+eng"):
    """Run OCR on a single PDF file, writing the result to output_file."""
    # input/output are positional: since ocrmypdf 17 the first parameter is `input_file_or_options`
    ocrmypdf.ocr(
        input_file,
        output_file,
        language=lang,
        tesseract_pagesegmode=3,
        tesseract_oem=1,
        force_ocr=True,
        output_type="pdf",
        deskew=True,
        rotate_pages=True,
        pdf_renderer="hocr",
    )


def _is_scanned_page(page) -> bool:
    """Determine if a PDF page is a scanned image (needs OCR) vs text-based.

    Uses fitz block analysis: if text blocks cover >5% of the page area,
    the page has a usable text layer and OCR can be skipped.
    """
    page_area = page.rect.width * page.rect.height
    if page_area <= 0:
        return True

    blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]

    text_area = 0
    image_area = 0

    for block in blocks:
        bx0 = block.get("bbox", (0, 0, 0, 0))
        block_area = abs((bx0[2] - bx0[0]) * (bx0[3] - bx0[1]))

        if block.get("type") == 0:  # text block
            # Check if the block actually has meaningful text
            has_text = False
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if span.get("text", "").strip():
                        has_text = True
                        break
                if has_text:
                    break
            if has_text:
                text_area += block_area
        elif block.get("type") == 1:  # image block
            image_area += block_area

    text_coverage = text_area / page_area

    # If text blocks cover more than 5% of the page, it's a text PDF
    if text_coverage > 0.05:
        return False

    # If the page is mostly images, it's likely a scan
    return True


def _extract_text_from_page(page_bytes: bytes, page_num: int, work_dir: str) -> str:
    """Extract text from a single PDF page. Uses smart detection to skip OCR for text PDFs."""
    doc = fitz.open(stream=page_bytes, filetype="pdf")
    page = doc[0]

    # Smart detection: check if page has enough text blocks
    if not _is_scanned_page(page):
        text = page.get_text()
        doc.close()
        if len(text.strip()) > 50:
            logger.info(f"Page {page_num}: text-based PDF, OCR skipped ({len(text)} chars)")
            return text

    # Fallback: try basic text extraction
    text = page.get_text()
    doc.close()

    if len(text.strip()) > 100:
        return text

    # Text layer is sparse — run OCR
    logger.info(f"Page {page_num}: scanned page detected, running OCR")
    page_path = os.path.join(work_dir, f"page_{page_num}.pdf")
    ocr_path = os.path.join(work_dir, f"page_{page_num}_ocred.pdf")

    with open(page_path, "wb") as f:
        f.write(page_bytes)

    try:
        ocr_pdf(page_path, ocr_path)
        ocr_doc = fitz.open(ocr_path)
        ocr_text = ocr_doc[0].get_text()
        ocr_doc.close()
        return ocr_text if ocr_text.strip() else text
    except Exception as e:
        logger.warning(f"OCR failed for page {page_num}: {e}")
        return text


async def _extract_text_all_pages(pdf_content: bytes) -> str:
    """Extract text from all pages of a PDF in parallel (OCR only when needed)."""
    doc = fitz.open(stream=pdf_content, filetype="pdf")

    # Split into per-page byte buffers in memory
    page_buffers = []
    for i in range(len(doc)):
        single = fitz.open()
        single.insert_pdf(doc, from_page=i, to_page=i)
        page_buffers.append(single.tobytes())
        single.close()
    doc.close()

    work_dir = tempfile.mkdtemp(prefix="pyman_pdf_")
    try:
        tasks = [
            asyncio.to_thread(_extract_text_from_page, buf, i, work_dir)
            for i, buf in enumerate(page_buffers)
        ]
        results = await asyncio.gather(*tasks)
        return "\n".join(results)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


async def extract_documents_text(document_refs: List[tuple]) -> str:
    """Download PDFs/DOCX/DOC and return their combined text (OCR only where a page is a scan).

    document_refs: list of (url, doc_type) where doc_type is 'pdf', 'docx', or 'doc'.
    Raises if no document yielded any text.
    """
    all_text = []
    for url, doc_type in document_refs:
        try:
            response = requests.get(url)
            response.raise_for_status()
            if doc_type == 'pdf':
                text = await _extract_text_all_pages(response.content)
            elif doc_type == 'docx':
                text = extract_text_from_docx(response.content)
            elif doc_type == 'doc':
                pdf_bytes = await asyncio.to_thread(convert_doc_to_pdf, response.content)
                text = await _extract_text_all_pages(pdf_bytes)
            else:
                continue
            if text.strip():
                all_text.append(text)
        except Exception as e:
            logger.error(f"Failed to process {doc_type} from {url}: {e}")

    if not all_text:
        raise Exception("Could not extract text from any document!")

    return "\n\n".join(all_text)


async def parse_documents(document_refs: List[tuple]) -> List[Dict[str, Any]]:
    """Extract the text of the documents and use the LLM to extract items from it."""
    combined_text = await extract_documents_text(document_refs)
    items = await extract_items_from_text(combined_text)

    if items is None:
        raise Exception("LLM failed to extract items from document text")

    return items


def convert_doc_to_pdf(doc_content: bytes) -> bytes:
    """Convert a legacy .doc file to PDF bytes via LibreOffice headless.

    Raises an exception if soffice is unavailable or conversion fails.
    """
    work_dir = tempfile.mkdtemp(prefix="pyman_doc_")
    try:
        src = os.path.join(work_dir, "input.doc")
        with open(src, "wb") as f:
            f.write(doc_content)

        result = subprocess.run(
            [
                "soffice",
                "--headless",
                "--convert-to", "pdf",
                "--outdir", work_dir,
                src,
            ],
            capture_output=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise Exception(
                f"LibreOffice conversion failed (code {result.returncode}): "
                f"{result.stderr.decode('utf-8', errors='ignore')[:300]}"
            )

        pdf_path = os.path.join(work_dir, "input.pdf")
        if not os.path.exists(pdf_path):
            raise Exception("LibreOffice did not produce a PDF output")

        with open(pdf_path, "rb") as f:
            return f.read()
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


CONTRACT_STATUSES_WITH_PRICES = ("active", "pending")
# The highest VAT rate in Ukraine is 20 %; a contract factor above this (with a small allowance for rounding) is a data error
MAX_VAT_FACTOR = 1.21


def contract_vat_basis(item_vat_included, contract_value: dict):
    """How to bring a contract item price to the price the state actually pays (E1.8). Returns (basis, factor).

    * the price already includes VAT ........................ ("included", None)
    * the price is without VAT and the contract value has ``amountNet``:
        amount > amountNet: the supplier charges VAT; factor = amount / amountNet, taken from the contract
        amount == amountNet: the supplier is not a VAT payer, nothing is added ... ("no_vat_payer", 1.0)
    * the price is without VAT and ``amountNet`` is missing, or the amounts are inconsistent (amount < amountNet,
      amount / amountNet > 1.21): a data error ........... ("unknown", None)
    """
    if item_vat_included is True:
        return "included", None
    if item_vat_included is None:
        return "unknown", None
    contract_value = contract_value or {}
    amount, net = contract_value.get("amount"), contract_value.get("amountNet")
    if not isinstance(amount, (int, float)) or not isinstance(net, (int, float)) or amount <= 0 or net <= 0:
        return "unknown", None
    if amount < net - 0.005 or amount / net > MAX_VAT_FACTOR:
        return "unknown", None  # a data error (a net amount above the gross one, or more than the highest VAT rate): never multiply
    if amount - net > 0.005:
        return "contract_factor", amount / net
    return "no_vat_payer", 1.0


def get_contract_item_prices(tender: dict) -> dict:
    """Unit prices of the tender's items from its contracts: {item id: {price, vat_included, vat_basis, vat_factor}}.

    The tender of a catalogue procedure (priceQuotation) has no unit price, the contract has it in
    items[].unit.value; contract items keep the id of the tender items. Cancelled and terminated contracts are
    ignored. A contract that cannot be read is skipped: prices from the contract are a bonus, not a requirement.
    """
    prices = {}
    for entry in tender.get("contracts") or []:
        if entry.get("status") not in CONTRACT_STATUSES_WITH_PRICES or not entry.get("id"):
            continue
        try:
            response = requests.get(f"{BASE_URL}/contracts/{entry['id']}")
            response.raise_for_status()
            data = response.json().get("data") or {}
        except Exception as err:
            logger.warning(f"Contract {entry.get('id')} could not be read, its prices are skipped: {err}")
            continue
        for item in data.get("items") or []:
            value = (item.get("unit") or {}).get("value") or {}
            amount = value.get("amount")
            if item.get("id") and isinstance(amount, (int, float)) and amount > 0:
                vat_included = value.get("valueAddedTaxIncluded")
                basis, factor = contract_vat_basis(vat_included, data.get("value"))
                prices[item["id"]] = {
                    "price": float(amount), "vat_included": vat_included, "vat_basis": basis, "vat_factor": factor,
                }
    return prices


async def get_contract_info(contract_id):
    contract = get_contract(contract_id)
    logger.info(f"Contract data for {contract_id}: {str(contract)[:200]}")
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found!")

    if 'items' in contract:
        items = []
        tender_vat = (contract.get("value") or {}).get("valueAddedTaxIncluded")
        for item in contract['items']:
            name = item.get('description', ' ')
            quantity = item.get('quantity', ' ')
            unit_name = item.get('unit', {}).get('name', 'од.')
            unit_code = item.get('unit', {}).get('code')
            classification = item.get('classification') or {}
            unit_value = item.get('unit', {}).get('value') or {}
            unit_price = unit_value.get('amount', ' ')
            data = {
                'id': item.get('id'), 'name': name, 'quantity': quantity, 'unit_name': unit_name, 'unit_code': unit_code,
                # the CPV (ДК021) of the item: kept for the routing of sources (E3.1) and the index of contract prices (E4.1)
                'classification_id': classification.get('id'), 'classification_scheme': classification.get('scheme'),
                'unit_price': unit_price,
                # the flag is kept with the price it belongs to (E1.8 compares prices in one VAT basis)
                'vat_included': unit_value.get('valueAddedTaxIncluded', tender_vat) if unit_price != ' ' else None,
            }

            # No unit price on the item. With ONE item the price is derived from the lot total (marked, so that the
            # contract price, which is more precise, can take precedence). Otherwise the item is kept without a price:
            # an old rule dropped names with more than two commas and stopped the loop, losing the items after them.
            if unit_price == ' ' and len(contract['items']) == 1:
                total_price = contract.get("value", {}).get("amount", " ")
                try:
                    data["unit_price"] = float(total_price) / float(quantity)
                    data['total_price'] = total_price
                    data['price_derived'] = True
                    data['vat_included'] = tender_vat
                except (ValueError, TypeError, ZeroDivisionError):
                    pass

            items.append(data)

    if len(items) > 0:
        return items

    # if price is not placed for the first element or if it cannot be calculated then program will parse the pdf to search the needed infomation
    documents = contract.get('documents', None)
    if documents:
        try:
            url = get_document_urls(documents)
            items = await parse_documents(url)
            if len(items) == 0:
                raise HTTPException(status_code=404, detail="Could not find items in specification!")
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=404, detail=str(e))
    else:
        raise HTTPException(status_code=404, detail="Information about tender could not be found!")

    return items


def get_tender_documents(contract_id):
    url = f"{BASE_URL}/tenders/{contract_id}/documents"
    try:
        response = requests.get(url)
        response.raise_for_status()
        docs = response.json().get("data", [])
        valid_docs = []
        for doc in docs:
            if doc.get('confidentiality') == 'public':
                title = doc.get('title', '').lower()
                if (title.endswith('.pdf') or title.endswith('.docx')) and not title.endswith('.p7s'):
                    valid_docs.append(doc)

        unique_docs = {}
        for d in valid_docs:
            unique_docs[d.get('title')] = d
        return list(unique_docs.values())
    except Exception as e:
        logger.warning(f"Error getting documents: {e}")
        return []


def extract_text_from_docx(content: bytes) -> str:
    doc = docx.Document(io.BytesIO(content))
    text = []
    for paragraph in doc.paragraphs:
        if paragraph.text.strip():
            text.append(paragraph.text.strip())
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    text.append(cell.text.strip())
    return "\n".join(text)


def extract_text_from_pdf_extended(content: bytes) -> str:
    """Extract text from PDF with selective OCR per page. Sync — called via asyncio.to_thread()."""
    doc = fitz.open(stream=content, filetype="pdf")
    work_dir = tempfile.mkdtemp(prefix="pyman_pdf_ext_")

    try:
        page_texts = []
        for i in range(len(doc)):
            # Get per-page bytes
            single = fitz.open()
            single.insert_pdf(doc, from_page=i, to_page=i)
            page_bytes = single.tobytes()
            single.close()

            page_texts.append(_extract_text_from_page(page_bytes, i, work_dir))

        return "\n".join(page_texts)
    finally:
        doc.close()
        shutil.rmtree(work_dir, ignore_errors=True)
