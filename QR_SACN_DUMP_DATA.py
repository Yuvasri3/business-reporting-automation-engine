"""
QR Scan Data Dump — Automation Script
--------------------------------------
Usage:
    python qr_scan_automation.py
"""

import os
import sys
import logging
from datetime import datetime
from urllib.parse import quote_plus

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from encrypt_env import decrypt

load_dotenv()

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------

DB_CONFIG = {
    "host": decrypt(os.getenv("DB_HOST")),
    "user": decrypt(os.getenv("DB_USER")),
    "password": decrypt(os.getenv("DB_PASSWORD")),
    "database": decrypt(os.getenv("DB_NAME")),
    "port": int(decrypt(os.getenv("DB_PORT", "3306")))
}

# The requested output path
OUTPUT_DIR = r"D:\LUX_Reports"
OUTPUT_FILENAME = f"QR_SCAN_DUMP_DATA_{datetime.now().strftime('%Y_%m_%d')}.xlsx"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, OUTPUT_FILENAME)
LOG_PATH = os.path.join(OUTPUT_DIR, "qr_scan_dump.log")

# ---------------------------------------------------------------------------
# SQL QUERIES
# ---------------------------------------------------------------------------

QUERY1_QR_REPORT = """
SELECT
    u.id AS retailer_id,
    u.user_name,
    u.mobile_number,
    u.shop_name,
    u.shop_address,
    u.pincode,
    s.`name` AS state_name,
    q.sku_code,
    i.`name` AS sku_name,
    q.qr_code,
    q.generated_date,
    q.retailer_scanned_at,
    q.retailer_earning
FROM product_qrs q
JOIN business_users u ON q.retailer_id = u.id
JOIN items i ON q.sku_code = i.sku
JOIN states s ON u.state_id = s.id
WHERE u.business_type_id = 4;
"""

QUERY2_DISTRIBUTOR_MAPPING = """
SELECT
    d.retailer_id,
    d.distributor_id,
    b.user_name AS eshop_name,
    b.sap_code AS distributor_code,
    b.shop_name AS distributor_shop_name
FROM business_users b
JOIN distributor_retailer_mapping d ON b.id = d.distributor_id
WHERE b.business_type_id = 2;
"""

# ---------------------------------------------------------------------------
# LOGGING
# ---------------------------------------------------------------------------

def setup_logging():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(LOG_PATH, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )

# ---------------------------------------------------------------------------
# DB CONNECTION
# ---------------------------------------------------------------------------

def build_engine(config):
    """Builds a SQLAlchemy engine using the PyMySQL driver."""
    password = quote_plus(config["password"])
    conn_str = (
        f"mysql+pymysql://{config['user']}:{password}"
        f"@{config['host']}:{config['port']}/{config['database']}"
    )
    return create_engine(conn_str, pool_pre_ping=True)

# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    setup_logging()
    logging.info("Starting QR scan dump automation")

    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
    except OSError as e:
        logging.error(f"Could not create output directory {OUTPUT_DIR}: {e}")
        sys.exit(1)

    try:
        engine = build_engine(DB_CONFIG)
    except Exception as e:
        logging.error(f"Failed to build DB engine: {e}")
        sys.exit(1)

    try:
        with engine.connect() as conn:
            logging.info("Connected to database. Running QR report query...")
            df_qr = pd.read_sql(text(QUERY1_QR_REPORT), conn)
            logging.info(f"QR report query returned {len(df_qr)} rows")

            logging.info("Running distributor mapping query...")
            df_dist = pd.read_sql(text(QUERY2_DISTRIBUTOR_MAPPING), conn)
            logging.info(f"Distributor mapping query returned {len(df_dist)} rows")
    except Exception as e:
        logging.error(f"Database query failed: {e}")
        sys.exit(1)
    finally:
        engine.dispose()

    # Merge distributor info onto each QR report row via retailer_id.
    # If a retailer maps to more than one distributor, this will fan out
    # into multiple rows per QR code — expected/intended behavior for a flat dump.
    logging.info("Merging QR report with distributor mapping...")
    df_final = df_qr.merge(df_dist, on="retailer_id", how="left")
    logging.info(f"Final dataset: {len(df_final)} rows, {len(df_final.columns)} columns")

    try:
        df_final.to_excel(OUTPUT_PATH, index=False, engine="openpyxl")
        logging.info(f"Report saved to: {OUTPUT_PATH}")
    except Exception as e:
        logging.error(f"Failed to write Excel file: {e}")
        sys.exit(1)

    logging.info("Automation completed successfully.")


if __name__ == "__main__":
    main()