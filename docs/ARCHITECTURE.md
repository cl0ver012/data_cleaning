# Breached Data Standardization Engine - Architecture

## Overview
A Python-based data cleaning pipeline to normalize heterogeneous CSV-style breached datasets into a consistent, Elasticsearch-ready format. Handles large files (~500MB), embedded commas, malformed timestamps, and unicode text.

---

## System Architecture

### High-Level Flow
```
Raw CSV File → Parser → Field Normalizers → Validator → Output Writer
                  ↓                                           ↓
              Row Buffer                              Valid Records (NDJSON)
                                                      Rejected Records (CSV)
                                                      Processing Log
```

---

## Core Components

### 1. **Smart CSV Parser** (`parser.py`)
**Purpose**: Ingest malformed CSV files and intelligently reconstruct columns despite embedded commas.

**Key Features**:
- **Streaming reader** for large files (process line-by-line, not loading entire file)
- **Expected column count**: 13 (configurable)
- **Smart column reconstruction**:
  - Count raw splits on comma
  - If > 13 columns, identify timestamp pattern (date followed by "12,00,00 AM/PM")
  - Merge location fields that contain commas (work backward from timestamp)
  - Handle trailing optional birthday field

**Algorithm**:
```python
def parse_line(line):
    1. Split by comma → get raw_fields[]
    2. If len(raw_fields) == 13: return as-is
    3. If len(raw_fields) > 13:
        a. Find timestamp position (regex: "\d{1,2}/\d{1,2}/\d{4} \d{1,2}$")
        b. The 3 fields after timestamp are time components (00, 00, AM/PM)
        c. Merge timestamp: fields[i] + ":" + fields[i+1] + ":" + fields[i+2]
        d. Fields before timestamp that exceed expected count = location with commas
        e. Merge those fields back together
    4. Return normalized 13-field array
```

**Input**: Raw text line  
**Output**: List of 13+ fields (if successful) or None (if parsing fails)

---

### 2. **Field Normalizers** (`normalizers.py`)
Individual functions to clean and standardize each field type.

#### a. `normalize_timestamp(timestamp_str)`
- Fix comma-separated time: "6/29/2018 12,00,00 AM" → "6/29/2018 12:00:00 AM"
- Detect sentinel: "1/1/0001 12:00:00 AM" → `None` or `""`
- Parse and validate date format
- Output: ISO 8601 string (`YYYY-MM-DDTHH:MM:SS`) or `null`

#### b. `normalize_gender(gender_str)`
- Standardize: "male" → "male", "female" → "female", "Male" → "male"
- Empty or unrecognized → `null`
- Output: "male" | "female" | `null`

#### c. `normalize_location(location_str)`
- Keep as-is (already merged by parser)
- Strip extra whitespace
- Output: cleaned string or `null`

#### d. `normalize_relationship(relationship_str)`
- Standardize common values:
  - "Single" → "single"
  - "Married" → "married"
  - "In a relationship" → "in_a_relationship"
  - "Divorced" → "divorced"
  - "In a civil union" → "civil_union"
  - "Separated" → "separated"
- Output: standardized string or `null`

#### e. `normalize_birthday(birthday_str)`
- Parse "MM/DD/YYYY" → full date
- Parse "MM/DD" → month/day only (store as object or "MM-DD")
- Invalid → `null`
- Output: ISO date string or partial date string

#### f. `normalize_text(text_str)`
- Strip leading/trailing whitespace
- Preserve UTF-8 encoding
- Keep empty → `null`
- Output: string or `null`

#### g. `normalize_id(id_str)`
- Validate numeric ID
- Empty → generate UUID or skip record
- Output: string representation of ID

---

### 3. **Schema Mapper** (`schema.py`)
Maps parsed fields to Elasticsearch field names.

**Input Schema** (from observed data):
```python
RAW_FIELDS = [
    "phone_id",           # 0
    "facebook_id",        # 1
    "first_name",         # 2
    "last_name",          # 3
    "gender",             # 4
    "city",               # 5
    "location",           # 6
    "relationship",       # 7
    "work_bio",           # 8
    "last_updated",       # 9
    "unknown_field_1",    # 10
    "unknown_field_2",    # 11
    "birthday"            # 12 (optional)
]
```

