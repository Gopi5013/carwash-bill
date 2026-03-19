import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
import psycopg2
from escpos.printer import Win32Raw
import win32print
import qrcode
import csv

# ============= CONSTANTS =============
SHOP_NAME = "Sparkle Car Wash"
SHOP_GST = "27ABCDE1234F1Z5"
SHOP_ADDR = "Main Road, City, State - 400001"
SHOP_PHONE = "contact: 9876543210"
BG_COLOR = "#e8f0f8"
HEADER_COLOR = "#a8c8e1"
BUTTON_GREEN = "#28a745"
BUTTON_BLUE = "#007bff"
DB_NAME = "dbname"  # Change this to your desired database name
DB_USER = "postgres"
DB_PASSWORD = "password"
DB_HOST = "localhost"
LOYALTY_FREE_ON_VISIT = 10
LOYALTY_PAID_VISITS = LOYALTY_FREE_ON_VISIT - 1

# ============= ROOT SETUP =============
root = tk.Tk()
root.title("Sparkle Car Wash - POS")
try:
    root.state('zoomed')
except Exception:
    root.attributes('-fullscreen', True)
root.configure(bg=BG_COLOR)
# Increase only Combobox dropdown list item text size (not entry field size).
root.option_add("*TCombobox*Listbox.font", ("Arial", 16))

# ============= FONTS =============
FONT_HEADER = ("Arial", 16, "bold")
FONT_TITLE = ("Arial", 14, "bold")
FONT_LABEL = ("Arial", 11)
FONT_INPUT = ("Arial", 12)
FONT_TABLE = ("Arial", 11)

# ============= STYLE =============
style = ttk.Style()
style.theme_use('clam')
style.configure("Treeview", font=FONT_TABLE, rowheight=25)
style.configure("Treeview.Heading", font=("Arial", 12, "bold"))

# ============= DATABASE =============
def get_db_connection():
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )

def create_database_if_missing():
    conn = psycopg2.connect(
        host=DB_HOST,
        database="postgres",
        user=DB_USER,
        password=DB_PASSWORD
    )
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB_NAME,))
    exists = cur.fetchone()
    if not exists:
        cur.execute(f"CREATE DATABASE {DB_NAME}")
    conn.close()

