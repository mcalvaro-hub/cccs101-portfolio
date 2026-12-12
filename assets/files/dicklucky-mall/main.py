"""DickLucky Mall register: a menu-driven console app for mall cashiers.

Registrars log in, manage customers and items, record purchases, and read
reports. Everything is saved to CSV files in the data/ folder, and every
important action is added to data/activity_log.txt.
"""
import csv
import os
import re
from datetime import date, datetime

# FILES (paths are built from the folder of this file, so no editing needed)
BASE_FOLDER = os.path.dirname(os.path.abspath(__file__))
DATA_FOLDER = os.path.join(BASE_FOLDER, "data")
ITEM_FILE = os.path.join(DATA_FOLDER, "records.csv")  # main record file
CUSTOMER_FILE = os.path.join(DATA_FOLDER, "customers.csv")
REGISTRAR_FILE = os.path.join(DATA_FOLDER, "registrars.csv")
SALES_FILE = os.path.join(DATA_FOLDER, "sales.csv")  # every purchase
LOG_FILE = os.path.join(DATA_FOLDER, "activity_log.txt")  # timestamped log

# tuples, because the column order never changes while the program runs
CUSTOMER_FIELDS = ("customer_code", "name", "card_no")
ITEM_FIELDS = (
    "item_code", "item_type", "item_name", "price", "last_stocked", "stock",
)
REGISTRAR_FIELDS = ("registrar_code", "first_name", "password")
SALES_FIELDS = (
    "date", "registrar_code", "registrar", "item_code", "item_type",
    "item_name", "quantity", "time", "customer_code", "customer", "total",
)

# add or change the item types here
ITEM_TYPES = (
    "Perishables",
    "Non-perishables",
    "Beverages",
    "Household",
    "Personal care",
    "Others",
)

LOW_STOCK_LIMIT = 5
MAX_LOGIN_ATTEMPTS = 3

# Regular expressions 
ITEM_CODE_PATTERN = re.compile(r"[A-Z]{2}-\d{4}")            # BV-0001
CARD_PATTERN = re.compile(r"MC-\d{5}")                       # MC-00001
PERSON_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z .'-]{1,39}")
ITEM_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,'&%()/-]{1,29}")

BANNER = """
 +========================================================+
 |                                                        |
 |                 *   W E L C O M E   *                  |
 |                                                        |
 |              D i c k L u c k y   M A L L               |
 |   Sa DickLucky, lahat may satisfaction... sa presyo!   |
 |                                                        |
 +========================================================+
"""


