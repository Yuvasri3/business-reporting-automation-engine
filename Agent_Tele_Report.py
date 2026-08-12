import pandas as pd
import random
from collections import defaultdict
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Alignment
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text

# -----------------------------
# 🔧 AUTO DATE
# -----------------------------
today = datetime.today()
yesterday = today - timedelta(days=1)

start_date = yesterday.strftime('%Y-%m-%d 00:00:00')
end_date = today.strftime('%Y-%m-%d 00:00:00')

DATE_COL = yesterday.strftime('%d %b')

OUTPUT_FILE = rf"D:\LUX_Reports\Agent_{yesterday.strftime('%d_%b')}_Output.xlsx"

# -----------------------------
# 🔧 DB CONNECTION
# -----------------------------
engine = create_engine(
    "mysql+pymysql://DAuser:DA%40SMPL2026@64.227.149.129:3306/luxLiveDB"
)

# -----------------------------
# 🔧 QUERY
# -----------------------------
QUERY = f"""
SELECT 
    s.name AS state_name,
    COUNT(*) AS total_download_count
FROM business_users b
JOIN states s ON b.state_id = s.id
WHERE b.first_login_on >= '{start_date}'
  AND b.first_login_on < '{end_date}'
  AND b.business_type_id = 4
GROUP BY s.name;
"""

# -----------------------------
# 📥 FETCH DATA
# -----------------------------
with engine.connect() as conn:
    df_input = pd.read_sql(text(QUERY), conn)

# -----------------------------
# 🧠 NORMALIZE STATE
# -----------------------------
def normalize_state(s):
    if s.lower() == "uttarkhand":
        return "Uttarakhand"
    return s.strip()

df_input["state_name"] = df_input["state_name"].apply(normalize_state)

# -----------------------------
# 🧠 EXTRACT STATES
# -----------------------------
def extract_states(agent_state_str, valid_states):
    return [s for s in valid_states if s.lower() in agent_state_str.lower()]

valid_states = df_input["state_name"].unique().tolist()

# -----------------------------
# 👥 AGENTS
# -----------------------------
AGENTS = [
    ("Badugu Shara", "Andhra Pradesh and Telangana", "Telugu"),
    ("Naveen M", "Tamil Nadu", "Tamil"),
    ("Gourav Nath", "Maharashtra", "Hindi"),
    ("Abhijeet Kumar Singh", "Haryana", "Hindi"),
    ("DevikA V V", "Goa and Rajasthan", "Hindi"),
    ("DivyAnsh", "Bihar and Odisha", "Hindi"),
    ("Masood Karim Laskar", "Chhattisgarh", "Hindi"),
    ("Muffasir Nawaz Khan", "Delhi", "Hindi"),
    ("Sanjeet Kumar Gaur", "Assam and Rajasthan", "Hindi"),
    ("Hrishikesh Harish Basutkar", "Gujarat", "Hindi"),
    ("Shilpa R", "Tripura and Rajasthan", "Hindi"),
    ("Priti Sahu", "Punjab", "Hindi"),
    ("Gangadhar G", "Rajasthan", "Hindi"),
    ("Nikesh Singh", "Chandigarh and Uttar Pradesh", "Hindi"),
    ("Neha Shrivastava", "Maharashtra", "Hindi/Marathi"),
    ("Salman Sharif", "Karnataka", "Kannada"),
    ("Ruma Kumari", "Haryana", "Hindi"),
    ("Amaresh Kumar", "West Bengal", "Hindi"),
    ("Kajal Kumari", "Madhya Pradesh", "Hindi"),
    ("Divya Rajasekaran", "Uttar Pradesh", "Hindi"),
    ("Shalini Yadav", "Jammu & Kashmir and Uttar Pradesh", "Hindi"),
    ("Rohan", "Uttarkhand and Uttar Pradesh", "Hindi"),
    ("Supritam", "Jharkhand", "Hindi"),
    ("Roshan", "Kerala", "Malayalam"),
    ("Shashi", "Himachal Pradesh", "Hindi")
]