**Elasticsearch Target Schema**:
```python
ES_SCHEMA = {
    "id": "facebook_id",              # Primary identifier
    "phone_number": "phone_id",       
    "first_name": "first_name",
    "last_name": "last_name",
    "gender": "gender",
    "current_city": "city",
    "location": "location",
    "relationship_status": "relationship",
    "work": "work_bio",
    "last_updated": "last_updated",
    "date_of_birth": "birthday",
    # Add more as schema evolves
}
```

**Function**: `map_to_elasticsearch(parsed_record)` returns dict with ES field names.

---

### 4. **Validator** (`validator.py`)
Determines if a record is valid or should be rejected.

**Validation Rules**:
1. Must have a valid `facebook_id` or `phone_id` (primary key requirement)
2. At least 3 non-empty fields total (avoid completely empty rows)
3. Timestamp must be valid or null (not malformed)
4. Record must have been successfully parsed (13 fields extracted)

**Output**:
- `is_valid`: Boolean
- `errors`: List of error messages (for logging)

---

### 5. **Output Writers** (`output.py`)

#### a. `NDJSONWriter`
- Writes valid records to `.ndjson` file
- One JSON object per line
- UTF-8 encoding
- Flushes buffer periodically

#### b. `RejectWriter`
- Writes rejected records to separate CSV file
- Includes original line + error reason
- Format: `original_line, error_reason`

#### c. `LogWriter`
- Writes processing statistics:
  - Total lines processed
  - Valid records
  - Rejected records
  - Common error types
  - Processing time

---

### 6. **Main Pipeline** (`pipeline.py`)
Orchestrates the entire process.

```python
class DataCleaningPipeline:
    def __init__(self, config):
        self.parser = SmartCSVParser(config)
        self.normalizers = FieldNormalizers()
        self.schema_mapper = SchemaMapper()
        self.validator = Validator()
        self.output_writer = NDJSONWriter(config.output_path)
        self.reject_writer = RejectWriter(config.reject_path)
        self.logger = LogWriter()
        
    def process_file(self, input_file):
        """
        Stream process large file line-by-line
        """
        with open(input_file, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                try:
                    # Parse
                    fields = self.parser.parse_line(line)
                    if fields is None:
                        self.reject_writer.write(line, line_num, "Parse failed")
                        continue
                    
                    # Normalize
                    normalized = self.normalizers.normalize_all(fields)
                    
                    # Map to ES schema
                    es_record = self.schema_mapper.map(normalized)
                    
                    # Validate
                    is_valid, errors = self.validator.validate(es_record)
                    
                    if is_valid:
                        self.output_writer.write(es_record)
                    else:
                        self.reject_writer.write(line, line_num, "; ".join(errors))
                        
                except Exception as e:
                    self.reject_writer.write(line, line_num, f"Exception: {str(e)}")
                
                # Progress logging
                if line_num % 10000 == 0:
                    self.logger.log_progress(line_num)
        
        # Final summary
        self.logger.log_summary()
```

---

## Advanced Features

### 7. **Configuration Manager** (`config.py`)
YAML/JSON config file for flexibility:

```yaml
input:
  encoding: utf-8
  expected_columns: 13
  chunk_size: 10000  # for buffered writing

parsing:
  timestamp_pattern: '\d{1,2}/\d{1,2}/\d{4} \d{1,2}'
  sentinel_date: '1/1/0001'
  
validation:
  require_id: true
  min_non_empty_fields: 3
  
output:
  valid_records: output/valid.ndjson
  rejected_records: output/rejected.csv
  log_file: output/processing.log
  
elasticsearch:
  field_mapping:
    facebook_id: id
    phone_id: phone_number
    # ... etc
```

---

### 8. **Performance Optimizations**

#### Memory Management
- **Streaming I/O**: Never load entire file into memory
- **Buffered writes**: Write in chunks (e.g., 1000 records)
- **Generator patterns**: Use `yield` for line processing

#### Speed Optimizations
- **Compiled regex**: Pre-compile all regex patterns
- **String interning**: For repeated values (gender, relationship)
- **Multiprocessing** (optional): Split file into chunks, process in parallel