# ACTIVITY LOG
def log_event(action, **details):
    """Append one timestamped line to the activity log (never overwrites)."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    text = " ".join(f"{key}={value}" for key, value in details.items())
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as log_file:
            log_file.write(f"{timestamp} | {action} | {text}\n")
    except OSError as error:
        print(f"Warning: the activity log could not be written ({error}).")


# SAVING AND LOADING
def load_csv(filename):
    """Read a CSV file into a list of dictionaries (empty list on problems)."""
    try:
        with open(filename, "r", newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
    except FileNotFoundError:
        print(f"No data file found ({os.path.basename(filename)}). "
             "Starting with an empty list.")
        return []
    except (csv.Error, UnicodeDecodeError) as error:
        print(f"{os.path.basename(filename)} is damaged ({error}). "
             "Starting with an empty list.")
        backup_file(filename)
        return []
    except OSError as error:
        print(f"Could not open {os.path.basename(filename)}: {error}")
        return []
    else:
        return rows


def save_csv(filename, fields, rows):
    """Rewrite a CSV file with a header row. Returns True when it worked."""
    try:
        with open(filename, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    except OSError as error:
        print(f"Error: Could not save {os.path.basename(filename)}.")
        print(f"Reason: {error}")
        log_event("SAVE_ERROR", file=os.path.basename(filename))
        return False
    else:
        return True


def backup_file(filename):
    """Copy a damaged file to <name>.bak so a later save cannot destroy it."""
    name = os.path.basename(filename)
    try:
        with open(filename, "r", newline="", encoding="utf-8",
                  errors="replace") as source:
            content = source.read()
        with open(filename + ".bak", "w", newline="", encoding="utf-8") as bak:
            bak.write(content)
    except OSError:
        print("A backup copy could not be made.")
    else:
        print(f"A backup of the original was saved as {name}.bak")


def report_skipped(filename, skipped):
    """Tell the user about damaged rows and keep a backup copy of the file."""
    if skipped == 0:
        return
    name = os.path.basename(filename)
    print(f"Note: {skipped} damaged row(s) in {name} were skipped.")
    backup_file(filename)


def load_items():
    """Load the item records; each row is checked before it is accepted."""
    items = []
    skipped = 0
    for row in load_csv(ITEM_FILE):
        try:
            item = {field: (row[field] or "").strip() for field in ITEM_FIELDS}
            item["price"] = float(item["price"])
            item["stock"] = int(item["stock"])
            valid = (
                ITEM_CODE_PATTERN.fullmatch(item["item_code"]) is not None
                and item["price"] > 0
                and item["stock"] >= 0
                and find(items, "item_code", item["item_code"]) is None
            )
        except (KeyError, ValueError):
            valid = False
        if valid:
            items.append(item)
        else:
            skipped += 1
    report_skipped(ITEM_FILE, skipped)
    return items


def load_customers():
    """Load customers. An old file without a card_no column still works."""
    customers = []
    skipped = 0
    for row in load_csv(CUSTOMER_FILE):
        code = (row.get("customer_code") or "").strip()
        name = (row.get("name") or "").strip()
        if code.isdigit() and name != "":
            customers.append({
                "customer_code": code,
                "name": name,
                "card_no": (row.get("card_no") or "").strip(),
            })
        else:
            skipped += 1
    report_skipped(CUSTOMER_FILE, skipped)
    return customers


def load_registrars():
    """Load the registrar accounts (code, first name, password)."""
    registrars = []
    skipped = 0
    for row in load_csv(REGISTRAR_FILE):
        account = {f: (row.get(f) or "").strip() for f in REGISTRAR_FIELDS}
        if "" in account.values():
            skipped += 1
        else:
            registrars.append(account)
    report_skipped(REGISTRAR_FILE, skipped)
    return registrars


def load_sales():
    """Load the purchase history; quantity and total become numbers."""
    records = []
    skipped = 0
    for row in load_csv(SALES_FILE):
        try:
            record = {f: (row[f] or "").strip() for f in SALES_FIELDS}
            record["quantity"] = int(record["quantity"])
            record["total"] = float(record["total"])
        except (KeyError, ValueError):
            skipped += 1
        else:
            records.append(record)
    report_skipped(SALES_FILE, skipped)
    return records


def save_items(items):
    """Save the items, writing prices with two decimals."""
    rows = [{**item, "price": f"{item['price']:.2f}"} for item in items]
    return save_csv(ITEM_FILE, ITEM_FIELDS, rows)


def add_sales(records):
    """Append new purchases to the sales file (history is never edited)."""
    try:
        is_new = not os.path.exists(SALES_FILE) or \
            os.path.getsize(SALES_FILE) == 0
        with open(SALES_FILE, "a", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=SALES_FIELDS)
            if is_new:
                writer.writeheader()
            writer.writerows(records)
    except OSError as error:
        print("Error: Could not write the purchase history.")
        print(f"Reason: {error}")
        log_event("SAVE_ERROR", file="sales.csv")
        return False
    else:
        return True


def ensure_data_files():
    """Create the data folder and any missing file. Returns True if ready."""
    try:
        os.makedirs(DATA_FOLDER, exist_ok=True)
    except OSError as error:
        print(f"Cannot create the data folder: {error}")
        return False
    for path, fields in (
        (ITEM_FILE, ITEM_FIELDS),
        (CUSTOMER_FILE, CUSTOMER_FIELDS),
        (REGISTRAR_FILE, REGISTRAR_FIELDS),
        (SALES_FILE, SALES_FIELDS),
    ):
        if not os.path.exists(path):
            print(f"No data file found: {os.path.basename(path)}. "
                 "A new empty one was created.")
            if not save_csv(path, fields, []):
                return False
    return True


# INPUT HELPERS
# allow_cancel=True means the user can type 0 to cancel (gives back None)
def clean_text(text):
    """Remove outer spaces and squeeze repeated spaces into one."""
    return " ".join(text.split())


def get_text(prompt, allow_cancel=False, pattern=None, hint="", case=""):
    """Ask for cleaned text; re-ask until it is not empty and fits pattern."""
    while True:
        text = clean_text(input(prompt))
        if allow_cancel and text == "0":
            return None
        if text == "":
            print("  Please type something (this cannot be empty).")
            continue
        if case == "upper":
            text = text.upper()
        elif case == "title":
            text = text.title()
        elif case == "first":
            text = text[0].upper() + text[1:]
        if pattern is not None and pattern.fullmatch(text) is None:
            print(f"  That format is not valid. {hint}")
            continue
        return text


def get_whole_number(prompt, minimum=0, allow_cancel=False):
    """Ask for a whole number of at least `minimum` (0 cancels if allowed)."""
    while True:
        try:
            number = int(input(prompt))
        except ValueError:
            print("  Please enter a whole number, like 3.")
            continue
        if allow_cancel and number == 0:
            return None
        if number >= minimum:
            return number
        print(f"  The number must be at least {minimum}.")


def get_price(prompt, allow_cancel=False):
    """Ask for a price above zero, rounded to two decimals."""
    while True:
        try:
            price = float(input(prompt))
        except ValueError:
            print("  Please enter a number, like 250 or 99.50.")
            continue
        if allow_cancel and price == 0:
            return None
        if price > 0:
            return round(price, 2)
        print("  The price must be more than 0.")


def confirm(prompt):
    """Ask a yes/no question until the answer is y or n."""
    while True:
        answer = input(prompt).strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("  Please answer y or n.")


def choose_from_list(title, options, allow_return=False):
    """Show numbered options and give back the one chosen (None = cancel)."""
    print(title)
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    if allow_return:
        print("  0. Cancel")

    while True:
        try:
            number = int(input("Choose a number: "))
        except ValueError:
            print("  Please enter a number.")
            continue
        if allow_return and number == 0:
            return None
        if 1 <= number <= len(options):
            return options[number - 1]
        print("  That number is not in the list.")


def find(rows, key, value):
    """Return the first row whose key equals value (ignoring case)."""
    for row in rows:
        if row[key].upper() == value.upper():
            return row
    return None


def get_next_id(rows, key):
    """Codes start at 1 and go up by 1; gives back the next one as text."""
    highest = max([int(row[key]) for row in rows], default=0)
    return str(highest + 1)


def average(*values):
    """Average of any amount of numbers (0.0 when none are given)."""
    return sum(values) / len(values) if values else 0.0


def search_by_name(rows, name_key, code_key, what, zero_text="0 = cancel"):
    """Ask for part of a name; give back the row picked (None if 0)."""
    while True:
        text = clean_text(input(f"Search {what} by name ({zero_text}): "))
        text = text.lower()
        if text == "0":
            return None
        if text == "":
            print("  Please type something.")
            continue

        matches = [row for row in rows if text in row[name_key].lower()]
        if len(matches) == 0:
            print(f"  No {what} found with '{text}'.")
            continue
        if len(matches) == 1:
            return matches[0]

        print("  More than one match:")
        for number, row in enumerate(matches, start=1):
            print(f"    {number}. {row[name_key]} (code {row[code_key]})")
        number = get_whole_number("  Choose a number (0 = search again): ")
        if 1 <= number <= len(matches):
            return matches[number - 1]


def pause():
    """Wait for Enter so the user can read the screen."""
    input("\nPress Enter to continue...")


def clear_screen():
    """Clear the console on Windows, macOS, and Linux."""
    os.system("cls" if os.name == "nt" else "clear")


# REGISTRAR ACCOUNTS
# there is no sign up. Registrars are typed into data/registrars.csv
# (columns: registrar_code, first_name, password)
def log_in():
    """Ask for code and password (3 tries). Gives back the registrar row."""
    clear_screen()
    print(BANNER)
    print("--- Cashier Log In ---")
    registrars = load_registrars()
    if len(registrars) == 0:
        print("No registrars found. Add them in data/registrars.csv.")
        return None

    for attempt in range(1, MAX_LOGIN_ATTEMPTS + 1):
        code = get_text("Registrar code (0 to cancel): ", allow_cancel=True)
        if code is None:
            return None
        password = input("Password: ").strip()

        user = find(registrars, "registrar_code", code)
        if user is not None and user["password"] == password:
            log_event("LOGIN", registrar=user["registrar_code"])
            return user

        log_event("LOGIN_FAILED", code=code)
        left = MAX_LOGIN_ATTEMPTS - attempt
        print(f"Wrong code or password. {left} attempt(s) left.")
    return None


# CUSTOMERS
def ask_new_card(customers):
    """Ask for a membership card number that no customer uses yet."""
    while True:
        card_no = get_text(
            "Membership card, like MC-00001 (0 to cancel): ",
            allow_cancel=True, pattern=CARD_PATTERN, case="upper",
            hint="Use MC, a dash, and 5 digits.",
        )
        if card_no is None:
            return None
        if find(customers, "card_no", card_no) is not None:
            print(f"  The card {card_no} is already used. Try another.")
            continue
        return card_no


def add_customer():
    """Ask for a new customer's details and save them."""
    customers = load_customers()
    name = get_text(
        "Customer name (0 to cancel): ", allow_cancel=True,
        pattern=PERSON_NAME_PATTERN, case="title",
        hint="Use letters, spaces, . ' - only (2 to 40 characters).",
    )
    if name is None:
        print("Cancelled. Nothing was saved.")
        return
    card_no = ask_new_card(customers)
    if card_no is None:
        print("Cancelled. Nothing was saved.")
        return

    customer = {
        "customer_code": get_next_id(customers, "customer_code"),
        "name": name,
        "card_no": card_no,
    }
    customers.append(customer)
    if save_csv(CUSTOMER_FILE, CUSTOMER_FIELDS, customers):
        log_event("NEW_CUSTOMER", code=customer["customer_code"], name=name)
        print(f"Saved! {name}'s customer code is {customer['customer_code']}.")