def ensure_application_tables():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS services_list (
            barcode VARCHAR(50) PRIMARY KEY,
            service_code VARCHAR(50) UNIQUE NOT NULL,
            service_name VARCHAR(120) NOT NULL,
            sac_code VARCHAR(20),
            service_type VARCHAR(30),
            unit VARCHAR(20) DEFAULT 'Job',
            rate NUMERIC(10,2) NOT NULL DEFAULT 0,
            tax NUMERIC(5,2) NOT NULL DEFAULT 0,
            image_path VARCHAR(255)
        )
        """
    )
    cur.execute("ALTER TABLE services_list ADD COLUMN IF NOT EXISTS image_path VARCHAR(255)")
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS bill_customer (
            bill_no VARCHAR(20) PRIMARY KEY,
            bill_date TIMESTAMP NOT NULL,
            customer VARCHAR(120),
            mobile VARCHAR(15),
            total NUMERIC(12,2) NOT NULL DEFAULT 0,
            payment_method VARCHAR(20),
            transaction_ref VARCHAR(120)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS loyalty_visits (
            mobile VARCHAR(15) PRIMARY KEY,
            visit_count INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    cur.execute(
        """
        INSERT INTO services_list
        (barcode, service_code, service_name, sac_code, service_type, unit, rate, tax, image_path)
        VALUES
        ('1001', 'BIKEWASH', 'Bike Wash', '9987', 'Bike', 'Job', 150, 0, 'bike_wash.jpg'),
        ('1002', 'CARWASH', 'Car Wash', '9987', 'Car', 'Job', 250, 0, 'car_wash.jpg'),
        ('1003', 'LARGEVEH', 'Large Vehicle Wash', '9987', 'Large Vehicle', 'Job', 300, 0, 'large_vehicle_wash.jpg')
        ON CONFLICT (barcode) DO NOTHING
        """
    )
    conn.commit()
    conn.close()

def initialize_database():
    try:
        create_database_if_missing()
        ensure_application_tables()
    except Exception as e:
        messagebox.showerror("Database Setup Error", str(e))

def normalize_mobile(raw_mobile):
    digits = "".join(ch for ch in (raw_mobile or "") if ch.isdigit())
    if len(digits) < 10:
        return ""
    return digits[-10:]

def ensure_loyalty_table():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS loyalty_visits (
            mobile VARCHAR(15) PRIMARY KEY,
            visit_count INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.commit()
    conn.close()

def get_loyalty_status(raw_mobile):
    mobile = normalize_mobile(raw_mobile)
    status = {
        "mobile": mobile,
        "display_mobile": mobile if mobile else "N/A",
        "tracked": bool(mobile),
        "visit_count": 0,
        "eligible_free": False,
    }
    if not mobile:
        return status
    try:
        ensure_loyalty_table()
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT visit_count FROM loyalty_visits WHERE mobile=%s", (mobile,))
        row = cur.fetchone()
        conn.close()
        status["visit_count"] = int(row[0]) if row else 0
        status["eligible_free"] = status["visit_count"] >= LOYALTY_PAID_VISITS
        return status
    except Exception as e:
        messagebox.showerror("Loyalty Error", str(e))
        return status

def update_loyalty_after_bill(raw_mobile):
    mobile = normalize_mobile(raw_mobile)
    if not mobile:
        return
    try:
        ensure_loyalty_table()
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT visit_count FROM loyalty_visits WHERE mobile=%s", (mobile,))
        row = cur.fetchone()
        current = int(row[0]) if row else 0
        next_count = 0 if current >= LOYALTY_PAID_VISITS else current + 1
        cur.execute(
            """
            INSERT INTO loyalty_visits (mobile, visit_count)
            VALUES (%s, %s)
            ON CONFLICT (mobile)
            DO UPDATE SET visit_count = EXCLUDED.visit_count
            """,
            (mobile, next_count)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        messagebox.showerror("Loyalty Error", str(e))

def get_service(service_key):
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT service_code, service_name, sac_code, service_type, unit, rate, tax
            FROM services_list
            WHERE barcode=%s OR service_code=%s
        """, (service_key, service_key))
        row = cur.fetchone()
        conn.close()
        return row
    except Exception as e:
        messagebox.showerror("Database Error", str(e))
        return None

def get_all_services():
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT barcode, service_code, service_name, sac_code, service_type, unit, rate, tax, COALESCE(image_path, '')
            FROM services_list
            ORDER BY service_name
            """
        )
        rows = cur.fetchall()
        conn.close()
        services = []
        for row in rows:
            services.append({
                "barcode": row[0],
                "service_code": row[1],
                "service_name": row[2],
                "sac_code": row[3] or "",
                "service_type": row[4] or "",
                "unit": row[5] or "Job",
                "rate": float(row[6] or 0),
                "tax": float(row[7] or 0),
                "image_path": row[8] or "",
            })
        return services
    except Exception as e:
        messagebox.showerror("Database Error", str(e))
        return []

def get_next_bill_no():
    datepart = datetime.now().strftime("%d%m%Y")
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COALESCE(MAX(CAST(substring(bill_no from 10 for 5) AS integer)), 0)
            FROM bill_customer
            WHERE substring(bill_no from 1 for 8) = %s
            """,
            (datepart,)
        )
        maxseq = cur.fetchone()[0] or 0
        conn.close()
        nextseq = maxseq + 1
        return f"{datepart}-{nextseq:05d}"
    except Exception as e:
        messagebox.showerror("DB Error", str(e))
        return f"{datepart}-00001"

def save_bill_to_db(bill_no, final_total=None, transaction_ref=""):
    try:
        bill_total = float(net_var.get()) if final_total is None else float(final_total)
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO bill_customer
            (bill_no, bill_date, customer, mobile, total, payment_method, transaction_ref)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            bill_no,
            datetime.now(),
            customer_entry.get(),
            normalize_mobile(mobile_entry.get()),
            bill_total,
            payment_method.get(),
            transaction_ref
        ))
        conn.commit()
        conn.close()
    except Exception as e:
        messagebox.showerror("DB Error", str(e))

initialize_database()