#### Progress Tracking
- Log every N records (e.g., 10,000)
- Show percentage complete (if file size known)
- Estimate time remaining

---

### 9. **Error Handling Strategy**

#### Levels
1. **Line-level errors**: Skip line, log to rejects, continue
2. **Field-level errors**: Set field to `null`, keep record if still valid
3. **Fatal errors**: File not found, disk full → abort with clear message

#### Reject File Format
```csv
line_number,original_data,error_reason
42,"3622319335,100025633510841,...","Missing required ID field"
```

---

## Testing Strategy

### Unit Tests
- Test each normalizer function independently
- Test parser with various malformed inputs
- Test validator logic

### Integration Tests
- Test full pipeline with small sample files
- Test edge cases: empty file, single line, all rejects

### Performance Tests
- Benchmark with 100MB, 500MB files
- Memory profiling
- CPU profiling

---

## File Structure

```
data_cleaning/
├── src/
│   ├── __init__.py
│   ├── pipeline.py          # Main orchestrator
│   ├── parser.py            # Smart CSV parser
│   ├── normalizers.py       # Field normalization functions
│   ├── schema.py            # Schema mapping
│   ├── validator.py         # Record validation
│   ├── output.py            # Output writers
│   ├── config.py            # Configuration loader
│   └── utils.py             # Helper functions
├── tests/
│   ├── test_parser.py
│   ├── test_normalizers.py
│   ├── test_validator.py
│   └── test_pipeline.py
├── config/
│   └── default_config.yaml
├── output/
│   ├── valid.ndjson          # Generated output
│   ├── rejected.csv          # Generated rejects
│   └── processing.log        # Generated log
├── requirements.txt
├── README.md
├── ARCHITECTURE.md (this file)
└── main.py                   # CLI entry point
```

---

## CLI Interface

```bash
# Basic usage
python main.py --input France01.txt --output output/france01.ndjson

# With config
python main.py --input France01.txt --config config/custom.yaml

# Dry run (parse only, no output)
python main.py --input France01.txt --dry-run --sample 1000

# Verbose logging
python main.py --input France01.txt --verbose
```

---

## Phase 2 Considerations (Future)

### Entity Resolution
- Deduplicate across datasets
- Match on: phone_id, facebook_id, name+birthday
- Simple exact matching (not fuzzy at this stage)
- Output merge recommendations

### Elasticsearch Integration
- Direct upload via Elasticsearch Python client
- Bulk indexing API
- Index management (create/update mappings)

### Web Interface
- Upload files via web form
- Monitor processing progress
- Download results
- View reject statistics

---

## Success Metrics

1. **Parse Rate**: Target >95% of lines successfully parsed
2. **Valid Record Rate**: Target >90% of parsed records pass validation
3. **Performance**: Process 500MB file in <10 minutes on standard hardware
4. **Memory**: Peak memory usage <500MB regardless of file size
5. **Data Quality**: Manual review of sample outputs shows correct field mapping

---

## Dependencies

```
Python 3.8+
- Standard library (csv, json, re, logging, argparse)
- PyYAML (for config)
- python-dateutil (for date parsing)
- Optional: tqdm (progress bars)
- Optional: elasticsearch (for phase 2)
```

---

## Key Design Principles

1. **Defensive Programming**: Never crash on bad input, always log and continue
2. **Streaming First**: Handle files larger than available RAM
3. **Observable**: Clear logging, progress indicators, statistics
4. **Configurable**: Easy to adjust for new datasets without code changes
5. **Testable**: Pure functions, dependency injection, clear interfaces
6. **Maintainable**: Clear separation of concerns, documented code

---

## Known Limitations & Future Work

### Current Limitations
- Fixed 13-column assumption (configurable but not auto-detected)
- No fuzzy matching for entity resolution
- No automatic header detection/mapping
- Single-threaded processing (multiprocessing TBD)

### Future Enhancements
- Auto-detect column structure from data patterns
- ML-based field type detection
- Parallel processing for multiple files
- Real-time processing dashboard
- Direct Elasticsearch integration
- Schema version management

