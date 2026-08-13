"""
send_lux_report_email.py
=========================
Sends the daily Lux report email via the Gmail API, as a "Reply All" into a
running email thread with the client + CC'd team members.

Each email contains:
  - The same greeting / body copy as the existing manual email
  - An inline screenshot-style image of the Retailers_App_data summary table
    (yellow header row, orange TOTAL row - matches the existing Excel styling)
  - The full dump Excel file (and the screenshot image) as attachments

Threading:
  - The first time this runs, it sends a fresh email and remembers the
    Gmail thread it landed in (report_thread_state.json).
  - Every following run replies into that SAME thread (Reply-All), so the
    whole history lives in one conversation, exactly like manually hitting
    "Reply All" on yesterday's email.
  - If the state file is ever lost, it falls back to searching Gmail for the
    most recent message with the report subject line and re-attaches to that
    thread automatically.

This module is meant to be called from the end of Daily_Report_Lux.py:

    from send_lux_report_email import send_report_email
    send_report_email(retailers_app_data, OUTPUT_FILE, yesterday)

It does NOT touch the DB or regenerate the report - it just reuses the
DataFrame and file path that Daily_Report_Lux.py already produced.
"""

import os
import json
import base64
import mimetypes
import pickle

import matplotlib
matplotlib.use("Agg")  # headless - no display needed on a scheduled task
import matplotlib.pyplot as plt

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from email.mime.base import MIMEBase
from email import encoders

import requests
from google.auth.transport.requests import Request
from dotenv import load_dotenv
from encrypt_env import decrypt, getenv_decrypted

load_dotenv()

# Gmail calls go through `requests` directly rather than googleapiclient's
# default httplib2 transport. httplib2 has a long-standing Windows bug
# (ssl.SSLWantWriteError on larger request bodies, which our attachment-
# heavy send hits) - requests avoids it entirely.
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
DRIVE_API_BASE = "https://www.googleapis.com/drive/v3"
DRIVE_UPLOAD_BASE = "https://www.googleapis.com/upload/drive/v3/files"

# =========================
# CONFIG - edit these
# =========================

# Folder this script lives in - used so paths resolve correctly no matter
# what working directory Task Scheduler launches the script from.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

TOKEN_PATH = os.path.join(BASE_DIR, "token.pickle")
THREAD_STATE_FILE = os.path.join(BASE_DIR, "report_thread_state.json")

# Optional: only set this if you send from a registered alias
# (Gmail Settings > Accounts > "Send mail as"). Leave as None to just use
# whichever account token.pickle was authenticated with.
FROM_EMAIL = getenv_decrypted("FROM_EMAIL") or None

TO_EMAILS = [
    email.strip()
    for email in getenv_decrypted("TO_EMAILS", "").split(",")
    if email.strip()
]

CC_EMAILS = [
    email.strip()
    for email in getenv_decrypted("CC_EMAILS", "").split(",")
    if email.strip()
]

SUBJECT_LINE = getenv_decrypted(
    "SUBJECT_LINE",
    "Daily Retailer Onboarding & Scanned Report Demo Testing"
)

DRIVE_FOLDER_ID = getenv_decrypted("DRIVE_FOLDER_ID")

SHARE_WITH_SPECIFIC_RECIPIENTS = (
    getenv_decrypted("SHARE_WITH_SPECIFIC_RECIPIENTS", "false").lower()
    == "true"
)

DRIVE_UPLOAD_CHUNK_SIZE = int(
    getenv_decrypted("DRIVE_UPLOAD_CHUNK_SIZE", str(8 * 1024 * 1024))
)


# =========================
# GMAIL AUTH
# =========================

def get_valid_credentials(token_path=TOKEN_PATH):
    """Loads the token created by gmail_auth.py and refreshes it silently if
    it has expired. Returns a Credentials object with a valid .token to use
    as a Bearer token against the Gmail REST API."""

    if not os.path.exists(token_path):
        raise FileNotFoundError(
            f"{token_path} not found. Run gmail_auth.py once first to "
            f"authenticate and create token.pickle."
        )

    with open(token_path, "rb") as f:
        creds = pickle.load(f)

    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(token_path, "wb") as f:
                pickle.dump(creds, f)
        else:
            raise RuntimeError(
                "Stored Gmail credentials are invalid/expired with no "
                "refresh token. Delete token.pickle and re-run gmail_auth.py "
                "once interactively to re-authenticate."
            )

    return creds


def _auth_headers(creds, json_body=False):
    headers = {"Authorization": f"Bearer {creds.token}"}
    if json_body:
        headers["Content-Type"] = "application/json; charset=UTF-8"
    return headers


