"""
COS Generator Module
Generates Certificate of Service documents from Word templates
"""

import re
import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Any
from docx import Document
from docx.shared import Inches
import pandas as pd
from core.logger import logger
from config.settings import settings
import time

class COSGenerator:
    """Generates COS documents from Word templates"""
    
    def __init__(self):
        self.template_dir = settings.BASE_DIR / 'cos_templates'
        self.output_dir = settings.OUTPUTS_DIR / 'cos_exports'
        
        # Ensure directories exist
        self.template_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def get_available_templates(self) -> List[str]:
        """Get list of available Word templates"""
        templates = []
        if self.template_dir.exists():
            templates = [f.name for f in self.template_dir.glob('*.docx') if not f.name.startswith('~')]
        return templates
    
    def extract_placeholders(self, template_path: str) -> List[str]:
        """
        Extract all placeholders from a Word template
        
        Args:
            template_path: Path to the Word template
            
        Returns:
            List of placeholder names (without # symbols)
        """
        try:
            doc = Document(template_path)
            text = ""
            
            # Get text from paragraphs
            for para in doc.paragraphs:
                text += para.text + "\n"
            
            # Get text from tables
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        text += cell.text + "\n"
            
            # Get text from headers/footers
            for section in doc.sections:
                if section.header:
                    for para in section.header.paragraphs:
                        text += para.text + "\n"
                if section.footer:
                    for para in section.footer.paragraphs:
                        text += para.text + "\n"
            
            # Find all placeholders with pattern #name# or #name@modifier#
            pattern = r'#([^#@]+)(?:@[ulp])?#'
            matches = re.findall(pattern, text, re.IGNORECASE)
            
            # Remove duplicates while preserving order
            seen = set()
            placeholders = []
            for match in matches:
                clean_name = match.strip().lower()
                if clean_name not in seen:
                    seen.add(clean_name)
                    placeholders.append(match.strip())
            
            logger.info(f"Found {len(placeholders)} unique placeholders in template")
            return placeholders
            
        except Exception as e:
            logger.error(f"Error extracting placeholders: {e}")
            return []
    
    def parse_excel_data(self, excel_path: str) -> tuple[List[str], List[Dict]]:
        """
        Parse Excel file and extract headers and data rows
        
        Args:
            excel_path: Path to Excel file
            
        Returns:
            Tuple of (headers list, data rows list)
        """
        try:
            df = pd.read_excel(excel_path, header=4)  # Headers at row 5 (0-indexed: 4)
            
            # Clean headers - remove # symbols and modifiers
            clean_headers = []
            original_headers = []
            for col in df.columns:
                original_headers.append(str(col))
                clean = str(col).strip()
                clean = re.sub(r'^#|#$|@[ulp]#$', '', clean, flags=re.IGNORECASE)
                clean_headers.append(clean)
            
            # Convert to list of dicts
            df.columns = clean_headers
            data_rows = df.to_dict('records')
            
            # Filter out empty rows
            data_rows = [row for row in data_rows if any(
                pd.notna(v) and str(v).strip() != '' 
                for k, v in row.items() 
                if k.lower() not in ['status', 'unnamed']
            )]
            
            logger.info(f"Parsed {len(data_rows)} data rows from Excel")
            return clean_headers, data_rows
            
        except Exception as e:
            logger.error(f"Error parsing Excel: {e}")
            return [], []
    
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
    
    def _format_value(self, value: Any) -> str:
        """Format value for document insertion"""
        if pd.isna(value) or value is None:
            return ''
        
        if isinstance(value, datetime):
            return value.strftime('%d-%b-%y')
        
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
            formatted_value = self._format_value(value)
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
    
    # def generate_document(
    #     self,
    #     template_path: str,
    #     data: Dict[str, Any],
    #     output_name: str,
    #     output_pdf: bool = True,
    #     output_word: bool = False    ) -> Dict[str, str]:
    #     """Generate a single document from template and data"""
    #     results = {'pdf': None, 'word': None, 'error': None}
        
    #     try:
    #         # Load template
    #         doc = Document(template_path)
            
    #         # Replace placeholders
    #         self._replace_in_document(doc, data)
            
    #         # Ensure output directory exists
    #         self.output_dir.mkdir(parents=True, exist_ok=True)
            
    #         # Clean output name
    #         clean_name = re.sub(r'[<>:"/\\|?*]', '_', str(output_name))
    #         if not clean_name:
    #             clean_name = f"document_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            
    #         # Save Word document  
    #         word_path = self.output_dir / f"{clean_name}.docx"
            
    #         # Handle duplicate filenames
    #         counter = 1
    #         base_name = clean_name
    #         while word_path.exists():
    #             clean_name = f"{base_name}_{counter}"
    #             word_path = self.output_dir / f"{clean_name}.docx"
    #             counter += 1
            
    #         doc.save(str(word_path))
    #         results['word'] = str(word_path)
            
    #         # Generate PDF if requested
    #         if output_pdf and os.name == 'nt':output_name
    #             pdf_path = self.output_dir / f"{clean_name}.pdf"
                
    #             # Convert using simple COM approach
    #             pdf_success = self._convert_to_pdf(
    #                 str(word_path.resolve()),
    #                 str(pdf_path.resolve())
    #             )
                
    #             if pdf_success:
    #                 results['pdf'] = str(pdf_path)
                    
    #                 # Remove Word file if not needed
    #                 if not output_word:
    #                     try:
    #                         word_path.unlink()
    #                         results['word'] = None
    #                     except:
    #                         pass
    #             else:
    #                 results['error'] = "PDF conversion failed. Word file saved."
            
    #         elif output_pdf and os.name != 'nt':
    #             results['error'] = "PDF conversion only available on Windows"
            
    #         logger.info(f"Generated document: {clean_name}")
            
    #     except Exception as e:
    #         logger.error(f"Error generating document: {e}")
    #         results['error'] = str(e)
        
    #     return results


    def _convert_to_pdf(self, word_path: str, pdf_path: str) -> bool:
        """Convert Word document to PDF"""
        word_app = None
        doc = None
        
        try:
            import win32com.client as win32
            
            # Create new Word instance
            word_app = win32.gencache.EnsureDispatch('Word.Application')
            word_app.Visible = False
            word_app.DisplayAlerts = 0
            
            # Open document
            doc = word_app.Documents.Open(
                FileName=word_path,
                ConfirmConversions=False,
                ReadOnly=True,
                AddToRecentFiles=False
            )
            
            # Export to PDF (wdExportFormatPDF = 17)
            doc.ExportAsFixedFormat(
                OutputFileName=pdf_path,
                ExportFormat=17,
                OpenAfterExport=False
            )
            
            logger.info(f"PDF created: {pdf_path}")
            return True
            
        except Exception as e:
            logger.error(f"PDF conversion error: {e}")
            return False
            
        finally:
            try:
                if doc:
                    doc.Close(SaveChanges=False)
                if word_app:
                    word_app.Quit()
            except:
                pass

    # def generate_bulk(
    #     self,
    #     template_path: str,
    #     data_rows: List[Dict[str, Any]],
    #     name_field: str = 'certNum',
    #     output_pdf: bool = True,
    #     output_word: bool = False,
    #     progress_callback=None
    # ) -> List[Dict]:
    #     """
    #     Generate multiple documents from template
        
    #     Args:
    #         template_path: Path to Word template
    #         data_rows: List of data dictionaries
    #         name_field: Field to use for output filename
    #         output_pdf: Generate PDF output
    #         output_word: Generate Word output
    #         progress_callback: Optional callback for progress updates
            
    #     Returns:
    #         List of result dictionaries
    #     """
    #     results = []
    #     total = len(data_rows)
        
    #     for idx, data in enumerate(data_rows):
    #         # Get output name from data
    #         output_name = str(data.get(name_field, f'document_{idx+1}'))
            
    #         # Generate document
    #         result = self.generate_document(
    #             template_path=template_path,
    #             data=data,
    #             output_name=output_name,
    #             output_pdf=output_pdf,
    #             output_word=output_word
    #         )
            
    #         result['row'] = idx + 1
    #         result['name'] = output_name
    #         result['success'] = result['error'] is None
    #         results.append(result)
            
    #         # Progress callback
    #         if progress_callback:
    #             progress_callback(idx + 1, total, output_name)
        
    #     success_count = sum(1 for r in results if r['success'])
    #     logger.info(f"Bulk generation complete: {success_count}/{total} successful")
        
    #     return results

    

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
        
        finally:
            # ⭐ Close Word FIRST
            if word_app:
                try:
                    word_app.Quit()
                    word_app = None
                    logger.info("Word application closed")
                except:
                    pass
                
                # ⭐ Force cleanup
                import gc
                gc.collect()
                time.sleep(1)  # Wait for Word to fully exit
                
                try:
                    import pythoncom
                    pythoncom.CoUninitialize()
                except:
                    pass
            
            # ⭐ Cleanup leftover Word files if only PDF was requested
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
        word_doc = None  # ⭐ Track document reference
        
        try:
            # Load template
            doc = Document(template_path)
            
            # Replace placeholders
            self._replace_in_document(doc, data)
            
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
            
            # Generate PDF if requested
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
                        )
                        
                        # ⭐ Properly close and release
                        word_doc.Close(0)  # 0 = wdDoNotSaveChanges
                        word_doc = None
                        
                        # ⭐ Force garbage collection to release COM object
                        import gc
                        gc.collect()
                        
                        time.sleep(0.3)  # ⭐ Wait for file handle to release
                        
                        results['pdf'] = str(pdf_path)
                        
                        # ⭐ Delete Word file if not needed
                        if not output_word:
                            try:
                                if word_path.exists():
                                    word_path.unlink()
                            except PermissionError:
                                # File still locked, try again after delay
                                time.sleep(0.5)
                                try:
                                    word_path.unlink()
                                except:
                                    logger.warning(f"Could not delete temp file: {word_path}")
                                    results['word'] = str(word_path)  # Keep track of it
                            except Exception as e:
                                logger.warning(f"Delete failed: {e}")
                        
                        break  # Success
                        
                    except Exception as e:
                        # ⭐ Make sure to close doc on error too
                        if word_doc:
                            try:
                                word_doc.Close(0)
                            except:
                                pass
                            word_doc = None
                        
                        logger.warning(f"PDF attempt {attempt + 1} failed: {e}")
                        time.sleep(0.5)
                        
                        if attempt == max_retries - 1:
                            results['error'] = f"PDF failed after {max_retries} attempts"
                            if output_word:
                                results['word'] = str(word_path)
            
            elif output_pdf and not word_app:
                results['error'] = "Word not available for PDF conversion"
                if output_word:
                    results['word'] = str(word_path)
            
            elif not output_pdf and output_word:
                # Only Word requested, already saved
                results['word'] = str(word_path)
            
            logger.info(f"Generated document: {clean_name}")
            
        except Exception as e:
            logger.error(f"Error generating document: {e}")
            results['error'] = str(e)
        
        finally:
            # ⭐ Ensure document is closed
            if word_doc:
                try:
                    word_doc.Close(0)
                except:
                    pass
        
        return results


    def generate_document(
        self,
        template_path: str,
        data: Dict[str, Any],
        output_name: str,
        output_pdf: bool = True,
        output_word: bool = False
    ) -> Dict[str, str]:
        """Generate a single document (for single document generation)"""
        word_app = None
        
        try:
            # Open Word for single document
            if output_pdf and os.name == 'nt':
                try:
                    import win32com.client
                    word_app = win32com.client.gencache.EnsureDispatch('Word.Application')
                    word_app.Visible = False
                    word_app.DisplayAlerts = 0
                except:
                    word_app = None
            
            return self._generate_single(
                template_path=template_path,
                data=data,
                output_name=output_name,
                output_pdf=output_pdf,
                output_word=output_word,
                word_app=word_app
            )
        
        finally:
            if word_app:
                try:
                    word_app.Quit()
                except:
                    pass