def show_customers(customers):
    """Print the customers in an aligned table with row numbers."""
    print(f"{'#':>3} {'Code':<6} {'Name':<32} {'Card No.':<10}")
    print("-" * 54)
    for number, customer in enumerate(customers, start=1):
        print(f"{number:>3} {customer['customer_code']:<6} "
              f"{customer['name']:<32} {customer['card_no'] or '-':<10}")


# the page of one customer: history and new transaction
def view_customer(customer, user):
    """Show one customer's purchase history and allow a new transaction."""
    while True:
        clear_screen()
        print(f"--- Customer: {customer['name']} "
              f"(code {customer['customer_code']}) ---")
        print("Purchase history:")
        matches = [r for r in load_sales()
                   if r["customer_code"] == customer["customer_code"]]
        show_history(matches)

        print("\n  1. New transaction")
        print("  0. Back")
        choice = input("Choose: ").strip()

        if choice == "0":
            return
        elif choice == "1":
            clear_screen()
            new_purchase(user, customer)
        else:
            print("Invalid choice.")
        pause()


# CHOICE 1: Customer list
def customer_menu(user):
    """Customer list screen: add a customer or open a customer's page."""
    while True:
        clear_screen()
        print("--- Customer List ---")
        customers = load_customers()
        if len(customers) == 0:
            print("No customers yet.")
        else:
            show_customers(customers)

        print("\n  1. Add customer")
        print("  2. View a customer (history and new transaction)")
        print("  0. Back")
        choice = input("Choose: ").strip()

        if choice == "0":
            return
        elif choice == "1":
            add_customer()
        elif choice == "2":
            if len(customers) == 0:
                print("No customers yet.")
            else:
                customer = search_by_name(
                    customers, "name", "customer_code", "customer")
                if customer is None:
                    print("Cancelled.")
                else:
                    view_customer(customer, user)
                    continue
        else:
            print("Invalid choice.")
        pause()


