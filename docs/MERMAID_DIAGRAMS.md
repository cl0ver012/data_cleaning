# Mermaid Diagrams - Breached Data Standardization Engine

This document contains all system diagrams in Mermaid format. These can be rendered directly in GitHub, GitLab, and most modern markdown viewers.

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    Input[("France01.txt<br/>(200MB+ CSV)")]
    
    subgraph Processing["Processing Pipeline"]
        Parser["Smart Parser<br/>- Split fields<br/>- Fix commas<br/>- Merge timestamp"]
        Normalizers["Field Normalizers<br/>- Timestamps → ISO 8601<br/>- Gender standardization<br/>- Location cleaning<br/>- Relationship mapping"]
        Mapper["Schema Mapper<br/>- Map to ES field names<br/>- Type conversion"]
        Validator["Validator<br/>- Has ID?<br/>- Min fields?<br/>- Valid format?"]
    end
    
    Valid[("valid.ndjson<br/>Elasticsearch Ready")]
    Rejected[("rejected.csv<br/>Manual Review")]
    Log[("processing.log<br/>Statistics")]
    
    Input --> Parser
    Parser --> Normalizers
    Normalizers --> Mapper
    Mapper --> Validator
    
    Validator -->|Valid| Valid
    Validator -->|Invalid| Rejected
    Validator -.->|Stats| Log
    
    style Input fill:#e1f5ff
    style Valid fill:#d4edda
    style Rejected fill:#f8d7da
    style Log fill:#fff3cd
    style Parser fill:#cfe2ff
    style Normalizers fill:#cfe2ff
    style Mapper fill:#cfe2ff
    style Validator fill:#cfe2ff
```

---

## 2. Smart Parser Detailed Flow

```mermaid
flowchart TD
    Start["Raw CSV Line<br/>'33600200222,100000726080055,...,Paris, France,...,5/6/2018 12,00,00 AM,,'"]
    
    Split["Step 1: Naive Split on Comma<br/>Result: 17 fields (expected 13)"]
    
    Check{"Field count<br/>= 13?"}
    
    Perfect["Return as-is<br/>(Perfect case)"]
    
    FindTS["Step 2: Find Timestamp Pattern<br/>Regex: \\d{1,2}/\\d{1,2}/\\d{4}\\s+\\d{1,2}<br/>Found at index: 12"]
    
    MergeTS["Step 3: Reconstruct Timestamp<br/>fields[12] + ':' + fields[13] + ':' + fields[14]<br/>= '5/6/2018 12:00:00 AM'"]
    
    CalcExtra["Step 4: Calculate Over-split<br/>Pre-timestamp fields: 12<br/>Expected: 9<br/>Extra: 3 fields"]
    
    MergeLoc["Step 5: Merge Location Fields<br/>Fields 5-9 merged:<br/>- City: 'Douai, France'<br/>- Location: 'Braine, Picardie, France'"]
    
    Reconstruct["Step 6: Reconstruct Record<br/>13 normalized fields"]
    
    Output["Output: Clean 13-field array"]
    
    Start --> Split
    Split --> Check
    Check -->|Yes| Perfect
    Check -->|No| FindTS
    FindTS --> MergeTS
    MergeTS --> CalcExtra
    CalcExtra --> MergeLoc
    MergeLoc --> Reconstruct
    Reconstruct --> Output
    Perfect --> Output
    
    style Start fill:#e1f5ff
    style Output fill:#d4edda
    style Check fill:#fff3cd
    style Perfect fill:#d4edda
