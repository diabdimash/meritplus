"""
COS Generator Module
Generates Certificate of Service documents from Word templates
"""

import re
import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any
from docx import Document
import pandas as pd
from core.logger import logger
from config.settings import settings
import time

#: One way of writing a date: the one features.cos.reader reads back.
DATE_FORMAT = '%d-%b-%y'

#: The fields that carry one. Merit is told these two, so a certificate whose
#: dates cannot be read back is a certificate that cannot be filed.
DATE_FIELDS = ('IssueDate', 'NextInspectDate')

class COSGenerator:
    """Generates COS documents from Word templates"""
    
    def __init__(self):
        self.template_dir = settings.COS_TEMPLATES_DIR
        self.output_dir = settings.COS_OUTPUTS_DIR
        
        # Ensure directories exist
        self.template_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def get_available_templates(self) -> List[str]:
        """
        Every template that can be generated from.

        Asked of features.cos.templates rather than globbed here, because a
        template added through the app is written to the data directory and
        this directory only holds the ones that ship with the application.
        """
        from features.cos import templates
        return templates.names()

    def _apply_case_modifier(self, value: str, modifier: str) -> str:
        """Apply case modifier to value"""
        if not value:
            return value
        
        if modifier == 'u':
            return value.upper()
        elif modifier == 'l':
            return value.lower()
        elif modifier == 'p':
            return value.title()
        return value
    
    def _format_value(self, value: Any, field: str = '') -> str:
        """
        Format value for document insertion.

        A date reaches here as a date when the joint list held one, and as
        text when the cell held text -- which a pasted or imported column
        very often does. Written straight through, that text became the
        certificate's date: sixty-two Hanwha certificates said 7/7/26, and
        the reader, which knew only 10-Aug-26, refused to file any of them.
        The app could produce a document it could not read back.

        So a date field is written one way whatever arrived. Only where the
        text says one thing: 3/11/26 is 3 November or 11 March, and this is
        not the place to decide which -- it is left as it was, and the
        sheet's own check, which calls the same reader, flags the row
        before anything is generated from it.
        """
        if pd.isna(value) or value is None:
            return ''

        if isinstance(value, datetime):
            return value.strftime(DATE_FORMAT)

        if field and field.strip() in DATE_FIELDS:
            from features.cos import reader
            moment = reader.parse_date(value)
            if moment:
                return moment.strftime(DATE_FORMAT)

        return str(value).strip()
    
    def _replace_in_paragraph(self, paragraph, replacements: Dict[str, str]):
        """Replace placeholders in a paragraph while preserving formatting"""
        # Combine all runs into full text
        full_text = ''.join(run.text for run in paragraph.runs)
        
        # Check if any replacements needed
        modified = False
        for placeholder, value in replacements.items():
            if placeholder in full_text:
                full_text = full_text.replace(placeholder, value)
                modified = True
        
        if modified and paragraph.runs:
            # Clear all runs except first, put all text in first run
            first_run = paragraph.runs[0]
            first_run.text = full_text
            for run in paragraph.runs[1:]:
                run.text = ''
    
    def _replace_in_document(self, doc: Document, data: Dict[str, Any]):
        """
        Replace all placeholders in document with data values
        
        Handles:
        - #fieldName# - as-is
        - #fieldName@u# - uppercase
        - #fieldName@l# - lowercase
        - #fieldName@p# - proper case
        """
        # Build replacement dictionary
        replacements = {}
        
        for key, value in data.items():
            formatted_value = self._format_value(value, key)
            clean_key = key.lower().strip()
            
            # Add all case variants
            replacements[f'#{clean_key}#'] = formatted_value
            replacements[f'#{clean_key}@u#'] = self._apply_case_modifier(formatted_value, 'u')
            replacements[f'#{clean_key}@l#'] = self._apply_case_modifier(formatted_value, 'l')
            replacements[f'#{clean_key}@p#'] = self._apply_case_modifier(formatted_value, 'p')
            
            # Also add original case key
            replacements[f'#{key}#'] = formatted_value
            replacements[f'#{key}@u#'] = self._apply_case_modifier(formatted_value, 'u')
            replacements[f'#{key}@l#'] = self._apply_case_modifier(formatted_value, 'l')
            replacements[f'#{key}@p#'] = self._apply_case_modifier(formatted_value, 'p')
        
        # Replace in paragraphs
        for para in doc.paragraphs:
            self._replace_in_paragraph(para, replacements)
        
        # Replace in tables
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        self._replace_in_paragraph(para, replacements)
        
        # Replace in headers/footers
        for section in doc.sections:
            if section.header:
                for para in section.header.paragraphs:
                    self._replace_in_paragraph(para, replacements)
            if section.footer:
                for para in section.footer.paragraphs:
                    self._replace_in_paragraph(para, replacements)
    


    #: The signature line at the foot of the template, and the date on it.
    #: The date is not a placeholder, it is typed into the template, so every
    #: certificate generated from it carried whatever day the template was last
    #: edited: a certificate issued in August went out signed 10-Oct-2025.
    SIGNATURE = re.compile(
        r'(Merton Riser\s*\S{0,2}\s*)(\d{1,2}-[A-Za-z]{3}-\d{2,4})')

    def _stamp_signature_date(self, doc: Document, when: datetime = None):
        """
        Date the signature line with the day the certificate is generated.

        Only a paragraph that already reads "Merton Riser <date>" is touched.
        Every other date on the certificate is one of the inspection dates and
        belongs to the joint, not to the signing.
        """
        when = when or datetime.now()
        stamped = when.strftime('%d-%b-%Y')

        def visit(paragraph):
            if not paragraph.runs:
                return
            # The date is split across six runs in the template, so it only
            # matches once the runs are put back together.
            text = ''.join(run.text for run in paragraph.runs)
            replaced = self.SIGNATURE.sub(
                lambda match: match.group(1) + stamped, text)
            if replaced != text:
                paragraph.runs[0].text = replaced
                for run in paragraph.runs[1:]:
                    run.text = ''

        for paragraph in doc.paragraphs:
            visit(paragraph)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        visit(paragraph)
        for section in doc.sections:
            for part in (section.header, section.footer):
                if part:
                    for paragraph in part.paragraphs:
                        visit(paragraph)

    def generate_bulk(
        self,
        template_path: str,
        data_rows: List[Dict[str, Any]],
        name_field: str = 'certNum',
        output_pdf: bool = True,
        output_word: bool = False,
        progress_callback=None
    ) -> List[Dict]:
        """Generate multiple documents from template"""
        results = []
        total = len(data_rows)
        word_app = None
        
        try:
            # Open Word ONCE for all documents
            if output_pdf and os.name == 'nt':
                try:
                    import win32com.client
                    import pythoncom
                    
                    pythoncom.CoInitialize()
                    word_app = win32com.client.DispatchEx('Word.Application')
                    word_app.Visible = False
                    word_app.DisplayAlerts = 0
                    time.sleep(1)
                    logger.info("Word application started for bulk conversion")
                except Exception as e:
                    logger.warning(f"Could not start Word: {e}")
                    word_app = None
            
            for idx, data in enumerate(data_rows):
                # output_name = str(data.get(name_field, f'document_{idx+1}'))
                output_name = f"COS Letter_{str(data.get(name_field, f'document_{idx+1}'))}"
                
                result = self._generate_single(
                    template_path=template_path,
                    data=data,
                    output_name=output_name,
                    output_pdf=output_pdf,
                    output_word=output_word,
                    word_app=word_app
                )
                
                result['row'] = idx + 1
                result['name'] = output_name
                result['success'] = result['error'] is None
                results.append(result)
                
                if progress_callback:
                    progress_callback(idx + 1, total, output_name)
                
                if word_app:
                    time.sleep(0.3)
        
        finally:  #Close Word FIRST
            if word_app:
                try:
                    word_app.Quit()
                    word_app = None
                    logger.info("Word application closed")
                except Exception:
                    pass  #Force cleanup
                import gc
                gc.collect()
                time.sleep(1)  # Wait for Word to fully exit
                
                try:
                    import pythoncom
                    pythoncom.CoUninitialize()
                except Exception:
                    pass  #Cleanup leftover Word files if only PDF was requested
            if output_pdf and not output_word:
                time.sleep(0.5)  # Extra wait
                for result in results:
                    word_file = result.get('word')
                    if word_file and Path(word_file).exists():
                        try:
                            Path(word_file).unlink()
                            result['word'] = None
                            logger.info(f"Cleaned up: {word_file}")
                        except Exception as e:
                            logger.warning(f"Could not cleanup {word_file}: {e}")
        
        success_count = sum(1 for r in results if r['success'])
        logger.info(f"Bulk generation complete: {success_count}/{total} successful")
        
        return results


    def _generate_single(
        self,
        template_path: str,
        data: Dict[str, Any],
        output_name: str,
        output_pdf: bool,
        output_word: bool,
        word_app=None
    ) -> Dict[str, str]:
        """Generate a single document"""
        results = {'pdf': None, 'word': None, 'error': None}
        word_doc = None  #Track document reference
        
        try:
            # Load template
            doc = Document(template_path)
            
            # Replace placeholders
            self._replace_in_document(doc, data)
            self._stamp_signature_date(doc)
            
            # Ensure output directory exists
            self.output_dir.mkdir(parents=True, exist_ok=True)
            
            # Clean output name
            clean_name = re.sub(r'[<>:"/\\|?*]', '_', str(output_name))
            if not clean_name:
                clean_name = f"document_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            
            # Save Word document
            word_path = self.output_dir / f"{clean_name}.docx"
            
            # Handle duplicate filenames
            counter = 1
            base_name = clean_name
            while word_path.exists():
                clean_name = f"{base_name}_{counter}"
                word_path = self.output_dir / f"{clean_name}.docx"
                counter += 1
            
            doc.save(str(word_path))
            
            # Only set word result if user wants Word output
            if output_word:
                results['word'] = str(word_path)
            
            # Generate PDF if requested.
            #
            # Word where there is Word, LibreOffice where there is not. This
            # read "if output_pdf and word_app", so on a machine without Word
            # -- which is any Linux container -- asking for a PDF produced no
            # PDF and reported success.
            if output_pdf and not word_app:
                from features.cos import convert
                made = convert.to_pdf(word_path, self.output_dir)
                if made:
                    results['pdf'] = str(made)

            if output_pdf and word_app:
                pdf_path = self.output_dir / f"{clean_name}.pdf"
                
                max_retries = 3
                for attempt in range(max_retries):
                    try:
                        word_doc = word_app.Documents.Open(
                            str(word_path.resolve()),
                            False,  # ConfirmConversions
                            True,   # ReadOnly
                            False   # AddToRecentFiles
                        )
                        
                        time.sleep(0.2)
                        
                        word_doc.ExportAsFixedFormat(
                            str(pdf_path.resolve()),
                            17,     # wdExportFormatPDF
                            False   # OpenAfterExport
                        )  #Properly close and release
                        word_doc.Close(0)  # 0 = wdDoNotSaveChanges
                        word_doc = None  #Force garbage collection to release COM object
                        import gc
                        gc.collect()
                        
                        time.sleep(0.3)  #Wait for file handle to release
                        
                        results['pdf'] = str(pdf_path)  #Delete Word file if not needed
                        if not output_word:
                            try:
                                if word_path.exists():
                                    word_path.unlink()
                            except PermissionError:
                                # File still locked, try again after delay
                                time.sleep(0.5)
                                try:
                                    word_path.unlink()
                                except Exception:
                                    logger.warning(f"Could not delete temp file: {word_path}")
                                    results['word'] = str(word_path)  # Keep track of it
                            except Exception as e:
                                logger.warning(f"Delete failed: {e}")
                        
                        break  # Success
                        
                    except Exception as e:  #Make sure to close doc on error too
                        if word_doc:
                            try:
                                word_doc.Close(0)
                            except Exception:
                                pass
                            word_doc = None
                        
                        logger.warning(f"PDF attempt {attempt + 1} failed: {e}")
                        time.sleep(0.5)
                        
                        if attempt == max_retries - 1:
                            results['error'] = f"PDF failed after {max_retries} attempts"
                            if output_word:
                                results['word'] = str(word_path)
            
            elif output_pdf and not results['pdf']:
                # Only when nothing made one. LibreOffice runs just above, and
                # this branch used to overwrite a PDF it had just written with
                # "Word not available", so a converted run reported as failed.
                results['error'] = (
                    'No PDF could be made: this machine has neither Microsoft '
                    'Word nor LibreOffice.')
                if output_word:
                    results['word'] = str(word_path)
            
            elif not output_pdf and output_word:
                # Only Word requested, already saved
                results['word'] = str(word_path)
            
            logger.info(f"Generated document: {clean_name}")
            
        except Exception as e:
            logger.error(f"Error generating document: {e}")
            results['error'] = str(e)
        
        finally:  #Ensure document is closed
            if word_doc:
                try:
                    word_doc.Close(0)
                except Exception:
                    pass
        
        return results