# ============= UPI QR =============
def generate_upi_qr(amount, bill_no=None, tr=None):
    upi_id = "yourupi@bank"
    name = "Sparkle Car Wash"
    extra = ""
    if tr:
        extra = f"&tr={tr}"
    elif bill_no:
        extra = f"&tr={bill_no}"
    upi_url = (
        f"upi://pay?pa={upi_id}"
        f"&pn={name}"
        f"&am={amount}"
        f"&cu=INR"
        f"{extra}"
    )
    img = qrcode.make(upi_url).convert("L")
    bw = img.point(lambda x: 0 if x < 128 else 255, '1')
    path = "upi_qr.bmp"
    bw.save(path, format="BMP")
    return path

# ============= HEADER SECTION =============
header_frame = tk.Frame(root, bg=HEADER_COLOR, height=100)
header_frame.pack(fill="x", padx=0, pady=0)
header_frame.pack_propagate(False)

tk.Label(header_frame, text=SHOP_NAME, font=FONT_HEADER, bg=HEADER_COLOR, fg="blue"
).pack(pady=(10, 2))
tk.Label(header_frame, text=f"GSTIN: {SHOP_GST}", font=("Arial", 11), bg=HEADER_COLOR
).pack()
tk.Label(header_frame, text=f"{SHOP_ADDR} | {SHOP_PHONE}", font=("Arial", 10), bg=HEADER_COLOR
).pack(pady=(0, 10))

# ============= CUSTOMER INFO ROW =============
info_frame = tk.Frame(root, bg=BG_COLOR, height=50)
info_frame.pack(fill="x", padx=10, pady=5)
info_frame.pack_propagate(False)

# Bill No
tk.Label(info_frame, text="Bill No:", font=FONT_LABEL, bg=BG_COLOR).pack(side="left", padx=5)
bill_no_var = tk.StringVar(value=str(get_next_bill_no()))
bill_no_entry = tk.Entry(info_frame, textvariable=bill_no_var, font=FONT_INPUT, width=12)
bill_no_entry.pack(side="left", padx=5)

# Customer
tk.Label(info_frame, text="Customer:", font=FONT_LABEL, bg=BG_COLOR).pack(side="left", padx=5)
customer_entry = tk.Entry(info_frame, font=FONT_INPUT, width=20)
customer_entry.insert(0, "Walk-in Customer")
customer_entry.pack(side="left", padx=5)

# Mobile
tk.Label(info_frame, text="Mobile:", font=FONT_LABEL, bg=BG_COLOR).pack(side="left", padx=5)
mobile_entry = tk.Entry(info_frame, font=FONT_INPUT, width=15)
mobile_entry.pack(side="left", padx=5)

# Date & Time (right-aligned)
date_time_frame = tk.Frame(info_frame, bg=BG_COLOR)
date_time_frame.pack(side="right", padx=10)
tk.Label(date_time_frame, text=f"Date: {datetime.now().strftime('%d/%m/%Y')}", 
         font=FONT_LABEL, bg=BG_COLOR).pack(side="left", padx=5)
tk.Label(date_time_frame, text=f"Time: {datetime.now().strftime('%H:%M:%S')}", 
         font=FONT_LABEL, bg=BG_COLOR).pack(side="left", padx=5)

# ============= MAIN CONTENT (2-COLUMN) =============
main_frame = tk.Frame(root, bg=BG_COLOR)
main_frame.pack(fill="both", expand=True, padx=10, pady=5)

# LEFT PANEL (70%)
left_panel = tk.Frame(main_frame, bg=BG_COLOR)
left_panel.pack(side="left", fill="both", expand=True, padx=(0, 5))

# SERVICE ENTRY SECTION
entry_frame = tk.LabelFrame(left_panel, text="Service Details", font=FONT_TITLE, bg=BG_COLOR, fg="blue")
entry_frame.pack(fill="x", padx=5, pady=5)

# Input fields in a single row
entries = {}
field_labels = ["Service Name", "Qty", "Rate"]
field_widths = [22, 8, 12]
SERVICE_DETAIL_LABEL_FONT = ("Arial", 11, "bold")
SERVICE_DETAIL_INPUT_FONT = ("Arial", 14)
service_name_var = tk.StringVar()
service_name_map = {}

service_detail_top = tk.Frame(entry_frame, bg=BG_COLOR)
service_detail_top.pack(fill="x", padx=5, pady=5)

input_row_frame = tk.Frame(service_detail_top, bg=BG_COLOR)
input_row_frame.pack(side="left", fill="x", expand=True, padx=(0, 10))

