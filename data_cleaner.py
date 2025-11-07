#!/usr/bin/env python3
"""
Breached Data Standardization Engine
Single-file implementation for cleaning and normalizing CSV datasets

Usage:
    python data_cleaner.py --input France01.txt
    python data_cleaner.py --input France01.txt --output-dir results --sample 1000
"""

import re
import json
import csv
import argparse
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Tuple
from collections import defaultdict
import sys


# ============================================================================
# CONFIGURATION
# ============================================================================

class Config:
    """Configuration settings"""
    EXPECTED_COLUMNS = 13
    TIMESTAMP_POSITION = 9
    TIMESTAMP_PATTERN = re.compile(r'^\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}$')
    SENTINEL_DATES = ['1/1/0001', '01/01/0001', '1/1/1900']
    
    # Output options
    KEEP_NULL_FIELDS = False  # Set to True to include null fields in output
    KEEP_SENTINEL_DATES = False  # Set to True to keep sentinel dates (as special value or original)
    
    # Field mapping: CSV position -> Elasticsearch field name
    FIELD_MAPPING = {
        'phone_id': 'phone_number',
        'facebook_id': 'id',
        'first_name': 'first_name',
        'last_name': 'last_name',
        'gender': 'gender',
        'city': 'current_city',
        'location': 'location',
        'relationship': 'relationship_status',
        'work_bio': 'work',
        'last_updated': 'last_updated',
        'birthday': 'date_of_birth'
    }
    
    # Gender mapping
    GENDER_MAP = {
        'male': 'male',
        'm': 'male',
        'female': 'female',
        'f': 'female'
    }
    
    # Relationship mapping
    RELATIONSHIP_MAP = {
        'single': 'single',
        'married': 'married',
        'divorced': 'divorced',
        'separated': 'separated',
        'in a relationship': 'in_a_relationship',
        'in a civil union': 'civil_union',
        'engaged': 'engaged',
        'widowed': 'widowed',
        "it's complicated": 'complicated'
    }


# ============================================================================
# SMART CSV PARSER
# ============================================================================

class SmartCSVParser:
    """
    Intelligent CSV parser that handles embedded commas and malformed timestamps.
    Uses pattern recognition to reconstruct proper field structure.
    """
    
    def __init__(self, config: Config):
        self.config = config
    
    def parse_line(self, line: str, line_number: int) -> Tuple[Optional[List[str]], Optional[str]]:
        """
        Parse a CSV line into normalized fields.
        
        Returns:
            (fields, error_message) - fields is None if parsing fails
        """
        if not line.strip():
            return None, "Empty line"
        
        # Step 1: Split on comma
        raw_fields = [f.strip() for f in line.strip().split(',')]
        field_count = len(raw_fields)
        
        # Step 2: Handle exact match
        if field_count == self.config.EXPECTED_COLUMNS:
            return self._fix_timestamp_if_needed(raw_fields), None
        
        # Step 3: Handle under-split (pad with empty strings)
        if field_count < self.config.EXPECTED_COLUMNS:
            padded = raw_fields + [''] * (self.config.EXPECTED_COLUMNS - field_count)
            return padded, None
        
        # Step 4: Handle over-split (embedded commas)
        return self._reconstruct_fields(raw_fields)
    
    def _find_timestamp_index(self, fields: List[str]) -> Optional[int]:
        """Find the index of the timestamp date+hour component."""
        for i, field in enumerate(fields):
            if self.config.TIMESTAMP_PATTERN.match(field):
                return i
        return None
    
    def _reconstruct_fields(self, raw_fields: List[str]) -> Tuple[Optional[List[str]], Optional[str]]:
        """Reconstruct over-split fields by merging embedded commas."""
        # Find timestamp
        ts_index = self._find_timestamp_index(raw_fields)
        if ts_index is None:
            return None, "No timestamp pattern found"
        
        # Validate we have time components
        if ts_index + 2 >= len(raw_fields):
            return None, "Incomplete timestamp components"
        
        result = []
        
        # Pre-timestamp fields (should be 9)
        pre_ts_fields = raw_fields[:ts_index]
        expected_pre_ts = self.config.TIMESTAMP_POSITION
        
        if len(pre_ts_fields) == expected_pre_ts:
            result.extend(pre_ts_fields)
        else:
            # Merge excess fields (location fields with embedded commas)
            merged = self._merge_location_fields(pre_ts_fields, expected_pre_ts)
            result.extend(merged)
        
        # Reconstruct timestamp from 3 components
        timestamp = f"{raw_fields[ts_index]}:{raw_fields[ts_index+1]}:{raw_fields[ts_index+2]}"
        result.append(timestamp)
        
        # Post-timestamp fields (skip the 3 timestamp components we merged)
        post_ts_fields = raw_fields[ts_index + 3:]
        result.extend(post_ts_fields)
        
        # Pad if needed
        while len(result) < self.config.EXPECTED_COLUMNS:
            result.append('')
        
        return result[:self.config.EXPECTED_COLUMNS], None
    
    def _merge_location_fields(self, fields: List[str], expected_count: int) -> List[str]:
        """
        Merge over-split location fields intelligently.
        First 5 fields are usually: phone_id, facebook_id, first_name, last_name, gender
        Fields 5-6 are city and location (can have commas)
        """
        if len(fields) <= expected_count:
            return fields
        
        result = []
        extra_count = len(fields) - expected_count
        
        # Keep first 5 fields as-is
        result.extend(fields[:5])
        
        # Merge the location fields (positions 5 and 6)
        # Strategy: merge from position 5 until we've consumed the extra fields
        if len(fields) > 5:
            location_end = 5 + extra_count + 2  # city + location span
            merged_location = ', '.join(fields[5:min(location_end, len(fields))])
            result.append(merged_location)
            
            # Add remaining fields if any
            if location_end < len(fields):
                # Split merged location into city and location if possible
                # For now, keep merged and add empty for second location field
                result.append('')  # Second location field
                result.extend(fields[location_end:])
        
        return result[:expected_count]
    
    def _fix_timestamp_if_needed(self, fields: List[str]) -> List[str]:
        """Fix timestamp format if it has commas instead of colons."""
        if len(fields) > self.config.TIMESTAMP_POSITION:
            ts = fields[self.config.TIMESTAMP_POSITION]
            # Fix comma-separated time: "12,00,00 AM" -> "12:00:00 AM"
            if ',' in ts:
                parts = ts.split(',')
                if len(parts) >= 3:
                    fields[self.config.TIMESTAMP_POSITION] = ':'.join(parts)
        return fields


