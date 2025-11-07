# Visual Flow Diagrams

## High-Level System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        BREACHED DATA STANDARDIZATION ENGINE                 │
└─────────────────────────────────────────────────────────────────────────────┘

    INPUT                    PROCESSING                   OUTPUT
    
┌──────────┐            ┌──────────────────┐         ┌──────────────┐
│          │            │                  │         │              │
│ France01 │───────────▶│  Smart Parser    │────────▶│ valid.ndjson │
│  .txt    │            │                  │         │              │
│ (200MB)  │            │  - Split fields  │         │ (ES-ready)   │
│          │            │  - Fix commas    │         │              │
└──────────┘            │  - Merge         │         └──────────────┘
                        │    timestamp     │
                        └────────┬─────────┘               │
                                 │                         │
                                 ▼                         │
                        ┌──────────────────┐               │
                        │                  │               │
                        │  Field           │               │
                        │  Normalizers     │               │
                        │                  │               │
                        │  - Timestamps    │               │
                        │  - Gender        │               │
                        │  - Locations     │               │
                        │  - Relationship  │               │
                        │  - Birthday      │               │
                        │  - Text          │               │
                        └────────┬─────────┘               │
                                 │                         │
                                 ▼                         │
                        ┌──────────────────┐               │
                        │                  │               │
                        │  Schema Mapper   │               │
                        │                  │               │
                        │  Input fields    │               │
                        │      ↓           │               │
                        │  ES field names  │               │
                        └────────┬─────────┘               │
                                 │                         │
                                 ▼                         │
                        ┌──────────────────┐               │
                        │                  │               │
                        │   Validator      │               │
                        │                  │               │
                        │  - Has ID?       │               │
                        │  - Min fields?   │               │
                        │  - Valid date?   │               │
                        └────────┬─────────┘               │
                                 │                         │
                     ┌───────────┴───────────┐             │
                     │                       │             │
                   VALID                  INVALID          │
                     │                       │             │
                     ▼                       ▼             │
            ┌────────────────┐      ┌─────────────┐       │
            │  NDJSON Writer │      │ Reject CSV  │       │
            └────────────────┘      └─────────────┘       │
                                            │              │
                                            │              │
                                            ▼              │
                                    ┌──────────────┐       │
                                    │ rejected.csv │       │
                                    │              │       │
                                    │ (for manual  │       │
                                    │  review)     │       │
                                    └──────────────┘       │
                                                           │
                                                           │
                                                           ▼
                                                   ┌──────────────┐
                                                   │processing.log│
                                                   │              │
                                                   │ Statistics & │
                                                   │ Metrics      │
                                                   └──────────────┘