# HISTORY (all three lists use show_history)
def show_history(records):
    """Print purchases in an aligned table with a total at the bottom."""
    if len(records) == 0:
        print("No purchases recorded yet.")
        return

    header = (
        f"{'Date':<10} | {'Reg#':<4} | {'Registrar':<10} | "
        f"{'Item Type':<15} | {'Item':<16} | {'Qty':>3} | {'Time':<8} | "
        f"{'Customer':<14} | {'Total':>10}"
    )
    print(header)
    print("-" * len(header))

    for r in records:
        print(
            f"{r['date']:<10} | {r['registrar_code']:<4} | "
            f"{r['registrar'][:10]:<10} | {r['item_type'][:15]:<15} | "
            f"{r['item_name'][:16]:<16} | {r['quantity']:>3} | "
            f"{r['time']:<8} | {r['customer'][:14]:<14} | "
            f"{r['total']:>10.2f}"
        )
    grand_total = sum(r["total"] for r in records)
    print(f"\nTotal sales shown: PHP {grand_total:,.2f}")


# CHOICE 2: General activity list
def general_activity():
    """Show every purchase made at the register."""
    print("--- General Register Activity ---")
    show_history(load_sales())


# CHOICE 3: Registrar specific activity list
def registrar_activity(user):
    """Show the purchases handled by one registrar."""
    print("--- Registrar Activity ---")
    registrars = load_registrars()
    for r in registrars:
        print(f"  {r['registrar_code']}  {r['first_name']}")

    code = clean_text(input("\nRegistrar code (press Enter for your own): "))
    if code == "":
        code = user["registrar_code"]

    chosen = find(registrars, "registrar_code", code)
    if chosen is None:
        print(f"No registrar with code {code}.")
        return

    print(f"\nSales handled by {chosen['first_name']}:")
    matches = [r for r in load_sales()
               if r["registrar_code"] == chosen["registrar_code"]]
    show_history(matches)