# ============================================================================
# FIELD NORMALIZERS
# ============================================================================

class FieldNormalizers:
    """Collection of field-specific normalization functions."""
    
    def __init__(self, config: Config):
        self.config = config
    
    def normalize_timestamp(self, value: str) -> Optional[str]:
        """
        Normalize timestamp to ISO 8601 format.
        Handles: "5/6/2018 12:00:00 AM" -> "2018-05-06T00:00:00"
        Returns None for sentinel dates or invalid dates (unless KEEP_SENTINEL_DATES is True).
        """
        if not value or not value.strip():
            return None
        
        value = value.strip()
        
        # Check for sentinel dates
        date_part = value.split()[0] if ' ' in value else value
        if date_part in self.config.SENTINEL_DATES:
            if self.config.KEEP_SENTINEL_DATES:
                return "0001-01-01T00:00:00"  # Keep as special ISO date
            return None
        
        # Try to parse various date formats
        formats = [
            '%m/%d/%Y %I:%M:%S %p',  # 5/6/2018 12:00:00 AM
            '%m/%d/%Y %H:%M:%S',      # 5/6/2018 12:00:00
            '%m/%d/%Y',               # 5/6/2018
        ]
        
        for fmt in formats:
            try:
                dt = datetime.strptime(value, fmt)
                return dt.strftime('%Y-%m-%dT%H:%M:%S')
            except ValueError:
                continue
        
        return None
    
    def normalize_gender(self, value: str) -> Optional[str]:
        """Normalize gender to standard values."""
        if not value or not value.strip():
            return None
        
        value = value.strip().lower()
        return self.config.GENDER_MAP.get(value)
    
    def normalize_relationship(self, value: str) -> Optional[str]:
        """Normalize relationship status."""
        if not value or not value.strip():
            return None
        
        value = value.strip().lower()
        return self.config.RELATIONSHIP_MAP.get(value)
    
    def normalize_birthday(self, value: str) -> Optional[str]:
        """
        Normalize birthday to ISO format.
        Handles: "02/29/1960" -> "1960-02-29"
        Or partial: "02/29" -> "--02-29"
        """
        if not value or not value.strip():
            return None
        
        value = value.strip()
        
        # Try full date
        try:
            dt = datetime.strptime(value, '%m/%d/%Y')
            return dt.strftime('%Y-%m-%d')
        except ValueError:
            pass
        
        # Try partial date (MM/DD)
        try:
            dt = datetime.strptime(value, '%m/%d')
            return f"--{dt.strftime('%m-%d')}"
        except ValueError:
            pass
        
        return None
    
    def normalize_text(self, value: str) -> Optional[str]:
        """Normalize text fields (preserve UTF-8, clean whitespace)."""
        if not value:
            return None
        
        value = value.strip()
        return value if value else None
    
    def normalize_id(self, value: str) -> Optional[str]:
        """Normalize ID fields."""
        if not value or not value.strip():
            return None
        
        value = value.strip()
        # Validate it's numeric-ish
        if value.replace('.', '').replace('-', '').isdigit():
            return value
        
        return None