```

---

## 3. Complete Data Pipeline with Error Handling

```mermaid
flowchart TB
    File[("Input File<br/>Streaming Read")]
    
    ReadLine["Read Line"]
    
    subgraph Parse["Parsing Stage"]
        TryParse{"Parse<br/>Success?"}
        ParseOK["Parsed Fields<br/>(13 columns)"]
        ParseFail["Parse Error"]
    end
    
    subgraph Normalize["Normalization Stage"]
        NormTS["Normalize Timestamp<br/>Fix commas, detect sentinel"]
        NormGender["Normalize Gender<br/>male/female/null"]
        NormLoc["Normalize Location<br/>Preserve commas, clean whitespace"]
        NormRel["Normalize Relationship<br/>Standardize terms"]
        NormBday["Normalize Birthday<br/>Full or partial date"]
        NormText["Normalize Text<br/>UTF-8, strip whitespace"]
    end
    
    Map["Map to<br/>Elasticsearch Schema"]
    
    subgraph Validate["Validation Stage"]
        CheckID{"Has<br/>ID?"}
        CheckFields{"≥3 non-empty<br/>fields?"}
        CheckTS{"Valid<br/>timestamp?"}
    end
    
    Buffer["Output Buffer<br/>(1000 records)"]
    
    Valid[("valid.ndjson")]
    Rejected[("rejected.csv<br/>+ error reason")]
    Log[("processing.log")]
    
    File --> ReadLine
    ReadLine --> TryParse
    
    TryParse -->|Yes| ParseOK
    TryParse -->|No| ParseFail
    ParseFail --> Rejected
    
    ParseOK --> NormTS
    ParseOK --> NormGender
    ParseOK --> NormLoc
    ParseOK --> NormRel
    ParseOK --> NormBday
    ParseOK --> NormText
    
    NormTS --> Map
    NormGender --> Map
    NormLoc --> Map
    NormRel --> Map
    NormBday --> Map
    NormText --> Map
    
    Map --> CheckID
    CheckID -->|No| Rejected
    CheckID -->|Yes| CheckFields
    CheckFields -->|No| Rejected
    CheckFields -->|Yes| CheckTS
    CheckTS -->|No| Rejected
    CheckTS -->|Yes| Buffer
    
    Buffer -->|Buffer Full| Valid
    
    ReadLine -.->|Progress| Log
    Valid -.->|Stats| Log
    Rejected -.->|Stats| Log
    
    style File fill:#e1f5ff
    style Valid fill:#d4edda
    style Rejected fill:#f8d7da
    style Log fill:#fff3cd
    style Buffer fill:#cfe2ff
```

---

## 4. Field Normalization Pipeline

```mermaid
flowchart LR
    subgraph Input["Raw Fields"]
        F0["phone_id<br/>'33600200222'"]
        F1["facebook_id<br/>'100000726080055'"]
        F2["first_name<br/>'Ade'"]
        F4["gender<br/>'female'"]
        F5["city<br/>'Douai, France'"]
        F7["relationship<br/>'In a relationship'"]
        F9["timestamp<br/>'5/6/2018 12:00:00 AM'"]
        F12["birthday<br/>'02/29/1960'"]
    end
    
    subgraph Normalizers["Normalizer Functions"]
        N0["normalize_id()"]
        N1["normalize_id()"]
        N2["normalize_text()"]
        N4["normalize_gender()"]
        N5["normalize_location()"]
        N7["normalize_relationship()"]
        N9["normalize_timestamp()"]
        N12["normalize_birthday()"]
    end
    
    subgraph Output["Normalized Output"]
        O0["'33600200222'"]
        O1["'100000726080055'"]
        O2["'Ade'"]
        O4["'female'"]
        O5["'Douai, France'"]
        O7["'in_a_relationship'"]
        O9["'2018-05-06T00:00:00'"]
        O12["'1960-02-29'"]
    end
    
    F0 --> N0 --> O0
    F1 --> N1 --> O1
    F2 --> N2 --> O2
    F4 --> N4 --> O4
    F5 --> N5 --> O5
    F7 --> N7 --> O7
    F9 --> N9 --> O9
    F12 --> N12 --> O12
    
    style Input fill:#e1f5ff
    style Normalizers fill:#cfe2ff
    style Output fill:#d4edda
```

---

## 5. Validation Decision Tree

```mermaid
flowchart TD
    Start["Parsed & Normalized Record"]
    
    CheckID{"Has facebook_id<br/>OR phone_id?"}
    
    CheckMinFields{"Has ≥3<br/>non-empty fields?"}
    
    CheckTS{"Timestamp<br/>valid or null?"}
    
    CheckLength{"All fields within<br/>length limits?"}
    
    Valid["✓ VALID RECORD"]
    
    RejectID["✗ REJECT<br/>'Missing required ID'"]
    RejectFields["✗ REJECT<br/>'Too few valid fields'"]
    RejectTS["✗ REJECT<br/>'Invalid timestamp'"]
    RejectLength["✗ REJECT<br/>'Field too long'"]
    
    WriteValid[("Write to<br/>valid.ndjson")]
    WriteReject[("Write to<br/>rejected.csv")]
    
    Start --> CheckID
    CheckID -->|No| RejectID
    CheckID -->|Yes| CheckMinFields
    CheckMinFields -->|No| RejectFields
    CheckMinFields -->|Yes| CheckTS
    CheckTS -->|No| RejectTS
    CheckTS -->|Yes| CheckLength
    CheckLength -->|No| RejectLength
    CheckLength -->|Yes| Valid
    
    Valid --> WriteValid
    RejectID --> WriteReject
    RejectFields --> WriteReject
    RejectTS --> WriteReject
    RejectLength --> WriteReject
    
    style Start fill:#e1f5ff
    style Valid fill:#d4edda
    style WriteValid fill:#d4edda
    style RejectID fill:#f8d7da
    style RejectFields fill:#f8d7da
    style RejectTS fill:#f8d7da
    style RejectLength fill:#f8d7da
    style WriteReject fill:#f8d7da
    style CheckID fill:#fff3cd
    style CheckMinFields fill:#fff3cd
    style CheckTS fill:#fff3cd
    style CheckLength fill:#fff3cd