```

---

## Smart Parser Flow (Detailed)

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           SMART CSV PARSER                              │
└─────────────────────────────────────────────────────────────────────────┘

INPUT LINE:
"33600200222,100000726080055,Ade,Lyne,female,Douai, France,Braine, 
 Picardie, France,In a relationship,Centre D'Arras,5/6/2018 12,00,00 AM,,"

    │
    ▼
┌─────────────────────────────────┐
│  STEP 1: Naive Split on Comma  │
└─────────────────────────────────┘
    │
    │   Result: 17 fields (expected 13)
    │   [0] = "33600200222"
    │   [1] = "100000726080055"
    │   [2] = "Ade"
    │   [3] = "Lyne"
    │   [4] = "female"
    │   [5] = "Douai"
    │   [6] = " France"        ◄─┐
    │   [7] = "Braine"           │ Over-split
    │   [8] = " Picardie"        │ location
    │   [9] = " France"        ◄─┘ fields
    │   [10] = "In a relationship"
    │   [11] = "Centre D'Arras"
    │   [12] = "5/6/2018 12"   ◄── Timestamp (date + hour)
    │   [13] = "00"            ◄─┐
    │   [14] = "00 AM"         ◄─┤ Time components
    │   [15] = ""              ◄─┘
    │   [16] = ""
    │
    ▼
┌─────────────────────────────────┐
│  STEP 2: Detect Timestamp       │
│  Pattern: \d{1,2}/\d{1,2}/\d{4} │
│           \s+\d{1,2}             │
└─────────────────────────────────┘
    │
    │   Found at index 12: "5/6/2018 12"
    │
    ▼
┌─────────────────────────────────┐
│  STEP 3: Reconstruct Timestamp  │
└─────────────────────────────────┘
    │
    │   Merge [12] + ":" + [13] + ":" + [14]
    │   = "5/6/2018 12:00:00 AM"
    │
    ▼
┌─────────────────────────────────┐
│  STEP 4: Calculate Over-split   │
└─────────────────────────────────┘
    │
    │   Pre-timestamp fields: 12
    │   Expected: 9
    │   Extra fields: 3
    │
    │   → Fields [5-9] need merging
    │
    ▼
┌─────────────────────────────────┐
│  STEP 5: Merge Location Fields  │
└─────────────────────────────────┘
    │
    │   Merge strategy for location zone:
    │   City [5-6]: "Douai" + ", " + "France" = "Douai, France"
    │   Location [7-9]: "Braine" + ", " + "Picardie" + ", " + "France"
    │                  = "Braine, Picardie, France"
    │
    ▼
┌─────────────────────────────────┐
│  STEP 6: Reconstruct Record     │
└─────────────────────────────────┘
    │
    │   [0] = "33600200222"              (phone_id)
    │   [1] = "100000726080055"          (facebook_id)
    │   [2] = "Ade"                      (first_name)
    │   [3] = "Lyne"                     (last_name)
    │   [4] = "female"                   (gender)
    │   [5] = "Douai, France"            (city) ◄── Merged
    │   [6] = "Braine, Picardie, France" (location) ◄── Merged
    │   [7] = "In a relationship"        (relationship)
    │   [8] = "Centre D'Arras"           (work)
    │   [9] = "5/6/2018 12:00:00 AM"     (timestamp) ◄── Fixed
    │   [10] = ""                        (unknown_1)
    │   [11] = ""                        (unknown_2)
    │   [12] = ""                        (birthday)
    │
    │   ✓ 13 fields (expected)
    │
    ▼
OUTPUT: Normalized 13-field array
```

---

## Field Normalization Pipeline

```
┌──────────────────────────────────────────────────────────────────────────┐
│                      FIELD NORMALIZATION PIPELINE                        │
└──────────────────────────────────────────────────────────────────────────┘

RAW FIELD                NORMALIZER              OUTPUT
────────────────────────────────────────────────────────────────────────

phone_id                normalize_id()          "33600200222"
"33600200222"               │                         │
                            ├─▶ Validate numeric      │
                            └─▶ Keep as string        ▼

facebook_id             normalize_id()          "100000726080055"
"100000726080055"           │                         │
                            ├─▶ Validate numeric      │
                            └─▶ Keep as string        ▼

first_name              normalize_text()        "Ade"
"Ade"                       │                         │
                            ├─▶ Strip whitespace      │
                            ├─▶ Preserve UTF-8        │
                            └─▶ Empty → null          ▼

gender                  normalize_gender()      "female"
"female"                    │                         │
                            ├─▶ Lowercase             │
                            ├─▶ Map variants          │
                            └─▶ Validate              ▼

city                    normalize_location()    "Douai, France"
"Douai, France"             │                         │
                            ├─▶ Strip whitespace      │
                            ├─▶ Preserve commas       │
                            └─▶ Empty → null          ▼

relationship            normalize_relationship() "in_a_relationship"
"In a relationship"         │                         │
                            ├─▶ Lowercase             │
                            ├─▶ Map to standard       │
                            └─▶ Standardize format    ▼

last_updated            normalize_timestamp()   "2018-05-06T00:00:00"
"5/6/2018 12:00:00 AM"      │                         │
                            ├─▶ Parse date            │
                            ├─▶ Check sentinel        │
                            ├─▶ Convert to ISO        │
                            └─▶ Invalid → null        ▼

birthday                normalize_birthday()    "1960-02-29"
"02/29/1960"                │                         │
                            ├─▶ Parse full/partial    │
                            ├─▶ Convert to ISO        │
                            └─▶ Invalid → null        ▼
```

---

## Validation Decision Tree