# ============================================================================
# SCHEMA MAPPER
# ============================================================================

class SchemaMapper:
    """Maps parsed CSV fields to Elasticsearch schema."""
    
    def __init__(self, config: Config, normalizers: FieldNormalizers):
        self.config = config
        self.normalizers = normalizers
    
    def map_to_elasticsearch(self, fields: List[str]) -> Dict[str, any]:
        """
        Map parsed fields to Elasticsearch document.
        
        Field positions:
        0: phone_id, 1: facebook_id, 2: first_name, 3: last_name,
        4: gender, 5: city, 6: location, 7: relationship,
        8: work_bio, 9: last_updated, 10-11: unknown, 12: birthday
        """
        # Normalize each field
        phone_id = self.normalizers.normalize_id(fields[0]) if len(fields) > 0 else None
        facebook_id = self.normalizers.normalize_id(fields[1]) if len(fields) > 1 else None
        first_name = self.normalizers.normalize_text(fields[2]) if len(fields) > 2 else None
        last_name = self.normalizers.normalize_text(fields[3]) if len(fields) > 3 else None
        gender = self.normalizers.normalize_gender(fields[4]) if len(fields) > 4 else None
        city = self.normalizers.normalize_text(fields[5]) if len(fields) > 5 else None
        location = self.normalizers.normalize_text(fields[6]) if len(fields) > 6 else None
        relationship = self.normalizers.normalize_relationship(fields[7]) if len(fields) > 7 else None
        work = self.normalizers.normalize_text(fields[8]) if len(fields) > 8 else None
        last_updated = self.normalizers.normalize_timestamp(fields[9]) if len(fields) > 9 else None
        birthday = self.normalizers.normalize_birthday(fields[12]) if len(fields) > 12 else None
        
        # Build Elasticsearch document
        doc = {
            'id': facebook_id,
            'phone_number': phone_id,
            'first_name': first_name,
            'last_name': last_name,
            'gender': gender,
            'current_city': city,
            'location': location,
            'relationship_status': relationship,
            'work': work,
            'last_updated': last_updated,
            'date_of_birth': birthday
        }
        
        # Remove None values unless configured to keep them
        if self.config.KEEP_NULL_FIELDS:
            return doc  # Keep all fields including null
        else:
            return {k: v for k, v in doc.items() if v is not None}  # Remove null fields for cleaner output


# ============================================================================
# VALIDATOR
# ============================================================================

class Validator:
    """Validates records meet quality requirements."""
    
    def validate(self, record: Dict[str, any]) -> Tuple[bool, List[str]]:
        """
        Validate a record.
        
        Returns:
            (is_valid, error_messages)
        """
        errors = []
        
        # Must have at least one ID
        if not record.get('id') and not record.get('phone_number'):
            errors.append("Missing required ID (facebook_id or phone_id)")
        
        # Must have at least 3 non-empty fields
        non_empty_count = sum(1 for v in record.values() if v)
        if non_empty_count < 3:
            errors.append(f"Too few valid fields ({non_empty_count} < 3)")
        
        # Field length checks (basic)
        for key, value in record.items():
            if value and isinstance(value, str) and len(value) > 1000:
                errors.append(f"Field '{key}' too long ({len(value)} characters)")
        
        return len(errors) == 0, errors


# ============================================================================
# OUTPUT WRITERS
# ============================================================================

