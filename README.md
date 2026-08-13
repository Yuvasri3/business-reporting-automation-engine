# Business Reporting Automation Engine

An automated Python-based reporting workflow that extracts business data from MySQL, processes and validates data using Pandas, generates formatted Excel reports, renders summary images, uploads large reports to Google Drive, and distributes results through Gmail using threaded email conversations. All sensitive database and API credentials are stored securely via in-place Fernet symmetric encryption.

The project is designed to eliminate repetitive manual reporting tasks and provide a reliable, repeatable daily reporting pipeline.

---

## 📌 Project Overview

The Business Reporting Automation Engine automates the complete reporting lifecycle:

1. Securely load and decrypt database/email configuration from `.env`.
2. Connect to the MySQL database.
3. Extract business and reporting data.
4. Apply date-based filtering and business rules.
5. Transform and aggregate data using Pandas.
6. Generate formatted Excel reports.
7. Generate a visual summary image from the report.
8. Upload large report files to Google Drive.
9. Generate a shareable Drive link.
10. Send the summary through Gmail.
11. Maintain Gmail conversation/thread continuity.
12. Run automatically through Windows Task Scheduler.

### Core Objective

> **Encrypted Credentials → Database → Data Processing → Excel → Image Rendering → Google Drive → Gmail → Automated Delivery**

---

# 🏗️ Architecture / Workflow

```text
                    ┌─────────────────────┐
                    │  Encrypted .env     │
                    │  & Fernet Key       │
                    └──────────┬──────────┘
                               │
                               ▼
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
```

---

## 🔒 Security & Environment Encryption

All sensitive environment variables in `.env` are encrypted in-place using Fernet AES-128-CBC / HMAC-SHA256 symmetric encryption via `encrypt_env.py`.

---

## 🚀 Key Scripts

- **`encrypt_env.py`**: Encryption/decryption utility for environment variables.
- **`Daily_Report_Lux.py`**: Main daily automation script for extracting data, generating reports, and sending emails.
- **`QR_SACN_DUMP_DATA.py`**: Automated data dump extraction for QR scan metrics.
- **`send_lux_report_email.py`**: Handles Google Drive file uploads and Gmail API email thread delivery.
- **`gmail_auth.py`**: OAuth2 authentication helper for Google API token generation.