# Service Name field
service_name_col = tk.Frame(input_row_frame, bg=BG_COLOR)
service_name_col.pack(side="left", padx=2, fill="x", expand=True)
tk.Label(service_name_col, text="Service Name", font=SERVICE_DETAIL_LABEL_FONT, bg=BG_COLOR).pack()
entries["Service Name"] = ttk.Combobox(
    service_name_col,
    textvariable=service_name_var,
    state="readonly",
    width=field_widths[0],
    font=SERVICE_DETAIL_INPUT_FONT
)
entries["Service Name"].pack(fill="x")

# Qty and Rate fields
for label, width in [("Qty", field_widths[1]), ("Rate", field_widths[2])]:
    col_frame = tk.Frame(input_row_frame, bg=BG_COLOR)
    col_frame.pack(side="left", padx=2, fill="x", expand=True)
    tk.Label(col_frame, text=label, font=SERVICE_DETAIL_LABEL_FONT, bg=BG_COLOR).pack()
    e = tk.Entry(col_frame, font=SERVICE_DETAIL_INPUT_FONT, width=width)
    e.pack(fill="x")
    entries[label] = e

# Buttons frame
button_frame = tk.Frame(entry_frame, bg=BG_COLOR)
button_frame.pack(fill="x", padx=5, pady=5)
tk.Label(button_frame, text="", bg=BG_COLOR).pack(side="left", expand=True)

def fill_service_fields(service):
    service_name_var.set(service["service_name"])
    entries["Rate"].delete(0, tk.END)
    entries["Rate"].insert(0, f"{service['rate']:.2f}")
    if not entries["Qty"].get().strip():
        entries["Qty"].insert(0, "1")

def on_service_selected(event=None):
    selected = service_name_var.get().strip()
    service = service_name_map.get(selected)
    if service:
        fill_service_fields(service)

def set_default_service_view():
    service_values = list(entries["Service Name"]["values"])
    if service_values:
        default_name = service_values[0]
        default_service = service_name_map.get(default_name)
        if default_service:
            fill_service_fields(default_service)
            return
    service_name_var.set("")
    entries["Rate"].delete(0, tk.END)

def refresh_services_dropdown():
    services = get_all_services()
    service_name_map.clear()
    for service in services:
        service_name_map[service["service_name"]] = service
    entries["Service Name"]["values"] = [s["service_name"] for s in services]
    entries["Service Name"]["height"] = max(1, len(services))
    set_default_service_view()
    entries["Qty"].delete(0, tk.END)
    entries["Qty"].insert(0, "1")

entries["Service Name"].bind("<<ComboboxSelected>>", on_service_selected)

def add_item():
    selected = service_name_var.get().strip()
    service = service_name_map.get(selected)
    if not service:
        messagebox.showwarning("Service", "Please select a service")
        return
    try:
        qty = int(entries["Qty"].get() or 1)
    except:
        qty = 1
    try:
        rate = float(entries["Rate"].get() or service["rate"])
    except:
        rate = float(service["rate"])
    taxp = float(service.get("tax", 0) or 0)

    code = service["service_code"]
    name = service["service_name"]

    # If same service code exists, increase qty
    for row in items_table.get_children():
        vals = items_table.item(row)['values']
        if str(vals[1]) == str(code) and code != "":
            existing_qty = float(vals[3])
            new_qty = existing_qty + qty
            amount = new_qty * rate
            tax_amt = amount * taxp / 100
            total = amount + tax_amt
            items_table.item(row, values=(vals[0], code, name, int(new_qty), rate, tax_amt, total))
            calculate_totals()
            prepare_next_item()
            return

    # Insert new row
    row_id = len(items_table.get_children()) + 1
    amount = qty * rate
    tax_amt = amount * taxp / 100
    total = amount + tax_amt
    items_table.insert("", "end", values=(row_id, code, name, qty, rate, tax_amt, total))
    calculate_totals()
    prepare_next_item()

def prepare_next_item():
    # Keep billing fast: reset quantity and keep the UI focused on service selection.
    entries["Qty"].delete(0, tk.END)
    entries["Qty"].insert(0, "1")
    set_default_service_view()
    entries["Service Name"].focus_set()

