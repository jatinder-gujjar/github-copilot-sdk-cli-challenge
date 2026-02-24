# SDK Challenge — Sonar Auto-Fix Platform

Automated pipeline that ingests SonarQube/SonarCloud code-quality issues via an Excel-based intermediary and resolves them autonomously using the **GitHub Copilot (GHCP) SDK CLI**.

---

## Table of Contents

1. [System Context](#1-system-context)
2. [End-to-End Flow](#2-end-to-end-flow)
3. [Component Architecture — Auto-Fix Application](#3-component-architecture--auto-fix-application)
4. [Excel Issue Schema & Issue Lifecycle](#4-excel-issue-schema--issue-lifecycle)
5. [Sequence Diagram — Fix Execution](#5-sequence-diagram--fix-execution)
6. [Decision Flow — Per-Issue Processing](#6-decision-flow--per-issue-processing)
7. [Deployment View](#7-deployment-view)

---

## 1. System Context

High-level view of all actors and systems involved.

```mermaid
graph TB
    subgraph External["External Systems"]
        SQ["☁️ SonarQube / SonarCloud\n─────────────────\nStatic analysis engine\nHosts code-quality issues\nExposes REST API"]
        GH["🐙 GitHub Repository\n─────────────────\nSource code host\nPR / commit target"]
        GHCP["🤖 GitHub Copilot SDK CLI\n─────────────────\nAI-powered fix engine\nAccepts issue context\nProduces code patches"]
    end

    subgraph Platform["Auto-Fix Platform  (this repo)"]
        DL["📥 Sonar Issue Downloader\n─────────────────\n[Existing Application]\nPolls Sonar REST API\nWrites issues to Excel"]
        XL[("📊 Issues Excel Workbook\n─────────────────\nShared intermediary\nTask queue / audit log")]
        APP["⚙️ Auto-Fix Application\n─────────────────\n[This Application]\nReads open issues\nOrchestrates fix loop\nUpdates status in Excel"]
    end

    DEV["👤 Developer / CI Pipeline"]

    SQ -- "REST API\n(issues, rules, severity)" --> DL
    DL -- "Writes rows\n(one issue = one row)" --> XL
    XL -- "Reads open issues" --> APP
    APP -- "Clones / checks out repo" --> GH
    APP -- "Calls CLI with\nfile + rule + snippet" --> GHCP
    GHCP -- "Returns patch /\nsuggested fix" --> APP
    APP -- "Commits fix,\nopens Pull Request" --> GH
    APP -- "Updates status column\nin Excel" --> XL
    DEV -- "Reviews PR,\nmerges or rejects" --> GH
    DEV -- "Triggers pipeline\nor runs locally" --> APP
```

---

## 2. End-to-End Flow

Macro data flow from Sonar scan to merged fix.

```mermaid
flowchart LR
    A([🔍 Sonar Scan\nruns on repo]) -->|Issues detected| B[Sonar Issue\nDownloader App]
    B -->|Fetches via\nREST API| C[(SonarQube /\nSonarCloud)]
    C -->|JSON issue list| B
    B -->|Appends rows| D[(Excel Workbook\nissues.xlsx)]

    D -->|Read open rows\nStatus = OPEN| E[Auto-Fix\nApplication]

    E -->|For each issue| F{Issue\nactionable?}
    F -- No --> G[Mark SKIPPED\nin Excel]
    F -- Yes --> H[Checkout branch\nin Git repo]

    H --> I[Invoke\nGHCP SDK CLI]
    I -->|Patch output| J{Patch\nvalid?}

    J -- No --> K[Mark FAILED\nin Excel]
    J -- Yes --> L[Apply patch\nto source file]
    L --> M[Run local\nlint / build check]

    M -->|Fails| K
    M -->|Passes| N[Commit & Push\nfix branch]
    N --> O[Open Pull Request\non GitHub]
    O --> P[Mark FIXED /\nPR_RAISED in Excel]

    P --> Q([👤 Developer\nreviews PR])
```

---

## 3. Component Architecture — Auto-Fix Application

Internal modules of the **Auto-Fix Application**.

```mermaid
graph TB
    subgraph APP["⚙️ Auto-Fix Application"]
        direction TB

        subgraph Ingestion["Ingestion Layer"]
            EXR["ExcelReader\n────────────\nLoads issues.xlsx\nFilters by Status = OPEN\nMaps rows → IssueModel"]
        end

        subgraph Orchestration["Orchestration Layer"]
            ORC["IssueOrchestrator\n────────────\nIterates issue queue\nApplies priority order\nHandles retries & back-off"]
            FILT["IssueFilter\n────────────\nRule allow-list check\nSeverity threshold\nLanguage support check"]
        end

        subgraph Execution["Fix Execution Layer"]
            GIT["GitManager\n────────────\nClone / pull repo\nCreate fix branch\nCommit & push patch"]
            CLI["GHCPCLIAdapter\n────────────\nBuilds CLI command\nPasses file + rule + snippet\nParses patch response"]
            VAL["PatchValidator\n────────────\nApplies patch to temp copy\nRuns lint / build hooks\nGo / no-go decision"]
        end

        subgraph Output["Output Layer"]
            PRG["PRGenerator\n────────────\nCreates GitHub PR\nAttaches Sonar issue ref\nAdds review labels"]
            EXW["ExcelWriter\n────────────\nUpdates Status column\nWrites PR URL, timestamp\nRecords fix summary"]
            LOG["Logger / Reporter\n────────────\nStructured JSON logs\nSummary report per run"]
        end
    end

    EXR -->|IssueModel&#91;&#93;| ORC
    ORC --> FILT
    FILT -->|Filtered issues| GIT
    GIT -->|Repo path + branch| CLI
    CLI -->|Raw patch| VAL
    VAL -->|Validated patch| GIT
    GIT -->|Committed branch| PRG
    PRG -->|PR URL| EXW
    VAL -->|Failure reason| EXW
    EXW --> LOG

    classDef layer fill:#1e3a5f,color:#e8f4f8,stroke:#4a90d9
    classDef module fill:#0d2137,color:#cce7ff,stroke:#2a6496
    class Ingestion,Orchestration,Execution,Output layer
    class EXR,ORC,FILT,GIT,CLI,VAL,PRG,EXW,LOG module
```

---

## 4. Excel Issue Schema & Issue Lifecycle

### 4.1 Excel Workbook Structure

```mermaid
erDiagram
    ISSUES_SHEET {
        string  IssueKey        "Sonar issue key (PK)"
        string  ProjectKey      "Sonar project key"
        string  Repository      "GitHub repo (owner/repo)"
        string  Branch          "Target branch"
        string  FilePath        "Relative file path"
        int     StartLine       "Issue start line"
        int     EndLine         "Issue end line"
        string  RuleKey         "e.g. java:S1234"
        string  Severity        "BLOCKER|CRITICAL|MAJOR|MINOR|INFO"
        string  Type            "BUG|VULNERABILITY|CODE_SMELL"
        string  Message         "Sonar issue message"
        string  CodeSnippet     "Offending source lines"
        string  Status          "OPEN|IN_PROGRESS|FIXED|FAILED|SKIPPED"
        string  FixBranch       "Git branch created for fix"
        string  PullRequestURL  "GitHub PR link"
        string  FixSummary      "GHCP fix description"
        datetime CreatedAt      "Row created timestamp"
        datetime UpdatedAt      "Last updated timestamp"
        int     RetryCount      "Number of fix attempts"
    }

    SUMMARY_SHEET {
        datetime RunDate        "Pipeline run date"
        int      TotalIssues    "Issues read this run"
        int      Fixed          "Successfully fixed"
        int      Failed         "Fix attempts failed"
        int      Skipped        "Not actionable"
        string   ReportPath     "Link to detailed log"
    }

    ISSUES_SHEET ||--o{ SUMMARY_SHEET : "aggregated-into"
```

### 4.2 Issue Status Lifecycle

```mermaid
stateDiagram-v2
    [*] --> OPEN : Sonar Downloader\nwrites row

    OPEN --> IN_PROGRESS : Auto-Fix App\npicks up issue

    IN_PROGRESS --> FIXED : Patch applied,\nbuild passes,\nPR opened

    IN_PROGRESS --> FAILED : Patch invalid\nor build fails\n(after max retries)

    IN_PROGRESS --> SKIPPED : Rule not in\nallow-list or\nunsupported language

    FAILED --> IN_PROGRESS : Manual retry\n(reset RetryCount)

    FIXED --> [*] : PR merged\n(Sonar clears issue)

    SKIPPED --> [*] : Acknowledged\nby developer

    note right of IN_PROGRESS
        RetryCount incremented
        on each attempt.
        Max retries = 3 (configurable)
    end note
```

---

## 5. Sequence Diagram — Fix Execution

Detailed interaction between modules for a single issue.

```mermaid
sequenceDiagram
    autonumber

    participant EXR  as ExcelReader
    participant ORC  as IssueOrchestrator
    participant FILT as IssueFilter
    participant GIT  as GitManager
    participant CLI  as GHCP SDK CLI
    participant VAL  as PatchValidator
    participant PRG  as PRGenerator
    participant EXW  as ExcelWriter
    participant GH   as GitHub API

    EXR->>ORC: IssueModel[] (Status=OPEN)
    ORC->>EXW: Set Status = IN_PROGRESS
    ORC->>FILT: Filter(issue)

    alt Issue not actionable
        FILT-->>ORC: Rejected (reason)
        ORC->>EXW: Set Status = SKIPPED
    else Issue actionable
        FILT-->>ORC: Accepted
        ORC->>GIT: CreateFixBranch(repo, branch)
        GIT-->>ORC: branchReady

        ORC->>CLI: ghcp fix --file <path> --rule <key>\n         --line <n> --snippet "<code>"
        CLI-->>ORC: patch.diff (or error)

        alt CLI returns error
            ORC->>EXW: Set Status = FAILED, log error
        else Patch received
            ORC->>VAL: ValidatePatch(patch, repo)
            VAL->>VAL: Apply patch to temp working dir
            VAL->>VAL: Run lint / build hooks

            alt Validation fails
                VAL-->>ORC: Invalid (build error)
                ORC->>GIT: DeleteFixBranch
                ORC->>EXW: Set Status = FAILED, RetryCount++
            else Validation passes
                VAL-->>ORC: Valid
                ORC->>GIT: CommitAndPush(patch, message)
                GIT-->>ORC: commitSHA

                ORC->>PRG: OpenPullRequest(branch, issueKey)
                PRG->>GH: POST /repos/{owner}/{repo}/pulls
                GH-->>PRG: PR URL

                PRG-->>ORC: PR URL
                ORC->>EXW: Set Status = FIXED, PullRequestURL, FixSummary
            end
        end
    end
```

---

## 6. Decision Flow — Per-Issue Processing

Logic the orchestrator applies before invoking the fix engine.

```mermaid
flowchart TD
    A([Issue dequeued\nfrom Excel]) --> B{Status\n= OPEN?}
    B -- No --> Z1([Skip — not OPEN])
    B -- Yes --> C{Rule in\nallow-list?}
    C -- No --> Z2[Mark SKIPPED\nreason: rule excluded]
    C -- Yes --> D{Language\nsupported by GHCP?}
    D -- No --> Z3[Mark SKIPPED\nreason: unsupported language]
    D -- Yes --> E{Severity ≥\nconfigured threshold?}
    E -- No --> Z4[Mark SKIPPED\nreason: below severity threshold]
    E -- Yes --> F{Repo accessible\nand branch exists?}
    F -- No --> Z5[Mark FAILED\nreason: repo/branch error]
    F -- Yes --> G{RetryCount\n< MaxRetries?}
    G -- No --> Z6[Mark FAILED\nreason: max retries exceeded]
    G -- Yes --> H[Invoke GHCP SDK CLI]
    H --> I{Patch\nreturned?}
    I -- No --> J[Increment RetryCount\nSchedule retry]
    I -- Yes --> K{Patch passes\nlint + build?}
    K -- No --> J
    K -- Yes --> L[Commit, Push, Open PR]
    L --> M([Mark FIXED ✅])

    style M fill:#155724,color:#d4edda
    style Z2 fill:#4a4a00,color:#fff3cd
    style Z3 fill:#4a4a00,color:#fff3cd
    style Z4 fill:#4a4a00,color:#fff3cd
    style Z5 fill:#5c1010,color:#f8d7da
    style Z6 fill:#5c1010,color:#f8d7da
    style J  fill:#1a3a5c,color:#cce5ff
```

---

## 7. Deployment View

How the platform components are deployed across environments.

```mermaid
graph TB
    subgraph CI["CI / CD Pipeline  (GitHub Actions)"]
        direction LR
        T1["Trigger:\nSchedule or\nworkflow_dispatch"]
        T1 --> S1["Step 1:\nRun Sonar\nDownloader App"]
        S1 --> S2["Step 2:\nCommit updated\nissues.xlsx"]
        S2 --> S3["Step 3:\nRun Auto-Fix\nApplication"]
        S3 --> S4["Step 4:\nPublish run\nsummary artifact"]
    end

    subgraph Runner["GitHub Actions Runner"]
        direction TB
        R1["🐍 Python / Node runtime\n(Auto-Fix App)"]
        R2["📦 GHCP SDK CLI\n(installed as tool)"]
        R3["🔧 Git client\n(commit & push)"]
        R4["📊 issues.xlsx\n(checked-out from repo\nor mounted volume)"]
        R1 --- R2
        R1 --- R3
        R1 --- R4
    end

    subgraph Secrets["GitHub Repository Secrets"]
        SE1["SONAR_TOKEN"]
        SE2["GHCP_TOKEN / CLI credentials"]
        SE3["GH_PAT  (PR creation)"]
    end

    subgraph Targets["External Targets"]
        SQ2["SonarQube /\nSonarCloud"]
        GH2["GitHub\n(target repos)"]
    end

    CI --> Runner
    Secrets -.->|injected as\nenv vars| Runner
    Runner -->|API calls| SQ2
    Runner -->|git push + PR| GH2
```

---

## Glossary

| Term | Description |
|---|---|
| **GHCP SDK CLI** | GitHub Copilot SDK command-line interface used to generate code fixes |
| **Sonar Issue Downloader** | Existing application that polls the Sonar REST API and writes issues to the Excel workbook |
| **Auto-Fix Application** | New application in this repository; reads Excel, drives the fix loop |
| **IssueModel** | Internal data transfer object representing one row from the Excel sheet |
| **Patch** | A unified diff output produced by the GHCP SDK CLI representing the proposed fix |
| **Fix Branch** | A short-lived Git branch created per issue, named e.g. `autofix/SONAR-1234` |
| **Allow-list** | Configurable set of Sonar rule keys that the Auto-Fix Application is permitted to attempt |

---

## Repository Structure (Proposed)

```
sdk-challenge/
├── README.md                    ← this file (architecture diagrams)
├── config/
│   ├── settings.yaml            ← thresholds, allow-list, retry config
│   └── rules-allowlist.txt      ← Sonar rule keys eligible for auto-fix
├── data/
│   └── issues.xlsx              ← shared Excel workbook (sample)
├── src/
│   ├── ingestion/
│   │   └── excel_reader.py      ← ExcelReader module
│   ├── orchestration/
│   │   ├── orchestrator.py      ← IssueOrchestrator
│   │   └── issue_filter.py      ← IssueFilter
│   ├── execution/
│   │   ├── git_manager.py       ← GitManager
│   │   ├── ghcp_cli_adapter.py  ← GHCPCLIAdapter (wraps SDK CLI)
│   │   └── patch_validator.py   ← PatchValidator
│   └── output/
│       ├── pr_generator.py      ← PRGenerator
│       ├── excel_writer.py      ← ExcelWriter
│       └── logger.py            ← structured logging
├── tests/
└── .github/
    └── workflows/
        └── autofix-pipeline.yml ← CI/CD pipeline definition
```