# ITEMS
def show_items(items):
    """Print items in an aligned table with row numbers and a LOW label."""
    if len(items) == 0:
        print("No items yet.")
        return
    header = (
        f"{'#':>3} {'Code':<8} {'Item Type':<15} {'Item':<30} "
        f"{'Price (PHP)':>12} {'Last Stocked':<12} {'Stock':>6}"
    )
    print(header)
    print("-" * len(header))
    for number, item in enumerate(items, start=1):
        # the word LOW is printed too, so color is never the only signal
        label = " LOW" if item["stock"] <= LOW_STOCK_LIMIT else ""
        row = (
            f"{number:>3} {item['item_code']:<8} {item['item_type']:<15} "
            f"{item['item_name'][:30]:<30} {item['price']:>12,.2f} "
            f"{item['last_stocked']:<12} {item['stock']:>6}{label}"
        )
        print(row)


def ask_new_item_code(items):
    """Ask for an item code in the right format that is not used yet."""
    while True:
        code = get_text(
            "Item code, like BV-0001 (0 to cancel): ", allow_cancel=True,
            pattern=ITEM_CODE_PATTERN, case="upper",
            hint="Use 2 letters, a dash, and 4 digits.",
        )
        if code is None:
            return None
        if find(items, "item_code", code) is not None:
            print(f"  The code {code} is already used. Try another.")
            continue
        return code