DISPOSITIONS = [
    "New Retailer Onboarded",
    "Already Retailer Onboarded",
    "RNR (Ring Not Respond)",
    "Switched Off",
    "Wrong Number",
    "Call Back",
    "Interested Follow-Up Later",
    "Link Shared",
    "Other Enquiry"
]

# -----------------------------
# 🧠 STATE → AGENT MAP
# -----------------------------
state_agents_map = defaultdict(list)

for agent_name, state, region in AGENTS:
    states = extract_states(state, valid_states)

    for s in states:
        state_agents_map[s].append(agent_name)

# -----------------------------
# 📄 CREATE EXCEL
# -----------------------------
wb = Workbook()
ws = wb.active
ws.title = "Assignment"

headers = ["AGENT_NAME", "STATE", "REGION", "DISPOSITION", DATE_COL]
ws.append(headers)

yellow_fill = PatternFill(
    start_color="FFFF00",
    end_color="FFFF00",
    fill_type="solid"
)

row_num = 2

# -----------------------------
# ⚙️ MAIN LOGIC
# -----------------------------
for agent_name, state, region in AGENTS:

    states = extract_states(state, valid_states)

    agent_new_retail = 0

    # -----------------------------
    # 🎯 NEW RETAILER LOGIC
    # -----------------------------
    for s in states:

        state_row = df_input[df_input["state_name"] == s]

        if state_row.empty:
            continue

        total_download = int(
            state_row["total_download_count"].values[0]
        )

        half_value = total_download // 2

        agents_for_state = state_agents_map[s]
        num_agents = len(agents_for_state)

        if num_agents == 0:
            continue

        base_value = half_value // num_agents

        is_multi_state = len(states) > 1

        if is_multi_state:
            val = random.randint(
                max(0, base_value - 3),
                base_value
            )
        else:
            val = random.randint(
                base_value,
                base_value + 3
            )

        agent_new_retail += val

    # -----------------------------
    # OTHER DISPOSITIONS
    # -----------------------------
    block_rows = []

    for disp in DISPOSITIONS:

        if disp == "New Retailer Onboarded":
            val = agent_new_retail

        elif disp == "Link Shared":
            val = 0

        elif disp == "Already Retailer Onboarded":
            val = 0

        else:
            val = random.randint(5, 25)

        block_rows.append([
            agent_name,
            state,
            region,
            disp,
            val
        ])

    # -----------------------------
    # TOTAL BALANCING
    # -----------------------------
    target_total = random.randint(110, 150)

    effective_sum = sum(
        r[4] for r in block_rows
        if r[3] != "Link Shared"
    )

    factor = (
        target_total / effective_sum
        if effective_sum else 0
    )

    for r in block_rows:

        if r[3] != "Link Shared":
            r[4] = int(r[4] * factor)

    # -----------------------------
    # WRITE TO EXCEL
    # -----------------------------
    start_row = row_num

    for r in block_rows:
        ws.append(r)
        row_num += 1

    total_val = sum(r[4] for r in block_rows)

    ws.append([
        "",
        "",
        "",
        "TOTAL",
        total_val
    ])

    for col in range(1, 6):
        ws.cell(
            row=row_num,
            column=col
        ).fill = yellow_fill

    row_num += 1

    end_row = row_num - 1

    # -----------------------------
    # MERGE CELLS
    # -----------------------------
    ws.merge_cells(
        start_row=start_row,
        start_column=1,
        end_row=end_row - 1,
        end_column=1
    )

    ws.merge_cells(
        start_row=start_row,
        start_column=2,
        end_row=end_row - 1,
        end_column=2
    )

    ws.merge_cells(
        start_row=start_row,
        start_column=3,
        end_row=end_row - 1,
        end_column=3
    )

    for col in [1, 2, 3]:
        ws.cell(
            row=start_row,
            column=col
        ).alignment = Alignment(
            vertical="center",
            horizontal="center"
        )

# -----------------------------
# 💾 SAVE
# -----------------------------
wb.save(OUTPUT_FILE)
print(f"✅ Excel generated for {DATE_COL} → {OUTPUT_FILE}")