```
┌──────────────────────────────────────────────────────────────────────────┐
│                         VALIDATION DECISION TREE                         │
└──────────────────────────────────────────────────────────────────────────┘

                        ┌──────────────┐
                        │ Parsed       │
                        │ Record       │
                        └──────┬───────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │ Has facebook_id OR   │
                    │ phone_id?            │
                    └──────┬───────┬───────┘
                           │       │
                         YES      NO
                           │       │
                           │       └──────▶ REJECT: "Missing required ID"
                           │
                           ▼
                    ┌──────────────────────┐
                    │ Has ≥3 non-empty     │
                    │ fields?              │
                    └──────┬───────┬───────┘
                           │       │
                         YES      NO
                           │       │
                           │       └──────▶ REJECT: "Too few valid fields"
                           │
                           ▼
                    ┌──────────────────────┐
                    │ Timestamp valid OR   │
                    │ null?                │
                    └──────┬───────┬───────┘
                           │       │
                         YES      NO
                           │       │
                           │       └──────▶ REJECT: "Invalid timestamp"
                           │
                           ▼
                    ┌──────────────────────┐
                    │ All fields within    │
                    │ length limits?       │
                    └──────┬───────┬───────┘
                           │       │
                         YES      NO
                           │       │
                           │       └──────▶ REJECT: "Field too long"
                           │
                           ▼
                    ┌──────────────────────┐
                    │                      │
                    │    ✓ VALID           │
                    │                      │
                    └──────────────────────┘
                           │
                           ▼
                    Write to valid.ndjson
```

---

## Data Flow with Error Handling

```
┌──────────────────────────────────────────────────────────────────────────┐
│                    DATA FLOW WITH ERROR HANDLING                         │
└──────────────────────────────────────────────────────────────────────────┘

    INPUT FILE (streaming)
           │
           ▼
    ┌──────────────┐
    │ Read Line    │
    └──────┬───────┘
           │
           ├──────────┐
           │          │
           ▼          ▼
    ┌──────────┐   ┌─────────────────┐
    │  Parse   │   │ ParseError      │
    │ Success? │   │ → rejected.csv  │
    └────┬─────┘   └─────────────────┘
         │ YES
         ▼
    ┌──────────────┐
    │ Normalize    │
    │ Fields       │
    └──────┬───────┘
           │
           │ (field-level errors → set to null)
           │
           ▼
    ┌──────────────┐
    │ Map to ES    │
    │ Schema       │
    └──────┬───────┘
           │
           ▼
    ┌──────────────┐
    │ Validate     │
    └──────┬───────┘
           │
           ├──────────┐
           │          │
           ▼          ▼
    ┌──────────┐   ┌─────────────────┐
    │  Valid?  │   │ ValidationError │
    │          │   │ → rejected.csv  │
    └────┬─────┘   └─────────────────┘
         │ YES
         ▼
    ┌──────────────┐
    │ Buffer       │
    │ (1000 recs)  │
    └──────┬───────┘
           │
           ▼ (when buffer full)
    ┌──────────────┐
    │ Write to     │
    │ valid.ndjson │
    └──────────────┘

    Throughout:
    ┌──────────────┐
    │ Log progress │
    │ every 10k    │
    │ lines        │
    └──────────────┘
```

---

## Memory Management Strategy

```
┌──────────────────────────────────────────────────────────────────────────┐
│                       MEMORY MANAGEMENT STRATEGY                         │
└──────────────────────────────────────────────────────────────────────────┘

FILE: France01.txt (200MB)
────────────────────────────────────────────────────────────────────

  ╔════════════════════════════════╗
  ║ NOT LOADED INTO MEMORY!        ║  ← File stays on disk
  ║ (200MB file remains on disk)   ║
  ╚════════════════════════════════╝
                │
                │ Read 1 line at a time
                ▼
        ┌───────────────┐
        │ Line buffer   │
        │ (1 line ~     │  ← Minimal memory (~1KB)
        │  500 bytes)   │
        └───────┬───────┘
                │
                ▼
        ┌───────────────┐
        │ Parse         │
        │ (working      │  ← Temporary (~2KB)
        │  memory)      │
        └───────┬───────┘
                │
                ▼
        ┌───────────────┐
        │ Output buffer │
        │ (1000 records)│  ← ~1MB buffer
        └───────┬───────┘
                │
                │ When buffer full
                ▼
        ┌───────────────┐
        │ Flush to disk │
        │ (valid.ndjson)│
        └───────────────┘
        
        Clear buffer → reuse memory

Total Memory Footprint:
─────────────────────────────────────
• Python interpreter:   ~50MB
• Program code:         ~10MB
• Working buffers:      ~1MB
• Output buffer:        ~1MB
• Overhead:             ~20MB
─────────────────────────────────────
  TOTAL:                ~82MB  ✓

Even with 500MB input file, memory stays constant!
```