class OutputWriters:
    """Handles writing output files."""
    
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.valid_path = self.output_dir / 'valid.ndjson'
        self.rejected_path = self.output_dir / 'rejected.csv'
        self.log_path = self.output_dir / 'processing.log'
        
        # Open files
        self.valid_file = open(self.valid_path, 'w', encoding='utf-8')
        self.rejected_file = open(self.rejected_path, 'w', encoding='utf-8', newline='')
        self.rejected_writer = csv.writer(self.rejected_file)
        self.rejected_writer.writerow(['line_number', 'error_reason', 'original_data'])
        
        self.valid_buffer = []
        self.buffer_size = 1000
    
    def write_valid(self, record: Dict[str, any]):
        """Write a valid record to NDJSON file."""
        self.valid_buffer.append(json.dumps(record, ensure_ascii=False))
        
        if len(self.valid_buffer) >= self.buffer_size:
            self.flush_valid()
    
    def write_rejected(self, line_number: int, error: str, original_line: str):
        """Write a rejected record to CSV file."""
        # Truncate original line if too long
        if len(original_line) > 500:
            original_line = original_line[:500] + '...'
        self.rejected_writer.writerow([line_number, error, original_line])
    
    def flush_valid(self):
        """Flush valid records buffer to disk."""
        if self.valid_buffer:
            self.valid_file.write('\n'.join(self.valid_buffer) + '\n')
            self.valid_buffer = []
    
    def close(self):
        """Close all files."""
        self.flush_valid()
        self.valid_file.close()
        self.rejected_file.close()


# ============================================================================
# STATISTICS TRACKER
# ============================================================================

class Statistics:
    """Tracks processing statistics."""
    
    def __init__(self):
        self.total_lines = 0
        self.parsed_ok = 0
        self.parsed_failed = 0
        self.validated_ok = 0
        self.validated_failed = 0
        self.error_types = defaultdict(int)
        self.start_time = datetime.now()
    
    def record_parse_success(self):
        self.total_lines += 1
        self.parsed_ok += 1
    
    def record_parse_failure(self, error: str):
        self.total_lines += 1
        self.parsed_failed += 1
        self.error_types[error] += 1
    
    def record_validation_success(self):
        self.validated_ok += 1
    
    def record_validation_failure(self, errors: List[str]):
        self.validated_failed += 1
        for error in errors:
            self.error_types[error] += 1
    
    def get_summary(self) -> str:
        """Generate summary report."""
        duration = (datetime.now() - self.start_time).total_seconds()
        lines_per_sec = self.total_lines / duration if duration > 0 else 0
        
        parse_rate = (self.parsed_ok / self.total_lines * 100) if self.total_lines > 0 else 0
        valid_rate = (self.validated_ok / self.parsed_ok * 100) if self.parsed_ok > 0 else 0
        
        summary = f"""
{'='*80}
PROCESSING SUMMARY
{'='*80}

Total Lines Processed:  {self.total_lines:,}
Processing Time:        {duration:.2f} seconds ({lines_per_sec:.0f} lines/sec)

PARSING RESULTS:
  ✓ Successfully Parsed: {self.parsed_ok:,} ({parse_rate:.2f}%)
  ✗ Parse Failed:        {self.parsed_failed:,} ({100-parse_rate:.2f}%)

VALIDATION RESULTS:
  ✓ Valid Records:       {self.validated_ok:,} ({valid_rate:.2f}%)
  ✗ Validation Failed:   {self.validated_failed:,} ({100-valid_rate:.2f}%)

OVERALL SUCCESS RATE:  {(self.validated_ok / self.total_lines * 100) if self.total_lines > 0 else 0:.2f}%

ERROR BREAKDOWN (Top 10):
"""
        
        # Top 10 errors
        sorted_errors = sorted(self.error_types.items(), key=lambda x: x[1], reverse=True)
        for error, count in sorted_errors[:10]:
            pct = (count / self.total_lines * 100) if self.total_lines > 0 else 0
            summary += f"  • {error}: {count:,} ({pct:.2f}%)\n"
        
        summary += f"\n{'='*80}\n"
        
        return summary


# ============================================================================
# MAIN PIPELINE
# ============================================================================