```

---

## 6. Module Architecture & Interactions

```mermaid
graph TB
    subgraph CLI["Command Line Interface"]
        Main["main.py<br/>- Parse arguments<br/>- Load config<br/>- Initialize pipeline"]
    end
    
    subgraph Core["Core Pipeline"]
        Pipeline["pipeline.py<br/>- Orchestrator<br/>- Error handling<br/>- Progress tracking"]
    end
    
    subgraph Components["Processing Components"]
        Parser["parser.py<br/>- Smart CSV parsing<br/>- Column reconstruction<br/>- Timestamp fixing"]
        
        Normalizers["normalizers.py<br/>- Field-specific cleaning<br/>- Type conversion<br/>- UTF-8 handling"]
        
        Schema["schema.py<br/>- Field mapping<br/>- ES schema<br/>- Type hints"]
        
        Validator["validator.py<br/>- Validation rules<br/>- Quality checks<br/>- Error messages"]
        
        Output["output.py<br/>- NDJSON writer<br/>- Reject CSV writer<br/>- Log writer"]
    end
    
    subgraph Support["Support Modules"]
        Config["config.py<br/>- YAML loader<br/>- Config validation<br/>- Defaults"]
        
        Utils["utils.py<br/>- Logging<br/>- Progress bars<br/>- Helpers"]
    end
    
    Main --> Pipeline
    Pipeline --> Parser
    Pipeline --> Normalizers
    Pipeline --> Schema
    Pipeline --> Validator
    Pipeline --> Output
    
    Pipeline --> Config
    Pipeline --> Utils
    
    Parser -.uses.-> Utils
    Normalizers -.uses.-> Utils
    Validator -.uses.-> Utils
    Output -.uses.-> Utils
    
    Config -.loads.-> ConfigFile[("config.yaml")]
    Output -.writes.-> ValidFile[("valid.ndjson")]
    Output -.writes.-> RejectFile[("rejected.csv")]
    Output -.writes.-> LogFile[("processing.log")]
    
    style Main fill:#e1f5ff
    style Pipeline fill:#cfe2ff
    style Parser fill:#d4edda
    style Normalizers fill:#d4edda
    style Schema fill:#d4edda
    style Validator fill:#d4edda
    style Output fill:#d4edda
    style Config fill:#fff3cd
    style Utils fill:#fff3cd
```

---

## 7. Memory Management Strategy

```mermaid
flowchart TB
    File["France01.txt (200MB)<br/>Stays on disk, never fully loaded"]
    
    subgraph Memory["Memory Usage (~100MB constant)"]
        Line["Line Buffer<br/>~1KB<br/>(current line)"]
        Working["Working Memory<br/>~2KB<br/>(parsing temp data)"]
        OutputBuf["Output Buffer<br/>~1MB<br/>(1000 records)"]
    end
    
    subgraph Process["Streaming Process"]
        Read["Read 1 line"]
        Parse["Parse line"]
        Normalize["Normalize fields"]
        Buffer["Add to buffer"]
        Check{"Buffer<br/>full?"}
        Flush["Flush to disk"]
        Clear["Clear buffer"]
    end
    
    Output[("valid.ndjson<br/>Written to disk")]
    
    File -.->|Stream| Read
    Read --> Line
    Line --> Parse
    Parse --> Working
    Working --> Normalize
    Normalize --> Buffer
    Buffer --> OutputBuf
    OutputBuf --> Check
    Check -->|No| Read
    Check -->|Yes| Flush
    Flush --> Output
    Flush --> Clear
    Clear --> Read
    
    style File fill:#e1f5ff
    style Memory fill:#fff3cd
    style Output fill:#d4edda
    style Line fill:#cfe2ff
    style Working fill:#cfe2ff
    style OutputBuf fill:#cfe2ff
