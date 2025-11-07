# Quick Reference Guide - Data Cleaning Engine

## File Structure (After Implementation)

```
data_cleaning/
├── src/
│   ├── __init__.py
│   ├── pipeline.py          # Main orchestrator
│   ├── parser.py            # Smart CSV parser
│   ├── normalizers.py       # Field normalization
│   ├── schema.py            # Elasticsearch mapping
│   ├── validator.py         # Record validation
│   ├── output.py            # Writers (NDJSON, CSV, log)
│   ├── config.py            # Configuration loader
│   └── utils.py             # Helpers
├── tests/
│   └── test_*.py            # Test files
├── config/
│   └── default.yaml         # Configuration
├── output/                  # Generated outputs
├── docs/
│   ├── ARCHITECTURE.md
│   ├── PARSING_ALGORITHM_SPEC.md
│   ├── IMPLEMENTATION_ROADMAP.md
│   ├── EXECUTIVE_SUMMARY.md
│   └── QUICK_REFERENCE.md (this file)
├── requirements.txt
├── README.md
├── main.py                  # CLI entry point
└── France01.txt             # Sample data
```

---

## Common Commands

### Basic Usage
```bash
# Process a file with defaults
python main.py --input France01.txt

# Specify output location
python main.py --input France01.txt --output results/france01.ndjson

# Use custom configuration
python main.py --input France01.txt --config config/custom.yaml

# Process first 1000 lines (testing)
python main.py --input France01.txt --sample 1000

# Verbose output
python main.py --input France01.txt --verbose

# Dry run (parse only, no output files)
python main.py --input France01.txt --dry-run
```

### Development & Testing
```bash
# Run all tests
pytest tests/

# Run specific test file
pytest tests/test_parser.py

# Run with coverage
pytest --cov=src tests/

# Lint code
pylint src/

# Format code
black src/
```

### Performance Analysis
```bash
# Memory profiling
python -m memory_profiler main.py --input France01.txt

# Time profiling
python -m cProfile -o profile.stats main.py --input France01.txt

# View profile
python -m pstats profile.stats
```

---

## Data Structure Reference

### Input CSV Structure (Expected 13 Columns)

| Index | Field Name | Example | Notes |
|-------|------------|---------|-------|
| 0 | phone_id | 33600200222 | Numeric ID |
| 1 | facebook_id | 100000726080055 | Numeric ID, can be 10-15 digits |
| 2 | first_name | Ade | Can have diacritics |
| 3 | last_name | Lyne | Can have diacritics |
| 4 | gender | female | "male", "female", or empty |
| 5 | city | Douai, France | **Can contain commas** |
| 6 | location | Braine, Picardie, France | **Can contain commas** |
| 7 | relationship | In a relationship | Various terms |
| 8 | work_bio | Centre Hospitalier D'Arras | Free text |
| 9 | last_updated | 5/6/2018 12,00,00 AM | **Malformed timestamp** |
| 10 | unknown_1 | (empty) | Often empty |
| 11 | unknown_2 | (empty) | Often empty |
| 12 | birthday | 02/29/1960 or 02/29 | Optional, full or partial date |

### Output Elasticsearch Schema

```json
{
  "id": "100000726080055",
  "phone_number": "33600200222",
  "first_name": "Ade",
  "last_name": "Lyne",
  "gender": "female",
  "current_city": "Douai, France",
  "location": "Braine, Picardie, France",
  "relationship_status": "in_a_relationship",
  "work": "Centre Hospitalier D'Arras",
  "last_updated": "2018-05-06T00:00:00",
  "date_of_birth": "1960-02-29"
}
```

---

## Configuration Options

### config/default.yaml

```yaml
# Input settings
input:
  encoding: utf-8
  expected_columns: 13
  
# Parsing settings
parsing:
  timestamp_position: 9
  timestamp_pattern: '\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}'
  sentinel_date: '1/1/0001'
  
# Validation settings
validation:
  require_id: true
  min_non_empty_fields: 3
  
# Output settings
output:
  valid_records: output/valid.ndjson
  rejected_records: output/rejected.csv
  log_file: output/processing.log
  buffer_size: 1000
  
# Field mapping (input → Elasticsearch)
field_mapping:
  phone_id: phone_number
  facebook_id: id
  first_name: first_name
  last_name: last_name
  gender: gender
  city: current_city
  location: location
  relationship: relationship_status
  work_bio: work
  last_updated: last_updated
  birthday: date_of_birth
```