def add_item(items):
    """Ask for every field of a new item and save it."""
    print("\n--- Add Item ---")
    code = ask_new_item_code(items)
    if code is None:
        print("Cancelled. Nothing was saved.")
        return

    item_type = choose_from_list(
        "Choose the item type:", ITEM_TYPES, allow_return=True)
    if item_type is None:
        print("Cancelled. Nothing was saved.")
        return

    name = get_text(
        "Item name (0 to cancel): ", allow_cancel=True,
        pattern=ITEM_NAME_PATTERN, case="first",
        hint="Use 2 to 30 letters, digits, or . , ' & % ( ) / -",
    )
    if name is None:
        print("Cancelled. Nothing was saved.")
        return

    price = get_price("Price in PHP (0 to cancel): ", allow_cancel=True)
    if price is None:
        print("Cancelled. Nothing was saved.")
        return

    stock = get_whole_number("Stock quantity: ")

    new_item = {
        "item_code": code,
        "item_type": item_type,
        "item_name": name,
        "price": price,
        "last_stocked": date.today().isoformat(),
        "stock": stock,
    }
    items.append(new_item)
    if save_items(items):
        log_event("ADD_ITEM", code=code, type=item_type, name=name,
                  stock=stock)
        print(f"Saved! '{name}' was added with item code {code}.")


def edit_item(items):
    """Change the name, price, or stock of one item."""
    print("\n--- Edit Item ---")
    if len(items) == 0:
        print("No items yet.")
        return

    item = search_by_name(items, "item_name", "item_code", "item")
    if item is None:
        print("Cancelled. Nothing was changed.")
        return

    print(f"Editing {item['item_name']}")
    print("  1. Name")
    print("  2. Price")
    print("  3. Add stock (new delivery)")
    print("  4. Correct the stock count")
    print("  0. Cancel")
    choice = input("Choose: ").strip()

    if choice == "1":
        new_name = get_text(
            "New name (0 to cancel): ", allow_cancel=True,
            pattern=ITEM_NAME_PATTERN, case="first",
            hint="Use 2 to 30 letters, digits, or . , ' & % ( ) / -",
        )
        if new_name is None:
            print("Cancelled. Nothing was changed.")
            return
        item["item_name"] = new_name
    elif choice == "2":
        new_price = get_price("New price (0 to cancel): ", allow_cancel=True)
        if new_price is None:
            print("Cancelled. Nothing was changed.")
            return
        item["price"] = new_price
    elif choice == "3":
        arrived = get_whole_number(
            "How many arrived? (0 to cancel): ", minimum=1, allow_cancel=True)
        if arrived is None:
            print("Cancelled. Nothing was changed.")
            return
        item["stock"] += arrived
        item["last_stocked"] = date.today().isoformat()
    elif choice == "4":
        item["stock"] = get_whole_number("Correct quantity: ")
    else:
        print("Nothing was changed.")
        return

    if save_items(items):
        log_event("EDIT_ITEM", code=item["item_code"],
                  name=item["item_name"], price=item["price"],
                  stock=item["stock"])
        print("Item updated.")


def delete_item(items):
    """Delete one item by its code, after asking for confirmation."""
    print("\n--- Delete Item ---")
    if len(items) == 0:
        print("No items yet.")
        return

    code = get_text(
        "Item code to delete (0 to cancel): ", allow_cancel=True,
        pattern=ITEM_CODE_PATTERN, case="upper",
        hint="Codes look like BV-0001.",
    )
    if code is None:
        print("Cancelled. Nothing was deleted.")
        return

    item = find(items, "item_code", code)
    if item is None:
        print(f"There is no item with code {code}.")
        return

    if not confirm(f"Delete {item['item_name']} ({code})? (y/n): "):
        print("Cancelled. Nothing was deleted.")
        return

    items.remove(item)  # safe: we are not looping over the list here
    if save_items(items):
        log_event("DELETE_ITEM", code=code, name=item["item_name"])
        print(f"{item['item_name']} was deleted.")


# CHOICE 4: List of items
def item_menu():
    """Items screen: add, edit, or delete an item."""
    while True:
        clear_screen()
        print("--- List of Items ---")
        items = load_items()
        show_items(items)

        print("\n  1. Add item")
        print("  2. Edit item")
        print("  3. Delete item")
        print("  0. Back")
        choice = input("Choose: ").strip()

        if choice == "0":
            return
        elif choice == "1":
            add_item(items)
        elif choice == "2":
            edit_item(items)
        elif choice == "3":
            delete_item(items)
        else:
            print("Invalid choice.")
        pause()