---

## Processing Statistics Flow

```
┌──────────────────────────────────────────────────────────────────────────┐
│                     PROCESSING STATISTICS TRACKING                       │
└──────────────────────────────────────────────────────────────────────────┘

During Processing:                      After Processing:
                                        
┌─────────────────┐                    ┌──────────────────────────┐
│ Line Counter    │                    │ SUMMARY STATISTICS       │
│                 │                    │                          │
│ Total: 2,500,000│                    │ Total Lines: 2,500,000   │
│ Valid: 2,387,500│                    │ Valid: 2,387,500 (95.5%) │
│ Rejected: 112,500│                   │ Rejected: 112,500 (4.5%) │
└─────────────────┘                    │                          │
                                       │ ERROR BREAKDOWN:         │
┌─────────────────┐                    │ • Parse failed: 45,000   │
│ Error Tracker   │                    │ • Missing ID: 32,500     │
│                 │                    │ • Too few fields: 25,000 │
│ Parse: 45,000   │                    │ • Invalid date: 10,000   │
│ Validation: 67,500│                  │                          │
└─────────────────┘                    │ FIELD STATISTICS:        │
                                       │ • Gender filled: 89%     │
┌─────────────────┐                    │ • City filled: 67%       │
│ Field Stats     │                    │ • Birthday: 23%          │
│                 │                    │ • Relationship: 45%      │
│ Gender: 89%     │                    │                          │
│ City: 67%       │                    │ PERFORMANCE:             │
│ Birthday: 23%   │                    │ • Time: 8m 32s           │
└─────────────────┘                    │ • Speed: 4,887 lines/sec │
                                       │ • Memory peak: 87MB      │
┌─────────────────┐                    └──────────────────────────┘
│ Performance     │                              │
│                 │                              ▼
│ Start: 10:00:00 │                    ┌──────────────────────────┐
│ Current: 10:08:32│                   │ processing.log           │
│ Lines/sec: 4,887│                    │                          │
└─────────────────┘                    │ [Detailed log entries]   │
                                       └──────────────────────────┘
```

---

## Module Interaction Diagram

```
┌──────────────────────────────────────────────────────────────────────────┐
│                       MODULE INTERACTION DIAGRAM                         │
└──────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────┐
│  main.py (CLI Entry Point)                                              │
│  • Parse command-line arguments                                         │
│  • Load configuration                                                   │
│  • Initialize pipeline                                                  │
│  • Run processing                                                       │
└─────────────────────┬───────────────────────────────────────────────────┘
                      │
                      │ creates
                      ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  pipeline.py (Orchestrator)                                             │
│  • Manages overall flow                                                 │
│  • Coordinates all components                                           │
│  • Error handling                                                       │
└─┬────────┬─────────┬────────┬──────────┬──────────────────────────┬────┘
  │        │         │        │          │                          │
  │ uses   │ uses    │ uses   │ uses     │ uses                    │ uses
  ▼        ▼         ▼        ▼          ▼                          ▼
┌─────┐ ┌───────┐ ┌──────┐ ┌────────┐ ┌────────┐              ┌────────┐
│     │ │       │ │      │ │        │ │        │              │        │
│config│parser normalizer│schema  validator                 │output  │
│.py  │ │.py    │ │s.py  │ │.py     │ │.py     │              │.py     │
│     │ │       │ │      │ │        │ │        │              │        │
└──┬──┘ └───┬───┘ └───┬──┘ └───┬────┘ └───┬────┘              └───┬────┘
   │        │         │        │          │                        │
   │        │         │        │          │                        │
   └────────┴─────────┴────────┴──────────┴────────────────────────┘
                      │
                      │ all use
                      ▼
            ┌──────────────────┐
            │ utils.py         │
            │ • Logging        │
            │ • Progress       │
            │ • Helpers        │
            └──────────────────┘
```

This completes the visual documentation!