def _raise_for_status_verbose(resp):
    """Same as resp.raise_for_status(), but includes Gmail's JSON error
    detail in the exception message instead of just the status code."""
    if resp.status_code >= 400:
        raise requests.HTTPError(
            f"{resp.status_code} {resp.reason} for {resp.url}: {resp.text}",
            response=resp,
        )


def _headers_dict(payload):
    """Case-insensitive header lookup. Gmail generates the Message-ID
    header itself on send (we never set one), and it's commonly stored as
    'Message-Id' rather than 'Message-ID' - an exact-case dict lookup
    would silently miss it and return None."""
    return {h["name"].lower(): h["value"] for h in payload.get("headers", [])}


# =========================
# GOOGLE DRIVE UPLOAD (for the large dump file)
# =========================

def upload_to_drive(creds, file_path, folder_id=None):
    """
    Uploads file_path to Google Drive using the resumable upload protocol -
    Google's recommended approach for anything over a few MB, and what
    makes a 100MB+ report upload reliable (each chunk can be retried on its
    own instead of restarting the whole upload on a network hiccup).
    Returns (file_id, web_view_link).
    """
    file_name = os.path.basename(file_path)
    file_size = os.path.getsize(file_path)
    mime_type, _ = mimetypes.guess_type(file_path)
    mime_type = mime_type or "application/octet-stream"

    metadata = {"name": file_name}
    if folder_id:
        metadata["parents"] = [folder_id]

    # 1) Start the resumable upload session
    init_resp = requests.post(
        f"{DRIVE_UPLOAD_BASE}?uploadType=resumable",
        headers={
            "Authorization": f"Bearer {creds.token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": mime_type,
            "X-Upload-Content-Length": str(file_size),
        },
        json=metadata,
        timeout=30,
    )
    _raise_for_status_verbose(init_resp)
    upload_url = init_resp.headers["Location"]

    # 2) Upload in chunks. 308 = this chunk received, send the next one.
    #    200/201 = that was the final chunk, response body is the file.
    final_resp = None
    with open(file_path, "rb") as f:
        offset = 0
        while offset < file_size:
            chunk = f.read(DRIVE_UPLOAD_CHUNK_SIZE)
            chunk_len = len(chunk)
            content_range = f"bytes {offset}-{offset + chunk_len - 1}/{file_size}"

            chunk_resp = None
            for attempt in range(3):
                chunk_resp = requests.put(
                    upload_url,
                    headers={
                        "Content-Length": str(chunk_len),
                        "Content-Range": content_range,
                    },
                    data=chunk,
                    timeout=120,
                )
                if chunk_resp.status_code in (200, 201, 308):
                    break
            else:
                _raise_for_status_verbose(chunk_resp)

            if chunk_resp.status_code in (200, 201):
                final_resp = chunk_resp
            offset += chunk_len

    file_id = final_resp.json()["id"]

    # 3) Fetch a direct-download link. webViewLink opens Drive's in-browser
    #    preview, which tries to convert the file through Sheets first and
    #    breaks over ~100MB. webContentLink skips that and downloads the
    #    real .xlsx straight away (large files get one "can't scan for
    #    viruses - download anyway?" click first, which is normal for any
    #    Drive file this size).
    meta_resp = requests.get(
        f"{DRIVE_API_BASE}/files/{file_id}",
        headers=_auth_headers(creds),
        params={"fields": "id,webViewLink,webContentLink"},
        timeout=30,
    )
    _raise_for_status_verbose(meta_resp)
    meta = meta_resp.json()
    download_link = meta.get("webContentLink") or meta["webViewLink"]
    return file_id, download_link


def share_drive_file_with_recipients(creds, file_id, emails):
    """Grants 'reader' access on the file to each email individually. Drive
    files are private to the uploader by default, so without this the link
    won't actually open for recipients. A failed grant for one bad/non-
    Google address is logged and skipped rather than aborting the run -
    the file and everyone else's access are already in place."""
    for email in dict.fromkeys(emails):  # de-dupe, keep order
        resp = requests.post(
            f"{DRIVE_API_BASE}/files/{file_id}/permissions",
            headers=_auth_headers(creds, json_body=True),
            params={"sendNotificationEmail": "false"},
            json={"type": "user", "role": "reader", "emailAddress": email},
            timeout=30,
        )
        if resp.status_code >= 400:
            print(f"  Warning: could not share Drive file with {email}: {resp.text}")


def make_drive_file_link_public(creds, file_id):
    """Alternative to per-recipient sharing: anyone with the link can view."""
    resp = requests.post(
        f"{DRIVE_API_BASE}/files/{file_id}/permissions",
        headers=_auth_headers(creds, json_body=True),
        params={"sendNotificationEmail": "false"},
        json={"type": "anyone", "role": "reader"},
        timeout=30,
    )
    _raise_for_status_verbose(resp)


