"""
Filters for disposition module
Handles inspection filtering logic
"""

import re
from typing import List, Dict, Optional
from datetime import datetime
from core.logger import logger
from domain.model import Inspection
from domain.moments import moment


def natural_sort_key(joint_str: str) -> int:
    """
    Extract numeric part from joint string for natural sorting
    
    Args:
        joint_str: Joint number string
    
    Returns:
        Numeric value for sorting
    """
    if not joint_str:
        return 0
    
    numbers = re.findall(r'\d+', str(joint_str))
    return int(numbers[0]) if numbers else 0


def sort_joints_naturally(inspections: List[Dict]) -> List[Dict]:
    """
    Sort inspections by joint number in natural ascending order
    
    Args:
        inspections: List of inspection dictionaries
    
    Returns:
        Sorted list of inspections
    """
    return sorted(inspections, key=lambda x: natural_sort_key(
        x.get('riser', {}).get('jointNumber')
    ))


def timestamp_to_datetime(timestamp) -> Optional[datetime]:
    """
    A Merit date as a naive local datetime, or None.

    Seconds or milliseconds, as a number or a string, or an ISO string --
    the domain's one reading of a date (domain/moments.py). It used to
    compare a string with a number here and raise, rather than say the
    date could not be read.
    """
    found = moment(timestamp)
    if found is None and timestamp not in (None, ''):
        logger.error(f"Error converting timestamp {timestamp!r}")
    return found


def filter_by_year(inspections: List[Dict], target_year: int) -> List[Dict]:
    """
    Filter inspections to only include those from the target year
    
    Args:
        inspections: List of inspection dictionaries
        target_year: Target year to filter by
    
    Returns:
        Filtered list of inspections
    """
    filtered = []
    
    logger.info(f"Filtering inspections by year {target_year}")
    
    for inspection in inspections:
        # Try multiple date fields
        date_fields = ['dateCreated', 'date', 'createdAt', 'inspectionDate']
        inspection_date = None
        
        for field in date_fields:
            date_value = inspection.get(field)
            if date_value:
                inspection_date = timestamp_to_datetime(date_value)
                if inspection_date:
                    break
        
        if not inspection_date:
            logger.warning(f"No valid date found for inspection {inspection.get('id', 'Unknown')}")
            continue
        
        if inspection_date.year == target_year:
            filtered.append(inspection)
    
    logger.info(f"Filtered from {len(inspections)} to {len(filtered)} inspections")
    return filtered


def filter_by_riser_condition(inspections: List[Dict], min_condition: int) -> List[Dict]:
    """
    Filter inspections based on riser condition status
    
    Args:
        inspections: List of inspection dictionaries
        min_condition: Minimum condition threshold
    
    Returns:
        Filtered list of inspections
    """
    filtered = []
    
    logger.info(f"Filtering inspections by riser condition >= {min_condition}")
    
    for inspection in inspections:
        riser_status_id = inspection.get('riser', {}).get('status', {}).get('id')
        
        if riser_status_id is None:
            continue
        
        if int(riser_status_id) >= min_condition:
            filtered.append(inspection)
    
    logger.info(f"Filtered from {len(inspections)} to {len(filtered)} inspections")
    return filtered


def validate_inspection_data(inspections: List[Dict]) -> tuple[List[Dict], List[Dict]]:
    """
    Validate inspection data and separate valid from invalid
    
    Args:
        inspections: List of inspection dictionaries
    
    Returns:
        Tuple of (valid_inspections, invalid_inspections)
    """
    valid = []
    invalid = []
    
    for inspection in inspections:
        joint_num = inspection.get('riser', {}).get('jointNumber')
        serial_num = inspection.get('riser', {}).get('serialNumber')
        inspection_id = inspection.get('id')
        
        # Validate essential data
        if (joint_num and str(joint_num).strip() != '' and 
            serial_num and str(serial_num).strip() != '' and 
            inspection_id):
            valid.append(inspection)
        else:
            invalid.append({
                'id': inspection_id,
                'joint': joint_num,
                'serial': serial_num,
                'reason': 'Missing critical data'
            })
    
    if invalid:
        logger.warning(f"Found {len(invalid)} invalid inspections")
    
    return valid, invalid

def filter_by_date_range(inspections: List[Dict], start_date: datetime, end_date: datetime = None) -> List[Dict]:
    """
    Filter inspections to only include those within date range
    
    Args:
        inspections: List of inspection dictionaries
        start_date: Start date
        end_date: End date (optional, defaults to now)
    
    Returns:
        Filtered list of inspections
    """
    if end_date is None:
        end_date = datetime.now()
    
    filtered = []
    
    logger.info(f"Filtering inspections by date range {start_date.date()} to {end_date.date()}")
    
    for inspection in inspections:
        # The domain's reading of an inspection's date. The copy that was
        # here read milliseconds as no date, and turned an ISO string ending
        # in Z into an aware datetime that raised when compared with the
        # naive range below.
        inspection_date = Inspection.date_of(inspection)

        if inspection_date:
            end_of_day = end_date.replace(hour=23, minute=59, second=59)
            if start_date <= inspection_date <= end_of_day:
                filtered.append(inspection)
    
    logger.info(f"Kept {len(filtered)} out of {len(inspections)} inspections")
    return filtered

def apply_filters(
    inspections: List[Dict],
    date_filter: bool = False,
    start_date: datetime = None,
    end_date: datetime = None,
    condition_filter: bool = False,
    min_condition: int = None
) -> tuple[List[Dict], List[Dict]]:
    """
    Apply all filters to inspection data
    
    Args:
        inspections: List of inspection dictionaries
        year_filter: Whether to apply year filter
        target_year: Target year for filtering
        condition_filter: Whether to apply condition filter
        min_condition: Minimum condition threshold
    
    Returns:
        Tuple of (filtered_inspections, all_valid_inspections)
    """
    # Start with all inspections
    result = inspections
    
    # Apply year filter
    if date_filter and start_date:
        result = filter_by_date_range(result, start_date, end_date)
    
    # Store year-filtered results for overview
    all_valid = result.copy()
    
    # Apply condition filter
    if condition_filter and min_condition:
        result = filter_by_riser_condition(result, min_condition)
    
    # Validate and sort
    result, _ = validate_inspection_data(result)
    result = sort_joints_naturally(result)
    
    all_valid, _ = validate_inspection_data(all_valid)
    all_valid = sort_joints_naturally(all_valid)
    
    return result, all_valid