def increment_selected():
    sel = items_table.selection()
    if not sel:
        messagebox.showwarning("Increment", "No item selected")
        return
    row = sel[0]
    vals = items_table.item(row)['values']
    try:
        qty = int(vals[3])
        rate = float(vals[4])
        tax_per_unit = (float(vals[5]) / qty) if qty else 0.0
    except:
        return
    new_qty = qty + 1
    amount = new_qty * rate
    tax_amt = tax_per_unit * new_qty
    total = amount + tax_amt
    items_table.item(row, values=(vals[0], vals[1], vals[2], new_qty, rate, tax_amt, total))
    calculate_totals()

def resequence_item_rows():
    for idx, row in enumerate(items_table.get_children(), start=1):
        vals = list(items_table.item(row)['values'])
        if vals:
            vals[0] = idx
            items_table.item(row, values=tuple(vals))

def cancel_selected_item():
    selected_rows = items_table.selection()
    if not selected_rows:
        messagebox.showwarning("Cancel Service", "Select service row to cancel")
        return
    for row in selected_rows:
        items_table.delete(row)
    resequence_item_rows()
    calculate_totals()

def clear_bill():
    for row in items_table.get_children():
        items_table.delete(row)
    calculate_totals()
    customer_entry.delete(0, tk.END)
    customer_entry.insert(0, "Walk-in Customer")
    mobile_entry.delete(0, tk.END)
    for label in ["Qty", "Rate"]:
        entries[label].delete(0, tk.END)
    entries["Qty"].insert(0, "1")
    set_default_service_view()

tk.Button(button_frame, text="ADD SERVICE", font=("Arial", 11, "bold"), 
          bg=BUTTON_BLUE, fg="white", command=add_item).pack(side="left", padx=5)
tk.Button(button_frame, text="CANCEL SERVICE", font=("Arial", 11, "bold"),
          bg="gray", fg="white", command=cancel_selected_item).pack(side="left", padx=5)

# TABLE SECTION
table_frame = tk.Frame(left_panel, bg=BG_COLOR)
table_frame.pack(fill="both", expand=True, padx=5, pady=5)

tk.Label(table_frame, text="Services in Bill", font=FONT_TITLE, bg=BG_COLOR, fg="blue").pack(anchor="w", padx=5, pady=5)

table_container = tk.Frame(table_frame, bg=BG_COLOR)
table_container.pack(fill="both", expand=True)

# Tree with scrollbar
vsb = tk.Scrollbar(table_container, orient="vertical")
hsb = tk.Scrollbar(table_container, orient="horizontal")
vsb.pack(side="right", fill="y")
hsb.pack(side="bottom", fill="x")

items_table = ttk.Treeview(table_container, columns=("sl", "code", "name", "qty", "rate", "tax", "total"),
                           show="headings", height=15, yscrollcommand=vsb.set, xscrollcommand=hsb.set)
vsb.config(command=items_table.yview)
hsb.config(command=items_table.xview)

items_table.heading("sl", text="SL")
items_table.heading("code", text="CODE")
items_table.heading("name", text="SERVICE NAME")
items_table.heading("qty", text="QTY")
items_table.heading("rate", text="RATE")
items_table.heading("tax", text="TAX")
items_table.heading("total", text="TOTAL")

items_table.column("sl", width=40)
items_table.column("code", width=80)
items_table.column("name", width=150)
items_table.column("qty", width=60)
items_table.column("rate", width=80)
items_table.column("tax", width=80)
items_table.column("total", width=100)

items_table.pack(fill="both", expand=True)

# RIGHT PANEL (30%)
right_panel = tk.LabelFrame(main_frame, text="Car Wash Billing", font=FONT_TITLE, bg=BG_COLOR, fg="blue")
right_panel.pack(side="right", fill="both", padx=(5, 0), pady=5, ipadx=10, ipady=10)

# Summary fields
sub_var = tk.StringVar(value="0.00")
tax_var = tk.StringVar(value="0.00")
net_var = tk.StringVar(value="0.00")

summary_frame = tk.Frame(right_panel, bg=BG_COLOR)
summary_frame.pack(fill="x", pady=10)