```

---

## 8. Timestamp Reconstruction Algorithm

```mermaid
flowchart TD
    Input["Raw split:<br/>'5/6/2018 12', '00', '00 AM'"]
    
    Detect["Detect timestamp pattern<br/>Regex: \\d{1,2}/\\d{1,2}/\\d{4}\\s+\\d{1,2}$"]
    
    Check{"Pattern<br/>found?"}
    
    Extract["Extract 3 components:<br/>- date_hour: '5/6/2018 12'<br/>- minute: '00'<br/>- second_ampm: '00 AM'"]
    
    Merge["Merge with colons:<br/>date_hour + ':' + minute + ':' + second_ampm"]
    
    Result["Result: '5/6/2018 12:00:00 AM'"]
    
    Parse["Parse to datetime object"]
    
    CheckSentinel{"Is sentinel<br/>date?<br/>(1/1/0001)"}
    
    ISO["Convert to ISO 8601:<br/>'2018-05-06T00:00:00'"]
    
    Null["Return null<br/>(missing data)"]
    
    Fail["Return null<br/>(parse failed)"]
    
    Input --> Detect
    Detect --> Check
    Check -->|No| Fail
    Check -->|Yes| Extract
    Extract --> Merge
    Merge --> Result
    Result --> Parse
    Parse --> CheckSentinel
    CheckSentinel -->|No| ISO
    CheckSentinel -->|Yes| Null
    
    style Input fill:#e1f5ff
    style ISO fill:#d4edda
    style Null fill:#fff3cd
    style Fail fill:#f8d7da
    style Check fill:#fff3cd
    style CheckSentinel fill:#fff3cd
```

---

## 9. Implementation Phases Timeline

```mermaid
gantt
    title 16-Day Implementation Timeline
    dateFormat YYYY-MM-DD
    
    section Phase 1-2: Foundation
    Core Infrastructure           :p1, 2024-01-01, 2d
    Smart Parser Implementation   :p2, 2024-01-03, 2d
    
    section Phase 3-4: Normalization
    Field Normalizers            :p3, 2024-01-05, 2d
    Schema & Validation          :p4, 2024-01-07, 2d
    
    section Phase 5-6: Pipeline
    Output Writers               :p5, 2024-01-09, 2d
    Pipeline Integration         :p6, 2024-01-11, 2d
    
    section Phase 7-8: Production
    CLI & Testing                :p7, 2024-01-13, 2d
    Refinement & Delivery        :p8, 2024-01-15, 2d
    
    section Milestones
    Architecture Complete        :milestone, m1, 2024-01-01, 0d
    Parser Working               :milestone, m2, 2024-01-04, 0d
    Normalizers Complete         :milestone, m3, 2024-01-08, 0d
    Pipeline Working             :milestone, m4, 2024-01-12, 0d
    Production Ready             :milestone, m5, 2024-01-16, 0d
```

---

## 10. Data Flow with Statistics Tracking

```mermaid
flowchart TB
    subgraph Input
        File[("France01.txt<br/>2,500,000 lines")]
    end
    
    subgraph Processing
        Parse["Parser"]
        Normalize["Normalizers"]
        Validate["Validator"]
    end
    
    subgraph Counters["Statistics Counters"]
        Total["Total Lines: 2,500,000"]
        ParseOK["Parsed: 2,450,000 (98%)"]
        ParseFail["Parse Failed: 50,000 (2%)"]
        ValidOK["Valid: 2,387,500 (97.4%)"]
        ValidFail["Validation Failed: 62,500 (2.6%)"]
    end
    
    subgraph Output
        Valid[("valid.ndjson<br/>2,387,500 records")]
        Rejected[("rejected.csv<br/>112,500 records")]
        Log[("processing.log<br/>Full statistics")]
    end
    
    File --> Parse
    Parse -.->|Count| Total
    Parse -->|Success| Normalize
    Parse -.->|Count| ParseOK
    Parse -->|Failure| Rejected
    Parse -.->|Count| ParseFail
    
    Normalize --> Validate
    Validate -->|Valid| Valid
    Validate -.->|Count| ValidOK
    Validate -->|Invalid| Rejected
    Validate -.->|Count| ValidFail
    
    Total -.-> Log
    ParseOK -.-> Log
    ParseFail -.-> Log
    ValidOK -.-> Log
    ValidFail -.-> Log
    
    style File fill:#e1f5ff
    style Valid fill:#d4edda
    style Rejected fill:#f8d7da
    style Log fill:#fff3cd
    style Counters fill:#fff3cd