# CHOICE 5: Search items
def filter_items(items, field, text, exact=False):
    """Return items whose field contains (or equals) text, ignoring case."""
    wanted = text.lower()
    if exact:
        return [item for item in items if item[field].lower() == wanted]
    return [item for item in items if wanted in item[field].lower()]


def search_items():
    """Search the items by part of the name or by item type."""
    print("--- Search Items ---")
    items = load_items()
    if len(items) == 0:
        print("No items yet.")
        return

    print("  1. Name contains a word")
    print("  2. Item type")
    print("  0. Cancel")
    choice = input("Choose: ").strip()

    if choice == "1":
        text = get_text("Word to look for (0 to cancel): ", allow_cancel=True)
        if text is None:
            return
        matches = filter_items(items, "item_name", text)
    elif choice == "2":
        item_type = choose_from_list(
            "Choose the item type:", ITEM_TYPES, allow_return=True)
        if item_type is None:
            return
        matches = filter_items(items, "item_type", item_type, exact=True)
    else:
        print("Cancelled.")
        return

    print(f"\n{len(matches)} item(s) found.")
    show_items(matches)


# CHOICE 6: Summary report
def show_report():
    """Show statistics about the items, customers, and sales."""
    print("--- Summary Report ---")
    items = load_items()
    sales = load_sales()
    if len(items) == 0:
        print("No items yet, so there is nothing to report.")
        return

    prices = [item["price"] for item in items]
    units = sum(item["stock"] for item in items)
    value = sum(item["price"] * item["stock"] for item in items)
    low_codes = [item["item_code"] for item in items
                 if item["stock"] <= LOW_STOCK_LIMIT]

    priciest = items[0]
    for item in items:
        if item["price"] > priciest["price"]:
            priciest = item

    per_type = {}
    for item in items:
        per_type[item["item_type"]] = per_type.get(item["item_type"], 0) + 1

    sold = {}  # item name -> units sold
    for record in sales:
        name = record["item_name"]
        sold[name] = sold.get(name, 0) + record["quantity"]

    print(f"\n  {'Items on file':<20}: {len(items):>12,}")
    print(f"  {'Customers on file':<20}: {len(load_customers()):>12,}")
    print(f"  {'Units in stock':<20}: {units:>12,}")
    print(f"  {'Inventory value':<20}: PHP {value:>8,.2f}")
    print(f"  {'Average price':<20}: PHP {average(*prices):>8,.2f}")
    print(f"  {'Most expensive':<20}: {priciest['item_name']} "
          f"(PHP {priciest['price']:,.2f})")
    print(f"  {'Low stock (<= ' + str(LOW_STOCK_LIMIT) + ')':<20}: "
         f"{', '.join(low_codes) if low_codes else 'none'}")

    print("\n  Items per type:")
    for item_type, count in per_type.items():
        print(f"    {item_type:<18}{count:>4}")

    print(f"\n  {'Purchases recorded':<20}: {len(sales):>12,}")
    sales_total = sum(r["total"] for r in sales)
    print(f"  {'Total sales':<20}: PHP {sales_total:>8,.2f}")
    if sold:
        best = list(sold)[0]
        for name in sold:
            if sold[name] > sold[best]:
                best = name
        print(f"  {'Best seller':<20}: {best} ({sold[best]} sold)")


# NEW TRANSACTION (opened from a customer's page, this makes the history)
def compute_receipt(items, cart):
    """Give back (lines, total); each line is (name, quantity, subtotal)."""
    lines = []
    total = 0.0
    for code, quantity in cart.items():
        item = find(items, "item_code", code)
        subtotal = round(item["price"] * quantity, 2)
        lines.append((item["item_name"], quantity, subtotal))
        total += subtotal
    return lines, round(total, 2)