---

## Normalizer Reference

### normalize_timestamp(value)
**Input**: `"5/6/2018 12,00,00 AM"` or `"5/6/2018 12:00:00 AM"`  
**Output**: `"2018-05-06T00:00:00"` or `None`

**Rules**:
- Fix comma-separated time → colon-separated
- Detect sentinel `"1/1/0001 12:00:00 AM"` → `None`
- Convert to ISO 8601 format
- Invalid dates → `None`

---

### normalize_gender(value)
**Input**: `"male"`, `"Male"`, `"female"`, `"Female"`, `""`  
**Output**: `"male"`, `"female"`, or `None`

**Rules**:
- Case-insensitive normalization
- Empty or unrecognized → `None`

---

### normalize_relationship(value)
**Input**: Various terms  
**Output**: Standardized term or `None`

**Mapping**:
- `"Single"` → `"single"`
- `"Married"` → `"married"`
- `"Divorced"` → `"divorced"`
- `"In a relationship"` → `"in_a_relationship"`
- `"In a civil union"` → `"civil_union"`
- `"Separated"` → `"separated"`
- Empty → `None`

---

### normalize_birthday(value)
**Input**: `"02/29/1960"` or `"02/29"` or `""`  
**Output**: `"1960-02-29"` or `"--02-29"` or `None`

**Rules**:
- Full date (MM/DD/YYYY) → ISO format (YYYY-MM-DD)
- Partial date (MM/DD) → ISO partial format (--MM-DD)
- Invalid → `None`

---

### normalize_location(value)
**Input**: `"Paris, France"` or `" Braine, Picardie, France "`  
**Output**: `"Paris, France"` or `"Braine, Picardie, France"`

