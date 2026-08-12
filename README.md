# Business Reporting Automation Engine

An automated Python-based reporting workflow that extracts business data from MySQL, processes and validates the data using Pandas, generates formatted Excel reports, renders summary images, uploads large reports to Google Drive, and distributes results through Gmail using threaded email conversations.

The project is designed to eliminate repetitive manual reporting tasks and provide a reliable, repeatable daily reporting pipeline.

---

## 📌 Project Overview

The Business Reporting Automation Engine automates the complete reporting lifecycle:

1. Connect to the MySQL database.
2. Extract business and reporting data.
3. Apply date-based filtering and business rules.
4. Transform and aggregate data using Pandas.
5. Generate formatted Excel reports.
6. Generate a visual summary image from the report.
7. Upload large report files to Google Drive.
8. Generate a shareable Drive link.
9. Send the summary through Gmail.
10. Maintain Gmail conversation/thread continuity.
11. Run automatically through Windows Task Scheduler.

### Core Objective

> **Database → Data Processing → Excel → Image Rendering → Google Drive → Gmail → Automated Delivery**

---

# 🏗️ Architecture / Workflow

```text
                    ┌─────────────────────┐
                    │      MySQL DB       │
                    │                     │
                    │ Business / Scan     │
                    │ / Retailer Data     │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │   Python Pipeline   │
                    │                     │
                    │ SQL + Pandas        │
                    │ Data Cleaning       │
                    │ Transformations     │
                    │ Business Rules      │
                    └──────────┬──────────┘
                               │
                               ▼
                 ┌──────────────────────────┐
                 │      Excel Generator     │
                 │                          │
                 │ Dump Data                │
                 │ Summary Data             │
                 │ Formatting               │
                 └────────────┬─────────────┘
                              │
                  ┌───────────┴────────────┐
                  │                        │
                  ▼                        ▼
       ┌────────────────────┐   ┌────────────────────┐
       │  Summary Image      │   │   Excel Report     │
       │  Rendering          │   │   Large File       │
       │  Matplotlib         │   │                    │
       └──────────┬─────────┘   └──────────┬─────────┘
                  │                        │
                  │                        ▼
                  │              ┌──────────────────┐
                  │              │   Google Drive   │
                  │              │                  │
                  │              │ File Upload      │
                  │              │ Sharing          │
                  │              └────────┬─────────┘
                  │                       │
                  └───────────┬───────────┘
                              ▼
                    ┌─────────────────────┐
                    │    Gmail API        │
                    │                     │
                    │ Summary Image       │
                    │ Drive Link          │
                    │ Thread Management   │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │ Automated Delivery  │
                    │                     │
                    │ Windows Task        │
                    │ Scheduler           │
                    └─────────────────────┘