def new_purchase(user, customer):
    """Build a cart for a customer, show the receipt, and save the sale."""
    print(f"--- New Transaction for {customer['name']} ---")
    items = load_items()
    if len(items) == 0:
        print("Add items first (menu choice 4).")
        return

    print()
    show_items(items)

    cart = {}  # item code -> quantity
    while True:
        print()
        item = search_by_name(
            items, "item_name", "item_code", "item", "0 = done")
        if item is None:
            break

        # count what is already in the cart too
        available = item["stock"] - cart.get(item["item_code"], 0)
        if available == 0:
            print("  No more stock.")
            continue

        quantity = get_whole_number(
            f"Quantity of {item['item_name']} "
            f"({available} available, 0 to cancel): ",
            minimum=1,
            allow_cancel=True,
        )
        if quantity is None:
            continue
        if quantity > available:
            print("  Not enough stock.")
            continue
        cart[item["item_code"]] = cart.get(item["item_code"], 0) + quantity
        print(f"  Added {quantity} x {item['item_name']}.")

    if len(cart) == 0:
        print("Nothing was bought.")
        return

    lines, total = compute_receipt(items, cart)
    print("\n--- Receipt ---")
    for name, quantity, subtotal in lines:
        print(f"{name[:20]:<20} x{quantity:<4} {subtotal:>10,.2f}")
    print(f"{'TOTAL (PHP)':<26} {total:>10,.2f}")

    if not confirm("\nConfirm purchase? (y/n): "):
        print("Cancelled. Nothing was saved.")
        return

    now = datetime.now()
    records = []
    for code, quantity in cart.items():
        item = find(items, "item_code", code)
        item["stock"] -= quantity
        records.append({
            "date": now.strftime("%Y-%m-%d"),
            "registrar_code": user["registrar_code"],
            "registrar": user["first_name"],
            "item_code": code,
            "item_type": item["item_type"],
            "item_name": item["item_name"],
            "quantity": quantity,
            "time": now.strftime("%H:%M:%S"),
            "customer_code": customer["customer_code"],
            "customer": customer["name"],
            "total": f"{item['price'] * quantity:.2f}",
        })

    # save the stock first, then the history
    if not save_items(items):
        return
    if add_sales(records):
        log_event("SALE", customer=customer["customer_code"],
                  registrar=user["registrar_code"], items=len(cart),
                  total=f"{total:.2f}")
        print("Purchase saved.")
    else:
        print("Stock was updated but the sale could not be recorded.")


# MENU AND MAIN PROGRAM
def register_menu(user):
    """Main menu for a logged-in registrar."""
    while True:
        clear_screen()
        print("=" * 46)
        print(f"  DickLucky MALL   |   Registrar {user['registrar_code']}")
        print(f"  Hello, {user['first_name']}!")
        print("=" * 46)
        print("  1. Customer list")
        print("  2. General register activity")
        print("  3. Registrar specific activity")
        print("  4. List of items (add, edit, delete)")
        print("  5. Search items")
        print("  6. Summary report")
        print("  0. Log out")
        choice = input("Choose: ").strip()

        clear_screen()

        if choice == "0":
            log_event("LOGOUT", registrar=user["registrar_code"])
            return
        elif choice == "1":
            customer_menu(user)
            continue
        elif choice == "2":
            general_activity()
        elif choice == "3":
            registrar_activity(user)
        elif choice == "4":
            item_menu()
            continue
        elif choice == "5":
            search_items()
        elif choice == "6":
            show_report()
        else:
            print("Invalid choice.")

        pause()


def main():
    """Start the program: check the files, then show the log-in menu."""
    if not ensure_data_files():
        print("The program cannot start without its data folder.")
        return
    log_event("START", items=len(load_items()),
              customers=len(load_customers()), sales=len(load_sales()))

    while True:
        print(BANNER)
        print("  1. Log in")
        print("  0. Save and exit")
        choice = input("Choose: ").strip()

        if choice == "0":
            # every change is already saved right after it is made
            log_event("EXIT", items=len(load_items()))
            print("All data is saved. Goodbye!")
            return
        elif choice == "1":
            user = log_in()
            if user is not None:
                register_menu(user)
                clear_screen()
                continue
        else:
            print("Invalid choice.")

        pause()
        clear_screen()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        # Ctrl+C or a closed input: leave quietly instead of a traceback
        print("\nProgram closed. Everything already saved is safe.")