class DataCleaningPipeline:
    """Main orchestrator for the data cleaning pipeline."""
    
    def __init__(self, output_dir: Path, sample_size: int = 0, keep_null_fields: bool = False, keep_sentinel_dates: bool = False):
        self.config = Config()
        self.config.KEEP_NULL_FIELDS = keep_null_fields
        self.config.KEEP_SENTINEL_DATES = keep_sentinel_dates
        self.parser = SmartCSVParser(self.config)
        self.normalizers = FieldNormalizers(self.config)
        self.mapper = SchemaMapper(self.config, self.normalizers)
        self.validator = Validator()
        self.writers = OutputWriters(output_dir)
        self.stats = Statistics()
        self.sample_size = sample_size
        
        # Setup logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.writers.log_path),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def process_file(self, input_path: Path):
        """Process input file line by line."""
        self.logger.info(f"Starting processing of {input_path}")
        self.logger.info(f"Output directory: {self.writers.output_dir}")
        
        if self.sample_size > 0:
            self.logger.info(f"Sample mode: processing first {self.sample_size} lines")
        
        try:
            with open(input_path, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    # Sample mode check
                    if self.sample_size > 0 and line_num > self.sample_size:
                        break
                    
                    # Progress reporting
                    if line_num % 10000 == 0:
                        self.logger.info(f"Processed {line_num:,} lines...")
                    
                    # Parse
                    fields, parse_error = self.parser.parse_line(line, line_num)
                    
                    if fields is None:
                        self.stats.record_parse_failure(parse_error or "Unknown parse error")
                        self.writers.write_rejected(line_num, parse_error, line.strip())
                        continue
                    
                    self.stats.record_parse_success()
                    
                    # Normalize and map
                    try:
                        es_record = self.mapper.map_to_elasticsearch(fields)
                    except Exception as e:
                        error = f"Normalization error: {str(e)}"
                        self.stats.record_validation_failure([error])
                        self.writers.write_rejected(line_num, error, line.strip())
                        continue
                    
                    # Validate
                    is_valid, errors = self.validator.validate(es_record)
                    
                    if is_valid:
                        self.stats.record_validation_success()
                        self.writers.write_valid(es_record)
                    else:
                        self.stats.record_validation_failure(errors)
                        error_str = "; ".join(errors)
                        self.writers.write_rejected(line_num, error_str, line.strip())
        
        except FileNotFoundError:
            self.logger.error(f"Input file not found: {input_path}")
            sys.exit(1)
        except Exception as e:
            self.logger.error(f"Fatal error: {str(e)}")
            raise
        finally:
            self.writers.close()
        
        # Print summary
        summary = self.stats.get_summary()
        self.logger.info(summary)
        
        self.logger.info(f"\nOutput files:")
        self.logger.info(f"  ✓ Valid records:   {self.writers.valid_path}")
        self.logger.info(f"  ✗ Rejected records: {self.writers.rejected_path}")
        self.logger.info(f"  📊 Log file:       {self.writers.log_path}")


# ============================================================================
# COMMAND LINE INTERFACE
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Breached Data Standardization Engine - Clean and normalize CSV datasets',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python data_cleaner.py --input France01.txt
  python data_cleaner.py --input France01.txt --output-dir results
  python data_cleaner.py --input France01.txt --sample 1000 --verbose
        """
    )
    
    parser.add_argument(
        '--input',
        '-i',
        required=True,
        type=Path,
        help='Input CSV file to process'
    )
    
    parser.add_argument(
        '--output-dir',
        '-o',
        type=Path,
        default=Path('output'),
        help='Output directory (default: output/)'
    )
    
    parser.add_argument(
        '--sample',
        '-s',
        type=int,
        default=0,
        help='Process only first N lines (0 = all lines)'
    )
    
    parser.add_argument(
        '--verbose',
        '-v',
        action='store_true',
        help='Enable verbose logging'
    )
    
    parser.add_argument(
        '--keep-null-fields',
        action='store_true',
        help='Keep null/empty fields in output (default: remove for cleaner output)'
    )
    
    parser.add_argument(
        '--keep-sentinel-dates',
        action='store_true',
        help='Keep sentinel dates (1/1/0001) as "0001-01-01T00:00:00" instead of removing them'
    )
    
    args = parser.parse_args()
    
    # Adjust logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Create and run pipeline
    pipeline = DataCleaningPipeline(
        output_dir=args.output_dir,
        sample_size=args.sample,
        keep_null_fields=args.keep_null_fields,
        keep_sentinel_dates=args.keep_sentinel_dates
    )
    
    pipeline.process_file(args.input)


if __name__ == '__main__':
    main()