**Rules**:
- Preserve commas (they're legitimate)
- Strip leading/trailing whitespace
- Empty → `None`

---

### normalize_text(value)
**Input**: Any UTF-8 text  
**Output**: Cleaned text or `None`

**Rules**:
- Strip leading/trailing whitespace
- Preserve diacritics and non-Latin scripts
- Empty → `None`

---

### normalize_id(value)
**Input**: `"100000726080055"` or `""`  
**Output**: `"100000726080055"` or `None`

**Rules**:
- Validate numeric format
- Empty → `None`

---

## Error Messages Reference

### Parse Errors
| Error | Meaning | Action |
|-------|---------|--------|
| `"Parse failed"` | Cannot split into fields | Check line format |
| `"No timestamp found"` | Cannot detect timestamp pattern | Verify timestamp exists |
| `"Field count mismatch"` | Too few or too many fields after parsing | Manual review |

### Validation Errors
| Error | Meaning | Action |
|-------|---------|--------|
| `"Missing required ID"` | No facebook_id or phone_id | Add ID or skip record |
| `"Too few valid fields"` | Most fields are empty | Check data quality |
| `"Invalid timestamp format"` | Timestamp cannot be parsed | Fix timestamp |

---

## Troubleshooting

### Problem: Low Parse Rate (<80%)
**Symptoms**: Many lines in rejected.csv with "Parse failed"

**Solutions**:
1. Check if file has unexpected structure
2. Verify timestamp pattern in config
3. Adjust `expected_columns` in config
4. Review sample rejected lines for patterns

---

### Problem: High Memory Usage
**Symptoms**: Process crashes or becomes slow

**Solutions**:
1. Reduce `buffer_size` in config (default 1000 → 500)
2. Ensure streaming mode is enabled (not loading entire file)
3. Check for memory leaks in custom normalizers
4. Process file in chunks

---

### Problem: Slow Processing
**Symptoms**: Processing takes >20 minutes for 500MB file

**Solutions**:
1. Profile code: `python -m cProfile main.py`
2. Check disk I/O (slow HDD vs SSD)
3. Optimize regex patterns (pre-compile)
4. Consider multiprocessing for very large files

---

### Problem: Many Rejected Records
**Symptoms**: >10% of records in rejected.csv

**Solutions**:
1. Review top 20 rejected records
2. Identify common error patterns
3. Adjust validation rules in config
4. Add custom normalizers for problematic fields

---

## Testing Checklist

### Before Full Run
- [ ] Test with first 100 lines: `python main.py --input France01.txt --sample 100`
- [ ] Check output format: `head -5 output/valid.ndjson`
- [ ] Review rejects: `head -10 output/rejected.csv`
- [ ] Verify field mapping matches Elasticsearch schema

### After Full Run
- [ ] Check processing log for statistics
- [ ] Verify file sizes are reasonable
- [ ] Spot-check 10 random output records
- [ ] Review reject file for patterns
- [ ] Test loading NDJSON into Elasticsearch

---

## Performance Benchmarks

### Expected Performance (on modern hardware)

| File Size | Records | Processing Time | Memory Usage |
|-----------|---------|----------------|--------------|
| 50MB | ~500K | 2 minutes | <200MB |
| 200MB | ~2M | 8 minutes | <400MB |
| 500MB | ~5M | 20 minutes | <500MB |

### Hardware Assumptions
- **CPU**: Intel i5 or equivalent
- **RAM**: 8GB
- **Disk**: SSD (HDD will be slower)

---

## Integration with Elasticsearch

### Step 1: Verify NDJSON Format
```bash
# Check if valid JSON
head -1 output/valid.ndjson | python -m json.tool
```

### Step 2: Create Elasticsearch Index
```bash
curl -X PUT "localhost:9200/breached_data" -H 'Content-Type: application/json' -d'
{
  "mappings": {
    "properties": {
      "id": { "type": "keyword" },
      "phone_number": { "type": "keyword" },
      "first_name": { "type": "text" },
      "last_name": { "type": "text" },
      "gender": { "type": "keyword" },
      "current_city": { "type": "text" },
      "location": { "type": "text" },
      "relationship_status": { "type": "keyword" },
      "work": { "type": "text" },
      "last_updated": { "type": "date" },
      "date_of_birth": { "type": "date" }
    }
  }
}
'
```

### Step 3: Bulk Import
```bash
curl -X POST "localhost:9200/breached_data/_bulk" -H 'Content-Type: application/x-ndjson' --data-binary @output/valid.ndjson
```

---

## Common Patterns in Data

### Pattern 1: Sentinel Date
```
Input:  1/1/0001 12,00,00 AM
Output: null
Reason: .NET default date, not a real value
```

### Pattern 2: Location with Commas
```
Input:  Braine, Picardie, France
Output: Braine, Picardie, France (preserved)
Reason: Legitimate commas in location name
```

### Pattern 3: Malformed Timestamp
```
Input:  5/6/2018 12,00,00 AM
Output: 2018-05-06T00:00:00
Reason: Commas should be colons in time
```

### Pattern 4: Partial Birthday
```
Input:  02/29
Output: --02-29
Reason: Month/day only, no year provided
```

### Pattern 5: Unicode Names
```
Input:  István Miklós
Output: István Miklós (preserved)
Reason: UTF-8 encoding maintained
```

---

## Maintenance Tasks

### Weekly
- Review rejected.csv for new patterns
- Update configuration if needed
- Check processing logs for errors

### Monthly
- Optimize based on reject patterns
- Update field mappings for new data sources
- Performance tuning if needed

### Quarterly
- Review architecture for improvements
- Update dependencies
- Add new normalizers for new data types

---

## Support & Resources

### Documentation
- **ARCHITECTURE.md**: System design
- **PARSING_ALGORITHM_SPEC.md**: Technical details on parser
- **IMPLEMENTATION_ROADMAP.md**: Development plan
- **EXECUTIVE_SUMMARY.md**: High-level overview

### Code Examples
- See `tests/` directory for usage examples
- See `src/` directory for implementation

### Getting Help
1. Check this quick reference
2. Review relevant documentation
3. Check rejected.csv for error messages
4. Review processing.log for statistics

---

## Version History

### v1.0 (Current)
- Smart CSV parser with embedded comma handling
- Field normalizers for all data types
- Elasticsearch schema mapping
- NDJSON, reject, and log outputs
- CLI interface

### Future (v2.0)
- Entity resolution across datasets
- Direct Elasticsearch integration
- Web interface
- Multiprocessing support