# =========================
# SCREENSHOT IMAGE GENERATION
# =========================

def generate_summary_image(summary_df, output_path, dpi=200):
    """
    Renders the Retailers_App_data summary (state-wise Downloaded / QR
    Scanned / Shop Verified) as a PNG, styled to match the existing Excel
    sheet: yellow header row, bold orange TOTAL row, black borders.
    """
    df = summary_df.copy().fillna("")
    n_rows, n_cols = df.shape

    fig_w = 1.7 * n_cols + 2.8
    fig_h = 0.34 * (n_rows + 1) + 0.5

    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.axis("off")
    ax.axis("tight")

    tbl = ax.table(
        cellText=df.values.tolist(),
        colLabels=df.columns.tolist(),
        cellLoc="center",
        loc="center",
    )
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(10)
    tbl.scale(1, 1.5)
    tbl.auto_set_column_width(col=list(range(n_cols)))

    header_row = 0
    total_row = n_rows  # last row of the table (TOTAL), header is row 0

    for col in range(n_cols):
        header_cell = tbl[header_row, col]
        header_cell.set_facecolor("#FFFF00")
        header_cell.set_text_props(weight="bold", color="black")
        header_cell.set_edgecolor("black")
        header_cell.set_linewidth(1)

        total_cell = tbl[total_row, col]
        total_cell.set_facecolor("#E26B0A")
        total_cell.set_text_props(weight="bold", color="white")
        total_cell.set_edgecolor("black")
        total_cell.set_linewidth(1)

        for row in range(1, total_row):
            body_cell = tbl[row, col]
            body_cell.set_edgecolor("#BFBFBF")
            body_cell.set_facecolor("white" if row % 2 else "#F7F7F7")
            # left-align the state name column, keep numbers centered
            if col == 0:
                body_cell.set_text_props(ha="left")
                body_cell.PAD = 0.03

    plt.tight_layout(pad=0.3)
    fig.savefig(output_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return output_path


# =========================
# EMAIL BODY / MIME MESSAGE
# =========================

def build_html_body(inline_image_cid, dump_file_name, drive_link):
    return f"""\
<html>
  <body style="font-family: Calibri, Arial, sans-serif; font-size: 14px; color: #000000;">
    <p>Dear Team,</p>
    <p>Please find the Retailer Onboarding and Scanned data summary below.</p>
    <p><img src="cid:{inline_image_cid}" alt="Retailer Onboarding Summary" style="max-width: 100%;"></p>
    <p>The full data dump is too large to attach directly, so it's linked here instead:<br>
       &#128194; <a href="{drive_link}">{dump_file_name}</a></p>
    <p>Please let us know if you have any questions or require further modifications.</p>
    <p>Best Regards,</p>
  </body>
</html>
"""


def build_email_message(
    to_emails,
    cc_emails,
    subject,
    html_body,
    inline_image_path,
    inline_image_cid,
    attachment_paths,
    from_email=None,
    in_reply_to=None,
    references=None,
):
    msg = MIMEMultipart("mixed")
    msg["To"] = ", ".join(to_emails)
    if cc_emails:
        msg["Cc"] = ", ".join(cc_emails)
    if from_email:
        msg["From"] = from_email
    msg["Subject"] = subject

    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = references

    body_part = MIMEMultipart("related")
    body_part.attach(MIMEText(html_body, "html"))

    with open(inline_image_path, "rb") as f:
        img = MIMEImage(f.read())
    img.add_header("Content-ID", f"<{inline_image_cid}>")
    img.add_header(
        "Content-Disposition", "inline", filename=os.path.basename(inline_image_path)
    )
    body_part.attach(img)

    msg.attach(body_part)

    for path in attachment_paths:
        ctype, encoding = mimetypes.guess_type(path)
        if ctype is None or encoding is not None:
            ctype = "application/octet-stream"
        maintype, subtype = ctype.split("/", 1)

        with open(path, "rb") as f:
            part = MIMEBase(maintype, subtype)
            part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header(
            "Content-Disposition",
            f'attachment; filename="{os.path.basename(path)}"',
        )
        msg.attach(part)

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    return {"raw": raw}


# =========================
# THREAD STATE (for Reply-All continuity)
# =========================

def load_thread_state(path=THREAD_STATE_FILE):
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return None


def save_thread_state(thread_id, message_id_header, path=THREAD_STATE_FILE):
    with open(path, "w") as f:
        json.dump(
            {"thread_id": thread_id, "message_id_header": message_id_header}, f
        )


def find_existing_thread(creds, subject):
    """Fallback: search Gmail for the most recent message with this subject.
    Used to bootstrap threading if report_thread_state.json is missing."""
    query = f'subject:"{subject}"'
    resp = requests.get(
        f"{GMAIL_API_BASE}/messages",
        headers=_auth_headers(creds),
        params={"q": query, "maxResults": 1},
        timeout=30,
    )
    _raise_for_status_verbose(resp)
    messages = resp.json().get("messages", [])
    if not messages:
        return None

    msg_resp = requests.get(
        f"{GMAIL_API_BASE}/messages/{messages[0]['id']}",
        headers=_auth_headers(creds),
        params={"format": "metadata", "metadataHeaders": "Message-ID"},
        timeout=30,
    )
    _raise_for_status_verbose(msg_resp)
    msg = msg_resp.json()
    headers = _headers_dict(msg["payload"])
    return {
        "thread_id": msg["threadId"],
        "message_id_header": headers.get("message-id"),
    }


# =========================
# MAIN ENTRY POINT
# =========================

def send_report_email(summary_df, dump_file_path, report_date):
    """
    summary_df: the retailers_app_data DataFrame from Daily_Report_Lux.py
    dump_file_path: the full path to the .xlsx report file already written
                     to disk by Daily_Report_Lux.py
    report_date: the `yesterday` date object used to name/label the report
    """
    creds = get_valid_credentials()

    # 1) Build the screenshot-style summary image
    image_path = os.path.join(
        os.path.dirname(dump_file_path) or ".",
        f"Summary_Screenshot_{report_date.strftime('%d-%m-%Y')}.png",
    )
    generate_summary_image(summary_df, image_path)

    # 2) Upload the dump to Drive instead of attaching it directly - it's
    #    already shown to blow past every mail provider's size limit.
    file_id, drive_link = upload_to_drive(creds, dump_file_path, DRIVE_FOLDER_ID)
    if SHARE_WITH_SPECIFIC_RECIPIENTS:
        share_drive_file_with_recipients(creds, file_id, TO_EMAILS + CC_EMAILS)
    else:
        make_drive_file_link_public(creds, file_id)

    # 3) Work out threading so this lands as a Reply-All in the ongoing thread
    thread_state = load_thread_state()
    if thread_state is None:
        thread_state = find_existing_thread(creds, SUBJECT_LINE)

    subject = SUBJECT_LINE
    in_reply_to = None
    references = None
    thread_id = None

    if thread_state and thread_state.get("thread_id"):
        thread_id = thread_state["thread_id"]
        subject = f"Re: {SUBJECT_LINE}"
        # In-Reply-To/References are a bonus for RFC-standard threading in
        # other mail clients - but thread_id alone is what makes Gmail
        # itself group this into the same conversation, so we still use it
        # even if, for whatever reason, we don't have the header this time.
        if thread_state.get("message_id_header"):
            in_reply_to = thread_state["message_id_header"]
            references = thread_state["message_id_header"]

    # 4) Build the email - only the small screenshot is attached now; the
    #    dump is linked via Drive instead
    html_body = build_html_body(
        inline_image_cid="summary_screenshot",
        dump_file_name=os.path.basename(dump_file_path),
        drive_link=drive_link,
    )

    message = build_email_message(
        to_emails=TO_EMAILS,
        cc_emails=CC_EMAILS,
        subject=subject,
        html_body=html_body,
        inline_image_path=image_path,
        inline_image_cid="summary_screenshot",
        attachment_paths=[image_path],
        from_email=FROM_EMAIL,
        in_reply_to=in_reply_to,
        references=references,
    )

    if thread_id:
        message["threadId"] = thread_id

    # 5) Send it
    send_resp = requests.post(
        f"{GMAIL_API_BASE}/messages/send",
        headers=_auth_headers(creds, json_body=True),
        json=message,
        timeout=120,  # attachments can take a bit longer to upload
    )
    _raise_for_status_verbose(send_resp)
    sent = send_resp.json()

    # 6) Remember this message so tomorrow's run replies into the same thread
    meta_resp = requests.get(
        f"{GMAIL_API_BASE}/messages/{sent['id']}",
        headers=_auth_headers(creds),
        params={"format": "metadata", "metadataHeaders": "Message-ID"},
        timeout=30,
    )
    _raise_for_status_verbose(meta_resp)
    sent_full = meta_resp.json()
    sent_headers = _headers_dict(sent_full["payload"])
    save_thread_state(sent_full["threadId"], sent_headers.get("message-id"))

    print(
        f"Email sent. Message ID: {sent['id']} | Thread ID: {sent_full['threadId']}"
    )
    return sent


if __name__ == "__main__":
    print(
        "This module is meant to be imported and called from "
        "Daily_Report_Lux.py via send_report_email(). "
        "See the bottom of Daily_Report_Lux.py for the integration snippet."
    )