"""
Data Processor for disposition module
Processes inspection data and extracts conditions
"""

from typing import Dict, List, Tuple
from core.logger import logger


class DataProcessor:
    """Processes inspection data"""
    
    @staticmethod
    def get_condition_name(condition_id: int) -> str:
        """
        Convert condition ID to descriptive name
        
        Args:
            condition_id: Condition ID
        
        Returns:
            Condition description
        """
        conditions = {
            0: "0- Access Not Permitted",
            1: "1- No Damage or deterioration, fit for continued use.",
            2: "2- Slight damage or deterioration, does not require repair, fit for use.",
            3: "3- Moderate damage or deterioration, within acceptable limits, fit for use.",
            4: "4- Significant damage or deterioration, requires onboard repairs, fitness to be reviewed after repair.",
            5: "5- Severe damage or deterioration. Failed, components need repairing or replacement onshore."
        }
        return conditions.get(int(condition_id), f"Unknown condition: {condition_id}")
    
    @staticmethod
    def extract_detailed_conditions(
        sub_component: Dict,
        condition_filter: int
    ) -> List[Dict]:
        """
        Extract all detailed condition assessments from a sub-component
        
        Args:
            sub_component: Sub-component dictionary
            condition_filter: Minimum condition threshold
        
        Returns:
            List of detailed conditions meeting the threshold
        """
        detailed_conditions = []
        
        # Sections to check for detailed conditions
        condition_sections = [
            ('preRepair', 'Pre-Repair'),
            ('preRepairSurfaceFinish', 'Pre-Repair Surface Finish'),
            ('postRepairSurfaceFinish', 'Post-Repair Surface Finish'),
            ('liftingToolProfile', 'Lifting Tool Profile')
        ]
        
        for section_key, section_name in condition_sections:
            section_data = sub_component.get(section_key, {})
            if not section_data:
                continue
            
            # Handle different subsection structures
            if section_key in ['preRepairSurfaceFinish', 'postRepairSurfaceFinish', 'liftingToolProfile']:
                # These have pitting/scoring subsections
                for damage_type, damage_data in section_data.items():
                    if isinstance(damage_data, dict):
                        for location, location_data in damage_data.items():
                            if isinstance(location_data, dict) and 'id' in location_data:
                                condition_id = location_data.get('id')
                                if condition_id is not None and condition_id != "null":
                                    try:
                                        if int(condition_id) >= condition_filter:
                                            detailed_conditions.append({
                                                'section': f"{section_name} - {damage_type.title()}",
                                                'location': location,
                                                'condition_id': int(condition_id),
                                                'condition_name': DataProcessor.get_condition_name(condition_id)
                                            })
                                    except (ValueError, TypeError):
                                        continue
            else:
                # Handle direct subsections like preRepair
                for location, location_data in section_data.items():
                    if isinstance(location_data, dict) and 'id' in location_data:
                        condition_id = location_data.get('id')
                        if condition_id is not None and condition_id != "null":
                            try:
                                if int(condition_id) >= condition_filter:
                                    detailed_conditions.append({
                                        'section': section_name,
                                        'location': location,
                                        'condition_id': int(condition_id),
                                        'condition_name': DataProcessor.get_condition_name(condition_id)
                                    })
                            except (ValueError, TypeError):
                                continue
        
        return detailed_conditions
    
    @staticmethod
    def check_buoyancy_not_installed(sub_component: Dict) -> bool:
        """
        Check if buoyancy subcomponent indicates 'not installed'
        
        Args:
            sub_component: Sub-component dictionary
        
        Returns:
            True if not installed, False otherwise
        """
        notes = sub_component.get('notes', '').lower()
        not_installed_phrases = [
            'not installed',
            'no buoyancy',
            'buoyancy not installed',
            'no buoyancy module',
            'buoyancy module not installed',
            'missing buoyancy',
            'buoyancy missing'
        ]
        
        return any(phrase in notes for phrase in not_installed_phrases)
    
    @staticmethod
    def get_qualifying_subcomponents(
        components: Dict,
        condition_filter: int
    ) -> List[Tuple[str, str, Dict, List[Dict]]]:
        """
        Get sub-components that qualify based on condition filters
        
        Args:
            components: Components dictionary
            condition_filter: Minimum condition threshold
        
        Returns:
            List of tuples (component_key, sub_key, sub_value, detailed_conditions)
        """
        qualifying = []
        
        for comp_key, comp_val in components.items():
            for sub_key, sub_val in comp_val.get('subComponents', {}).items():
                # ⭐ FIX: Check both generalCondition and condition fields
                condition_id = (
                    sub_val.get('generalCondition', {}).get('id') or 
                    sub_val.get('condition', {}).get('id') or 
                    0
                )
                main_condition_id = int(condition_id)
                main_qualifies = main_condition_id >= condition_filter
                
                # Check detailed conditions
                detailed_conditions = DataProcessor.extract_detailed_conditions(
                    sub_val, condition_filter
                )
                detailed_qualifies = len(detailed_conditions) > 0
                
                # If either qualifies, include this sub-component
                if main_qualifies or detailed_qualifies:
                    qualifying.append((comp_key, sub_key, sub_val, detailed_conditions))
        
        return qualifying
    
    @staticmethod
    def get_wall_attachments(components: Dict) -> List[Dict]:
        """
        Get wall subcomponent attachments from components
        
        Args:
            components: Components dictionary
        
        Returns:
            List of wall attachments
        """
        for comp_key, comp_val in components.items():
            sub_components = comp_val.get('subComponents', {})
            if 'wall' in sub_components:
                return sub_components['wall'].get('attachments', [])
        return []
    
    @staticmethod
    def get_buoyancy_display_value(buoyancy_info: Dict) -> str:
        """
        Get display value for buoyancy column
        
        Args:
            buoyancy_info: Buoyancy information dictionary
        
        Returns:
            Display string
        """
        if not buoyancy_info.get('has_buoyancy', False):
            return 'Slick joint'
        
        water_depth = buoyancy_info.get('water_depth')
        if water_depth:
            return f"{water_depth} ft"
        
        return 'Buoyant'
    
    @staticmethod
    def sanitize_text_for_excel(text: str) -> str:
        """
        Sanitize text to prevent Excel formula interpretation
        
        Args:
            text: Text to sanitize
        
        Returns:
            Sanitized text
        """
        if not isinstance(text, str):
            return text
        
        # Add single quote prefix if text starts with characters that Excel interprets as formulas
        if text.strip().startswith(('=', '+', '-', '@')):
            return "'" + text
        
        # Also handle cases where text contains "---" patterns
        if '---' in text and 'Component Name' in text:
            return "'" + text
        
        return text