# Sub Total
sub_label_frame = tk.Frame(summary_frame, bg=BG_COLOR)
sub_label_frame.pack(fill="x", pady=5)
tk.Label(sub_label_frame, text="Sub Total:", font=FONT_LABEL, bg=BG_COLOR).pack(side="left")
tk.Label(sub_label_frame, textvariable=sub_var, font=("Arial", 12, "bold"), bg=BG_COLOR).pack(side="right")

# Tax
tax_label_frame = tk.Frame(summary_frame, bg=BG_COLOR)
tax_label_frame.pack(fill="x", pady=5)
tk.Label(tax_label_frame, text="Tax:", font=FONT_LABEL, bg=BG_COLOR).pack(side="left")
tk.Label(tax_label_frame, textvariable=tax_var, font=("Arial", 12, "bold"), bg=BG_COLOR).pack(side="right")

# Net Amount (large bordered box)
net_amount_frame = tk.Frame(summary_frame, bg="white", relief="solid", bd=2, highlightthickness=1)
net_amount_frame.pack(fill="x", pady=15)
net_amount_display = tk.Label(net_amount_frame, textvariable=net_var, font=("Arial", 28, "bold"), 
         bg="white", fg="red")
net_amount_display.pack(pady=15)
tk.Label(net_amount_frame, text="NET AMOUNT", font=("Arial", 10), bg="white", fg="#666").pack()

# Separator
tk.Frame(right_panel, height=2, bg="gray", bd=1).pack(fill="x", pady=10)

# Payment method
payment_frame = tk.Frame(right_panel, bg=BG_COLOR)
payment_frame.pack(fill="x", pady=5)
tk.Label(payment_frame, text="Payment Method:", font=FONT_LABEL, bg=BG_COLOR).pack(side="left")
payment_method = tk.StringVar(value="Cash")
payment_combo = ttk.Combobox(payment_frame, textvariable=payment_method, 
                             values=["Cash", "UPI"], state="readonly", width=12, font=FONT_INPUT)
payment_combo.pack(side="right", padx=5)

# Received & Balance
received_var = tk.StringVar(value="0.00")
balance_var = tk.StringVar(value="0.00")

recv_frame = tk.Frame(right_panel, bg=BG_COLOR)
recv_frame.pack(fill="x", pady=5)
tk.Label(recv_frame, text="Received:", font=FONT_LABEL, bg=BG_COLOR).pack(side="left")
recv_entry = tk.Entry(recv_frame, textvariable=received_var, font=FONT_INPUT, width=12)
recv_entry.pack(side="right", padx=5)

bal_frame = tk.Frame(right_panel, bg=BG_COLOR)
bal_frame.pack(fill="x", pady=5)
tk.Label(bal_frame, text="Balance:", font=FONT_LABEL, bg=BG_COLOR).pack(side="left")
tk.Label(bal_frame, textvariable=balance_var, font=("Arial", 12, "bold"), bg=BG_COLOR).pack(side="right")

# Tracers for balance
def calculate_totals(*args):
    sub = 0.0
    tax = 0.0
    for row in items_table.get_children():
        vals = items_table.item(row)['values']
        try:
            amount = float(vals[4]) * float(vals[3])
            tax_amt = float(vals[5])
            sub += amount
            tax += tax_amt
        except:
            pass
    sub_var.set(f"{sub:.2f}")
    tax_var.set(f"{tax:.2f}")
    net_var.set(f"{sub + tax:.2f}")

def calculate_balance(*args):
    try:
        net = float(net_var.get())
        received = float(received_var.get())
        balance_var.set(f"{received - net:.2f}")
    except:
        balance_var.set("0.00")

received_var.trace_add("write", calculate_balance)

# ============= PRINT FUNCTIONS =============
entries["Qty"].bind("<Return>", lambda event: add_item())
refresh_services_dropdown()