```

---

## 11. Schema Mapping Flow

```mermaid
flowchart LR
    subgraph Raw["Raw CSV Fields (positions)"]
        R0["[0] phone_id"]
        R1["[1] facebook_id"]
        R2["[2] first_name"]
        R3["[3] last_name"]
        R4["[4] gender"]
        R5["[5] city"]
        R6["[6] location"]
        R7["[7] relationship"]
        R8["[8] work_bio"]
        R9["[9] last_updated"]
        R12["[12] birthday"]
    end
    
    subgraph Mapping["Schema Mapper<br/>(config-driven)"]
        Map["field_mapping:<br/>phone_id → phone_number<br/>facebook_id → id<br/>city → current_city<br/>relationship → relationship_status<br/>work_bio → work<br/>last_updated → last_updated<br/>birthday → date_of_birth"]
    end
    
    subgraph ES["Elasticsearch Schema"]
        E1["id (keyword)"]
        E0["phone_number (keyword)"]
        E2["first_name (text)"]
        E3["last_name (text)"]
        E4["gender (keyword)"]
        E5["current_city (text)"]
        E6["location (text)"]
        E7["relationship_status (keyword)"]
        E8["work (text)"]
        E9["last_updated (date)"]
        E12["date_of_birth (date)"]
    end
    
    R0 --> Map
    R1 --> Map
    R2 --> Map
    R3 --> Map
    R4 --> Map
    R5 --> Map
    R6 --> Map
    R7 --> Map
    R8 --> Map
    R9 --> Map
    R12 --> Map
    
    Map --> E1
    Map --> E0
    Map --> E2
    Map --> E3
    Map --> E4
    Map --> E5
    Map --> E6
    Map --> E7
    Map --> E8
    Map --> E9
    Map --> E12
    
    style Raw fill:#e1f5ff
    style ES fill:#d4edda
    style Mapping fill:#cfe2ff
```

---

## 12. Error Handling Strategy

```mermaid
flowchart TD
    Start["Process Line"]
    
    Try1["Try: Parse"]
    Catch1{"Parse<br/>Error?"}
    Log1["Log to rejected.csv:<br/>'Parse failed'"]
    Continue1["Continue to next line"]
    
    Try2["Try: Normalize"]
    Catch2{"Normalize<br/>Error?"}
    SetNull["Set field to null"]
    ContinueNorm["Continue normalization"]
    
    Try3["Try: Validate"]
    Catch3{"Validation<br/>Failed?"}
    Log3["Log to rejected.csv:<br/>with specific reason"]
    Continue3["Continue to next line"]
    
    Success["Write to valid.ndjson"]
    
    Start --> Try1
    Try1 --> Catch1
    Catch1 -->|Yes| Log1
    Catch1 -->|No| Try2
    Log1 --> Continue1
    Continue1 --> Start
    
    Try2 --> Catch2
    Catch2 -->|Field Error| SetNull
    Catch2 -->|Fatal Error| Log1
    SetNull --> ContinueNorm
    ContinueNorm --> Try3
    
    Try3 --> Catch3
    Catch3 -->|Failed| Log3
    Catch3 -->|Passed| Success
    Log3 --> Continue3
    Continue3 --> Start
    
    Success --> Start
    
    style Start fill:#e1f5ff
    style Success fill:#d4edda
    style Log1 fill:#f8d7da
    style Log3 fill:#f8d7da
    style SetNull fill:#fff3cd
    style Catch1 fill:#fff3cd
    style Catch2 fill:#fff3cd
    style Catch3 fill:#fff3cd
```

---

## Usage Instructions

### Viewing These Diagrams

**GitHub/GitLab**: Diagrams render automatically when viewing this markdown file.

**VS Code**: Install the "Markdown Preview Mermaid Support" extension.

**Online**: Copy diagram code to https://mermaid.live/ for interactive viewing and editing.

**Documentation Sites**: Most modern documentation generators (MkDocs, Docusaurus, etc.) support Mermaid out of the box.

### Editing Diagrams

1. Copy the diagram code between the \`\`\`mermaid and \`\`\` markers
2. Edit in https://mermaid.live/ for live preview
3. Paste updated code back into this file

### Exporting

Use https://mermaid.live/ to export diagrams as:
- PNG images
- SVG vectors
- PDF documents

---

## Diagram Legend

- 🟦 **Blue** (e1f5ff): Input/Source data
- 🟩 **Green** (d4edda): Success/Valid output
- 🟥 **Red** (f8d7da): Error/Rejected output
- 🟨 **Yellow** (fff3cd): Decision points, logs, or informational
- 🔷 **Light Blue** (cfe2ff): Processing components

---

**Total Diagrams**: 12 comprehensive Mermaid visualizations covering all aspects of the system.

