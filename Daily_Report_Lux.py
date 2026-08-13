import os
import pandas as pd
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
from urllib.parse import quote_plus
from dotenv import load_dotenv
from encrypt_env import decrypt

load_dotenv()

# =========================
# 🔧 CONFIG & CONNECTION
# =========================
DB_CONFIG = {
    "host": decrypt(os.getenv("DB_HOST")),
    "user": decrypt(os.getenv("DB_USER")),
    "password": decrypt(os.getenv("DB_PASSWORD")),
    "database": decrypt(os.getenv("DB_NAME")),
    "port": int(decrypt(os.getenv("DB_PORT", "3306")))
}

encoded_password = quote_plus(DB_CONFIG["password"])

engine = create_engine(
    f"mysql+pymysql://{DB_CONFIG['user']}:{encoded_password}@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}",
    pool_pre_ping=True
)

# =========================
# 📅 DATE LOGIC
# =========================
today = datetime.today().date()
yesterday = today - timedelta(days=1)
d1 = today - timedelta(days=2)
d2 = today - timedelta(days=3)

OUTPUT_FILE = rf"D:\LUX_Reports\Daily_Lux_Report_{yesterday.strftime('%d-%m-%Y')}.xlsx"

# =========================
# 📥 FETCH DATA
# =========================
with engine.connect() as conn:

    # =========================================
    # 1. FETCH DYNAMIC STATES
    # =========================================
    states_query = text("""
        SELECT name 
        FROM states
    """)
    
    all_states_df = pd.read_sql(states_query, conn)
    all_states_list = sorted(
        all_states_df['name'].dropna().unique()
    )

    # =========================================
    # 2. FETCH DYNAMIC REGIONS
    # =========================================
    # (Not used by current report output; kept for future use)
    regions_query = text("""
        SELECT name 
        FROM regions
    """)
    
    all_regions_df = pd.read_sql(regions_query, conn)
    all_regions_list = sorted(
        all_regions_df['name'].dropna().unique()
    )

    # =========================================
    # 3. FETCH FULL DUMP
    # =========================================
    query = text("""
        SELECT
    b.*,
    s.name AS state_name,
    d.name AS district_name,
    r.name AS Region_name,
    pq.first_scan_date
FROM business_users b
LEFT JOIN states s
    ON b.state_id = s.id
LEFT JOIN districts d
    ON b.district_id = d.id
LEFT JOIN regions r
    ON b.region_id = r.id
LEFT JOIN (
    SELECT
        retailer_id,
        DATE(MIN(retailer_scanned_at)) AS first_scan_date
    FROM product_qrs
    WHERE retailer_scanned_at IS NOT NULL
    GROUP BY retailer_id
) pq
    ON pq.retailer_id = b.id
WHERE b.business_type_id = 4
  AND b.created_at < CURDATE()
  AND b.state_id <> 12
    """)

    df = pd.read_sql(query, conn)

# =========================
# 🧹 CLEAN & FILTER
# =========================
df['created_at'] = pd.to_datetime(
    df['created_at']
).dt.date

df['first_login_on'] = pd.to_datetime(
    df['first_login_on'],
    errors='coerce'
).dt.date

df['first_scan_date'] = pd.to_datetime(
    df['first_scan_date'],
    errors='coerce'
).dt.date

# Keep only records up through yesterday.
df = df[df['created_at'] <= yesterday].copy()

df = df[
    df['first_login_on'].isna() |
    (df['first_login_on'] <= yesterday)
].copy()

df = df[
    df['first_scan_date'].isna() |
    (df['first_scan_date'] <= yesterday)
].copy()

df['Verified_Status'] = df['first_login_on'].apply(
    lambda x: 'Verified' if pd.notna(x) else 'Not - Verified'
)
# =========================
# 📊 Retailers_App_data
# =========================

# Downloaded: count of non-blank `first_login_on` per state (up through yesterday)
downloads = (
        df.groupby("state_name")["first_login_on"]
            .count()
)

# QR Scanned (first_scan_date exists)
qr_scanned = (
    df[df["first_scan_date"].notna()]
      .groupby("state_name")["id"]
      .count()
)

# Shop Verified
shop_verified = (
    df[df["shop_verification_status"] == 1]
      .groupby("state_name")["id"]
      .count()
)

retailers_app_data = pd.DataFrame({
    "state_name": all_states_list
})

retailers_app_data["DOWNLOADED"] = (
    retailers_app_data["state_name"]
    .map(downloads)
    .fillna(0)
    .astype(int)
)

retailers_app_data["QR SCANNED"] = (
    retailers_app_data["state_name"]
    .map(qr_scanned)
    .fillna(0)
    .astype(int)
)

retailers_app_data["SHOP VERIFIED"] = (
    retailers_app_data["state_name"]
    .map(shop_verified)
    .fillna(0)
    .astype(int)
)

# Add Total Row

def add_total(target_df, first_col_name):

    num_cols = target_df.select_dtypes(
        include='number'
    ).columns

    total_row = target_df[num_cols].sum().to_dict()

    total_row[first_col_name] = 'TOTAL'

    return pd.concat(
        [target_df, pd.DataFrame([total_row])],
        ignore_index=True
    )

retailers_app_data = add_total(
    retailers_app_data,
    "state_name"
)


# =========================
# 💾 EXCEL EXPORT
# =========================
with pd.ExcelWriter(
    OUTPUT_FILE,
    engine='xlsxwriter'
) as writer:

    # =====================================
    # WRITE SHEETS
    # =====================================
    
    df.to_excel(
        writer,
        sheet_name='Dump_data',
        index=False
    )

    retailers_app_data.to_excel(
        writer,
        sheet_name='Retailers_App_data',
        index=False
    )

    workbook = writer.book

    # =====================================
    # FORMATS
    # =====================================
    yellow_fmt = workbook.add_format({
        'bg_color': '#FFFF00',
        'border': 1,
        'bold': True
    })

    orange_fmt = workbook.add_format({
        'bg_color': '#E26B0A',
        'font_color': '#FFFFFF',
        'bold': True,
        'border': 1
    })

    # =====================================
    # APPLY FORMATTING
    # =====================================
    for sheet_name in [
        'Dump_data',
        'Retailers_App_data'
    ]:

        worksheet = writer.sheets[sheet_name]

        if sheet_name == 'Dump_data':
            data = df
        else:
            data = retailers_app_data

        if data.empty:
            continue

        last_row = len(data)
        last_col = len(data.columns) - 1

        # ---------------------------------
        # HEADER FORMATTING
        # ---------------------------------
        for col in range(last_col + 1):
            worksheet.write(
                0,
                col,
                data.columns[col],
                yellow_fmt
            )

        # ---------------------------------
        # TOTAL ROW FORMATTING (only for Retailers_App_data)
        # ---------------------------------
        if sheet_name == 'Retailers_App_data':
            for col in range(last_col + 1):
                val = data.iloc[-1, col]
                if pd.isna(val):
                    val = ''
                worksheet.write(
                    last_row,
                    col,
                    val,
                    orange_fmt
                )

        # ---------------------------------
        # COLUMN WIDTH
        # ---------------------------------
        worksheet.set_column(0, 0, 25)

# =========================
# DONE
# =========================
print(f"Report Done: {OUTPUT_FILE}")

# =========================
# 📧 SEND EMAIL (Reply-All into the ongoing thread, screenshot + dump attached)
# =========================
from send_lux_report_email import send_report_email

send_report_email(retailers_app_data, OUTPUT_FILE, yesterday)