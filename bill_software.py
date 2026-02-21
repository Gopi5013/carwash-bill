import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
import psycopg2
from escpos.printer import Win32Raw
import win32print
import qrcode
from PIL import Image, ImageTk
import csv

# ============= CONSTANTS =============
SHOP_NAME = "SXXXYYZZ Super Market"
SHOP_GST = "27ABCDE1234F1Z5"
SHOP_ADDR = "Main Road, City, State - 400001"
SHOP_PHONE = "contact: 9876543210"
BG_COLOR = "#e8f0f8"
HEADER_COLOR = "#a8c8e1"
BUTTON_GREEN = "#28a745"
BUTTON_BLUE = "#007bff"

# ============= ROOT SETUP =============
root = tk.Tk()
root.title("Sankalp Super Market - POS")
try:
    root.state('zoomed')
except Exception:
    root.attributes('-fullscreen', True)
root.configure(bg=BG_COLOR)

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
        host="localhost",
        database="Database name",
        user="postgres",
        password="password"
    )

def get_product(barcode):
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT item_code, name, hsn_code, item_type, unit, rate, tax
            FROM products WHERE barcode=%s
        """, (barcode,))
        row = cur.fetchone()
        conn.close()
        return row
    except Exception as e:
        messagebox.showerror("Database Error", str(e))
        return None

def get_next_bill_no():
    datepart = datetime.now().strftime("%d%m%Y")
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COALESCE(MAX(CAST(substring(bill_no from 10 for 5) AS integer)), 0)
            FROM bills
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

def save_bill_to_db(bill_no, transaction_ref=""):
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO bills
            (bill_no, bill_date, customer, total, payment_method, transaction_ref)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            bill_no,
            datetime.now(),
            customer_entry.get(),
            float(net_var.get()),
            payment_method.get(),
            transaction_ref
        ))
        conn.commit()
        conn.close()
    except Exception as e:
        messagebox.showerror("DB Error", str(e))

# ============= UPI QR =============
def generate_upi_qr(amount, bill_no=None, tr=None):
    upi_id = "yourupi@bank"
    name = "Sankalp Super Market"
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

# ITEM ENTRY SECTION
entry_frame = tk.LabelFrame(left_panel, text="Bill Details", font=FONT_TITLE, bg=BG_COLOR, fg="blue")
entry_frame.pack(fill="x", padx=5, pady=5)

# Input fields in a single row
entries = {}
field_labels = ["Barcode", "Item Code", "Item Name", "HSN", "Qty", "Type", "Unit", "Rate", "Tax %"]
field_widths = [10, 10, 18, 8, 6, 8, 8, 10, 8]

input_row_frame = tk.Frame(entry_frame, bg=BG_COLOR)
input_row_frame.pack(fill="x", padx=5, pady=5)

for label, width in zip(field_labels, field_widths):
    col_frame = tk.Frame(input_row_frame, bg=BG_COLOR)
    col_frame.pack(side="left", padx=2, fill="x", expand=True)
    tk.Label(col_frame, text=label, font=("Arial", 9), bg=BG_COLOR).pack()
    e = tk.Entry(col_frame, font=FONT_INPUT, width=width)
    e.pack(fill="x")
    entries[label] = e

# Buttons frame
button_frame = tk.Frame(entry_frame, bg=BG_COLOR)
button_frame.pack(fill="x", padx=5, pady=5)
tk.Label(button_frame, text="", bg=BG_COLOR).pack(side="left", expand=True)

def add_item():
    try:
        qty = int(entries["Qty"].get() or 1)
    except:
        qty = 1
    try:
        rate = float(entries["Rate"].get() or 0)
    except:
        rate = 0.0
    try:
        taxp = float(entries["Tax %"].get() or 0)
    except:
        taxp = 0.0

    code = entries["Item Code"].get()
    name = entries["Item Name"].get()

    # If same product code exists, increase qty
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
            return

    # Insert new row
    row_id = len(items_table.get_children()) + 1
    amount = qty * rate
    tax_amt = amount * taxp / 100
    total = amount + tax_amt
    items_table.insert("", "end", values=(row_id, code, name, qty, rate, tax_amt, total))
    calculate_totals()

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
        taxp = float(entries["Tax %"].get() or 0)
    except:
        return
    new_qty = qty + 1
    amount = new_qty * rate
    tax_amt = amount * taxp / 100
    total = amount + tax_amt
    items_table.item(row, values=(vals[0], vals[1], vals[2], new_qty, rate, tax_amt, total))
    calculate_totals()

def clear_bill():
    for row in items_table.get_children():
        items_table.delete(row)
    calculate_totals()
    customer_entry.delete(0, tk.END)
    customer_entry.insert(0, "Walk-in Customer")
    mobile_entry.delete(0, tk.END)
    tr_entry.delete(0, tk.END)
    for label in field_labels:
        entries[label].delete(0, tk.END)

tk.Button(button_frame, text="ADD ITEM", font=("Arial", 11, "bold"), 
          bg=BUTTON_BLUE, fg="white", command=add_item).pack(side="left", padx=5)
tk.Button(button_frame, text="INC", font=("Arial", 11, "bold"), 
          bg=BUTTON_BLUE, fg="white", command=increment_selected).pack(side="left", padx=2)

# TABLE SECTION
table_frame = tk.Frame(left_panel, bg=BG_COLOR)
table_frame.pack(fill="both", expand=True, padx=5, pady=5)

tk.Label(table_frame, text="Items in Bill", font=FONT_TITLE, bg=BG_COLOR, fg="blue").pack(anchor="w", padx=5, pady=5)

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
items_table.heading("name", text="ITEM NAME")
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
right_panel = tk.LabelFrame(main_frame, text="Your Shopping", font=FONT_TITLE, bg=BG_COLOR, fg="blue")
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
                             values=["Cash", "UPI", "Card"], state="readonly", width=12, font=FONT_INPUT)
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

# Transaction Ref
tr_frame = tk.Frame(right_panel, bg=BG_COLOR)
tr_frame.pack(fill="x", pady=5)
tk.Label(tr_frame, text="Transaction Ref:", font=FONT_LABEL, bg=BG_COLOR).pack(side="left")
tr_entry = tk.Entry(tr_frame, font=FONT_INPUT, width=12)
tr_entry.pack(side="right", padx=5)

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

# ============= PRINT & SCAN FUNCTIONS =============
def scan_barcode(event):
    data = get_product(entries["Barcode"].get())
    if not data:
        messagebox.showwarning("Not Found", "Product not found")
        return
    for label in ["Item Code", "Item Name", "HSN", "Type", "Unit", "Rate", "Tax %"]:
        entries[label].delete(0, tk.END)
    entries["Item Code"].insert(0, data[0])
    entries["Item Name"].insert(0, data[1])
    entries["HSN"].insert(0, data[2])
    entries["Type"].insert(0, data[3])
    entries["Unit"].insert(0, data[4])
    entries["Rate"].insert(0, data[5])
    entries["Tax %"].insert(0, data[6])
    entries["Qty"].focus()

entries["Barcode"].bind("<Return>", scan_barcode)

def build_receipt_text(bill_no):
    lines = []
    lines.append(SHOP_NAME.center(40))
    lines.append(f"GSTIN: {SHOP_GST}".center(40))
    lines.append(f"{SHOP_ADDR}".center(40))
    lines.append(f"{SHOP_PHONE}".center(40))
    lines.append("=" * 40)
    lines.append(f"Bill No: {bill_no}")
    lines.append(f"Date: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
    lines.append(f"Customer: {customer_entry.get() or 'Walk-in'}")
    lines.append("=" * 40)
    lines.append("S.No Item      Qty  Rate   Tax  Total")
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
    lines.append(f"NET TOTAL: {net_var.get()}".rjust(40))
    lines.append(f"Payment: {payment_method.get()}".rjust(40))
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

def show_print_preview(bill_no):
    receipt_text = build_receipt_text(bill_no)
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
    
    # Show QR if UPI
    if payment_method.get() == "UPI":
        try:
            qr_path = generate_upi_qr(net_var.get(), bill_no=bill_no, tr=tr_entry.get())
            img = Image.open(qr_path)
            img = img.resize((200, 200))
            photo = ImageTk.PhotoImage(img)
            lbl = tk.Label(preview, image=photo)
            lbl.image = photo
            lbl.pack(pady=8)
        except Exception as e:
            print("QR preview error:", e)
    
    btn_frame = tk.Frame(preview)
    btn_frame.pack(pady=10)
    tk.Button(btn_frame, text="PRINT", bg=BUTTON_GREEN, fg="white", font=FONT_LABEL,
              command=lambda: [preview.destroy(), actual_print(receipt_text, bill_no)]).pack(side="left", padx=10)
    tk.Button(btn_frame, text="CANCEL", font=FONT_LABEL,
              command=preview.destroy).pack(side="right", padx=10)

def actual_print(receipt_text, bill_no):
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
        
        # Print QR if UPI
        if payment_method.get() == "UPI":
            try:
                qr_path = generate_upi_qr(net_var.get(), bill_no=bill_no, tr=tr_entry.get())
                printer.image(qr_path)
            except Exception as e:
                print("Failed to print QR:", e)
        
        printer.text("\n\n")
        printer.cut()
        save_bill_to_db(bill_no, tr_entry.get() if payment_method.get() == "UPI" else "")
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
    show_print_preview(bill_no)

def show_daily_report():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT bill_no, bill_date, customer, total, payment_method, transaction_ref
        FROM bills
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
        fname = f"daily_bills_{datepart}.csv"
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