def build_receipt_text(bill_no, loyalty_status=None, loyalty_discount=0.0, final_total=None):
    if loyalty_status is None:
        loyalty_status = get_loyalty_status(mobile_entry.get())
    if final_total is None:
        final_total = float(net_var.get())
    lines = []
    lines.append(SHOP_NAME.center(40))
    lines.append(f"GSTIN: {SHOP_GST}".center(40))
    lines.append(f"{SHOP_ADDR}".center(40))
    lines.append(f"{SHOP_PHONE}".center(40))
    lines.append("=" * 40)
    lines.append(f"Bill No: {bill_no}")
    lines.append(f"Date: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
    lines.append(f"Customer: {customer_entry.get() or 'Walk-in'}")
    lines.append(f"Mobile: {loyalty_status['display_mobile']}")
    lines.append("=" * 40)
    lines.append("S.No Service   Qty  Rate   Tax  Total")
    lines.append("-" * 40)
    for row in items_table.get_children():
        vals = items_table.item(row)['values']
        sno = str(vals[0]).rjust(4)
        name = str(vals[2])[:8].ljust(8)
        qty = str(vals[3]).rjust(4)
        rate = f"{float(vals[4]):.2f}".rjust(6)
        tax = f"{float(vals[5]):.2f}".rjust(4)
        total = f"{float(vals[6]):.2f}".rjust(6)
        lines.append(f"{sno} {name} {qty} {rate} {tax} {total}")
    lines.append("-" * 40)
    lines.append(f"Sub Total: {sub_var.get()}".rjust(40))
    lines.append(f"Tax: {tax_var.get()}".rjust(40))
    lines.append(f"Loyalty Discount: {loyalty_discount:.2f}".rjust(40))
    lines.append(f"NET TOTAL: {final_total:.2f}".rjust(40))
    lines.append(f"Received: {received_var.get()}".rjust(40))
    lines.append(f"Balance: {balance_var.get()}".rjust(40))
    lines.append(f"Payment: {payment_method.get()}".rjust(40))
    lines.append("-" * 40)
    lines.append("LOYALTY POINT".center(40))
    if loyalty_status["tracked"]:
        # Show progress including the current bill, so first visit appears shaded.
        display_visit_count = LOYALTY_FREE_ON_VISIT if loyalty_status["eligible_free"] else min(
            loyalty_status["visit_count"] + 1,
            LOYALTY_PAID_VISITS
        )
        visit_boxes = []
        for i in range(1, LOYALTY_FREE_ON_VISIT + 1):
            if i <= LOYALTY_PAID_VISITS:
                mark = "😎" if i <= display_visit_count else "🙁"
            else:
                mark = "😎" if loyalty_status["eligible_free"] else "🙁"
            visit_boxes.append(mark)
        lines.append(f"Visits: {' '.join(visit_boxes)}")
        if loyalty_status["eligible_free"]:
            lines.append(f"{LOYALTY_FREE_ON_VISIT}th Visit Reward: FREE SERVICE APPLIED")
        else:
            next_visit = loyalty_status["visit_count"] + 1
            lines.append(f"Progress: {next_visit}/{LOYALTY_FREE_ON_VISIT} ({LOYALTY_FREE_ON_VISIT}th Free)")
    else:
        lines.append("Add valid mobile (10 digits) for loyalty")
    lines.append("-" * 40)
    lines.append("Thank You! Visit Again".center(40))
    return "\n".join(lines)

def get_printers():
    printers = []
    for p in win32print.EnumPrinters(
        win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    ):
        printers.append(p[2])
    return printers

def select_printer():
    printers = win32print.EnumPrinters(
        win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    )
    if not printers:
        messagebox.showerror("Printer", "No printers found")
        return None
    printer_names = [p[2] for p in printers]
    win = tk.Toplevel(root)
    win.title("Select Printer")
    win.geometry("300x300")
    lb = tk.Listbox(win, font=FONT_INPUT)
    lb.pack(fill="both", expand=True, padx=10, pady=10)
    for p in printer_names:
        lb.insert("end", p)
    def choose():
        if not lb.curselection():
            return
        root.selected_printer = printer_names[lb.curselection()[0]]
        win.destroy()
    tk.Button(win, text="SELECT", command=choose, font=FONT_LABEL).pack(pady=5)
    win.wait_window()
    return getattr(root, "selected_printer", None)

def show_print_preview(bill_no, loyalty_status, loyalty_discount, final_total):
    receipt_text = build_receipt_text(
        bill_no,
        loyalty_status=loyalty_status,
        loyalty_discount=loyalty_discount,
        final_total=final_total
    )
    if not receipt_text.strip():
        messagebox.showwarning("Print", "Nothing to print!")
        return
    preview = tk.Toplevel(root)
    preview.title("Print Preview")
    preview.geometry("500x600")
    text = tk.Text(preview, font=("Courier New", 10), height=25)
    text.pack(fill="both", expand=False, padx=10, pady=(10, 0))
    text.insert("1.0", receipt_text)
    text.config(state="disabled")
    
    btn_frame = tk.Frame(preview)
    btn_frame.pack(pady=10)
    tk.Button(btn_frame, text="PRINT", bg=BUTTON_GREEN, fg="white", font=FONT_LABEL,
              command=lambda: [preview.destroy(), actual_print(
                  receipt_text,
                  bill_no,
                  loyalty_status=loyalty_status,
                  final_total=final_total
              )]).pack(side="left", padx=10)
    tk.Button(btn_frame, text="CANCEL", font=FONT_LABEL,
              command=preview.destroy).pack(side="right", padx=10)

def actual_print(receipt_text, bill_no, loyalty_status, final_total):
    if not receipt_text.strip():
        messagebox.showwarning("Print", "Receipt is empty")
        return
    try:
        if not hasattr(root, "selected_printer"):
            printer_name = select_printer()
            if not printer_name:
                return
            root.selected_printer = printer_name
        printer = Win32Raw(root.selected_printer)
        printer.text(receipt_text)
        printer.text("\n")
        
        printer.text("\n\n")
        printer.cut()
        save_bill_to_db(
            bill_no,
            final_total=final_total
        )
        update_loyalty_after_bill(loyalty_status["mobile"])
        bill_no_var.set(str(get_next_bill_no()))
        messagebox.showinfo("Print", "Bill printed successfully")
        clear_bill()
    except Exception as e:
        messagebox.showerror("Printer Error", str(e))

def handle_print():
    if not items_table.get_children():
        messagebox.showwarning("Print", "No items in bill")
        return
    bill_no = bill_no_var.get()
    loyalty_status = get_loyalty_status(mobile_entry.get())
    current_total = float(net_var.get())
    loyalty_discount = current_total if loyalty_status["eligible_free"] else 0.0
    final_total = max(current_total - loyalty_discount, 0.0)
    show_print_preview(bill_no, loyalty_status, loyalty_discount, final_total)

def show_daily_report():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT bill_no, bill_date, customer, total, payment_method, transaction_ref
        FROM bill_customer
        WHERE DATE(bill_date) = CURRENT_DATE
        ORDER BY bill_date
    """)
    rows = cur.fetchall()
    conn.close()
    count = len(rows)
    total = sum(r[3] or 0 for r in rows)
    
    try:
        import csv
        datepart = datetime.now().strftime("%d%m%Y")
        fname = f"daily_carwash_bills_{datepart}.csv"
        with open(fname, "w", newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(["bill_no", "bill_date", "customer", "total", "payment_method", "transaction_ref"])
            for r in rows:
                writer.writerow(r)
        exported = True
    except Exception as e:
        exported = False
        print("Failed to export CSV:", e)
    
    message = f"Total Bills: {count}\nTotal Sales: ₹{total or 0}"
    if exported:
        message += f"\nSaved: {fname}"
    messagebox.showinfo("Daily Sales", message)

# ============= CREATE RIGHT PANEL BUTTONS =============
# Separator before buttons
tk.Frame(right_panel, height=2, bg="gray", bd=1).pack(fill="x", pady=10)

# Button frame in right panel
button_panel = tk.Frame(right_panel, bg=BG_COLOR)
button_panel.pack(fill="both", expand=False, padx=0, pady=5)

# Print Bill button
print_btn = tk.Button(button_panel, text="PRINT BILL", font=("Arial", 13, "bold"), 
          bg=BUTTON_GREEN, fg="white", command=handle_print, height=2)
print_btn.pack(fill="x", pady=5)

# Daily Report button
daily_btn = tk.Button(button_panel, text="DAILY REPORT", font=("Arial", 13, "bold"), 
          bg=BUTTON_BLUE, fg="white", command=show_daily_report, height=2)
daily_btn.pack(fill="x", pady=5)

# ============= BOTTOM BUTTONS =============
bottom_frame = tk.Frame(root, bg=BG_COLOR)
bottom_frame.pack(fill="x", padx=10, pady=10)

tk.Button(bottom_frame, text="CLEAR BILL", font=("Arial", 12, "bold"), 
          bg="gray", fg="white", command=clear_bill).pack(side="left", padx=5)

root.mainloop()
