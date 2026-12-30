import csv
import ctypes
import os
import webbrowser
from collections import Counter
from datetime import datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import quote, urljoin
import tkinter as tk
from tkinter import scrolledtext, messagebox

# ============================================================
# Configuration constants
# ============================================================

CSV_FILE_NAME = "rymsponsoredwithnames.csv"

DATE_FORMAT = "%B {day_with_ordinal} %Y"

WINDOW_WIDTH = 1500
WINDOW_HEIGHT = 900

CARD_COLUMNS = 3
OUTER_PADDING = 64
CARD_INNER_PADDING = 25

HIGHLIGHT_BG = "#b6d7ff"

# ============================================================
# Path setup
# ============================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

CSV_PATH = os.path.join(SCRIPT_DIR, CSV_FILE_NAME)

# ============================================================
# Data / domain logic
# ============================================================

def album_key(album: str) -> str:
    """Ignore case and surrounding spaces when comparing albums."""
    return album.strip().casefold()


def count_album_occurrences(csv_file: str) -> Counter:
    counter = Counter()
    try:
        with open(csv_file, "r", encoding="utf-8") as file:
            reader = csv.reader(file)
            for row in reader:
                if len(row) >= 2:
                    counter[album_key(row[1])] += 1
    except FileNotFoundError:
        pass
    return counter


def parse_entries(lines: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """Split lines into (username, album) pairs and invalid lines."""
    entries, invalid = [], []
    for line in lines:
        if not line.strip():
            continue
        username, _, album = line.strip().partition(": ")
        if username.strip() and album.strip():
            entries.append((username.strip(), album.strip()))
        else:
            invalid.append(line)
    return entries, invalid


def save_cards_to_csv(csv_file: str, cards: list[dict]) -> None:
    with open(csv_file, "a", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        for card in cards:
            writer.writerow([card["username"], card["album"], card["count"]])


def ordinal(n: int) -> str:
    words = {
        1: "First", 2: "Second", 3: "Third",
        4: "Fourth", 5: "Fifth", 6: "Sixth",
        7: "Seventh", 8: "Eighth", 9: "Ninth"
    }
    if n in words:
        return words[n]
    return day_with_suffix(n)


def day_with_suffix(day: int) -> str:
    suffix = "th" if 10 <= day % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def build_date_string(day_offset: int) -> str:
    date = datetime.now() - timedelta(days=day_offset)
    return date.strftime(DATE_FORMAT.format(day_with_ordinal=day_with_suffix(date.day)))


def build_card_text(username: str, count: int, day_offset: int) -> str:
    return (
        f"{username}\n\n"
        f"{build_date_string(day_offset)}\n\n"
        f"{ordinal(count)} time sponsored"
    )


def process_input(entries: list[tuple[str, str]], album_counter: Counter) -> list[dict]:
    """Build cards oldest first (input is pasted newest first).

    Updates album_counter, giving each entry its own running count.
    """
    cards = []
    for username, album in reversed(entries):
        key = album_key(album)
        album_counter[key] += 1
        cards.append({"username": username, "album": album, "count": album_counter[key]})
    return cards


# ============================================================
# RYM links
# ============================================================

RYM_URL = "https://rateyourmusic.com/"


def link_key(album: str) -> str:
    return " ".join(album.split()).casefold()


class SponsorLinkParser(HTMLParser):
    """Map each 'username: album' line of copied HTML to its page URL."""

    def __init__(self):
        super().__init__()
        self.links = {}
        self.text = ""
        self.url = None

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "p", "div", "li", "tr"):
            self.end_line()
        elif tag == "a":
            url = urljoin(RYM_URL, dict(attrs).get("href") or "")
            # The last RYM link on a line is the page; skip user profiles.
            if url.startswith(RYM_URL) and not url.startswith(RYM_URL + "~"):
                self.url = url

    def handle_endtag(self, tag):
        if tag in ("p", "div", "li", "tr"):
            self.end_line()

    def handle_data(self, data):
        self.text += data

    def end_line(self):
        _, separator, album = " ".join(self.text.split()).partition(": ")
        if separator and self.url:
            self.links[link_key(album)] = self.url
        self.text = ""
        self.url = None


def extract_links(html: str) -> dict[str, str]:
    html = html.partition("<!--StartFragment-->")[2] or html
    html = html.partition("<!--EndFragment-->")[0]
    parser = SponsorLinkParser()
    parser.feed(html)
    parser.close()
    parser.end_line()
    return parser.links


def read_clipboard_html() -> str:
    """Return the formatted (HTML) clipboard content on Windows, or ''."""
    if os.name != "nt":
        return ""
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalSize.restype = ctypes.c_size_t

    html_format = user32.RegisterClipboardFormatW("HTML Format")
    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(html_format)
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            data = ctypes.string_at(pointer, kernel32.GlobalSize(handle))
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()
    return data.split(b"\0")[0].decode("utf-8", errors="replace")


page_links = {}


def capture_links(event=None):
    """Runs on paste; the normal text paste still happens afterwards."""
    page_links.update(extract_links(read_clipboard_html()))

# ============================================================
# Clipboard helper
# ============================================================

def copy_to_clipboard(root: tk.Tk, text: str) -> None:
    root.clipboard_clear()
    root.clipboard_append(text)
    root.update()

# ============================================================
# UI rendering
# ============================================================

def show_processed_view(root, items, day_offset, album_counter):
    input_frame.pack_forget()

    output_container.pack(fill=tk.BOTH, expand=True, pady=(55, 0))
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    for widget in output_frame.winfo_children():
        widget.destroy()

    # ============================================================
    # Buttons: -1 Day and +1 Day
    # Keep the buttons fixed at the top of the window while the
    # cards underneath them can be scrolled.
    # ============================================================

    for widget in btn_frame.winfo_children():
        widget.destroy()
    btn_frame.place(relx=0.5, y=10, anchor="n")

    def change_offset(new_offset):
        show_processed_view(root, items, new_offset, album_counter)

    def new_entries():
        output_container.pack_forget()
        btn_frame.place_forget()
        text_area.delete("1.0", tk.END)
        input_frame.pack(fill=tk.BOTH, expand=True)

    for label, command in (
        ("-1 Day", lambda: change_offset(day_offset + 1)),
        ("+1 Day", lambda: change_offset(day_offset - 1)),
        ("New entries", new_entries),
    ):
        tk.Button(btn_frame, text=label, command=command).pack(side=tk.LEFT, padx=10)

    # ============================================================
    # Layout math
    # ============================================================

    root.update_idletasks()
    window_width = root.winfo_width()
    usable_width = window_width - OUTER_PADDING
    base_width = usable_width / CARD_COLUMNS
    wrap_length = int(base_width - CARD_INNER_PADDING)

    for col in range(CARD_COLUMNS):
        output_frame.columnconfigure(
            col,
            minsize=int(base_width),
            weight=1,
            uniform="cards"
        )

    selected = {"card": None, "labels": []}

    def clear_selection():
        if not selected["card"]:
            return
        selected["card"].config(bg=root.cget("bg"))
        for lbl in selected["labels"]:
            lbl.config(bg=root.cget("bg"))
        selected["card"] = None
        selected["labels"] = []

    def select_card(card, labels):
        clear_selection()
        card.config(bg=HIGHLIGHT_BG)
        for lbl in labels:
            lbl.config(bg=HIGHLIGHT_BG)
        selected["card"] = card
        selected["labels"] = labels

    start_row = 1

    for index, item in enumerate(items):
        row, col = divmod(index, CARD_COLUMNS)
        row += start_row

        card = tk.Frame(output_frame, bd=1, relief=tk.SOLID, padx=10, pady=6)
        card.grid(row=row, column=col, sticky="nsew", padx=8, pady=8)

        card_text = build_card_text(item["username"], item["count"], day_offset)

        album_label = tk.Label(
            card,
            text=item["album"],
            font=("TkDefaultFont", 10, "bold"),
            anchor="w",
            justify="left",
            wraplength=wrap_length
        )
        album_label.pack(anchor="w", fill=tk.X, pady=(0, 4))

        text_label = tk.Label(
            card,
            text=card_text,
            anchor="w",
            justify="left",
            wraplength=wrap_length
        )
        text_label.pack(anchor="w", fill=tk.X)

        def on_click(event, t=card_text, crd=card, lbls=(album_label, text_label),
                     url=page_links.get(link_key(item["album"]))):
            copy_to_clipboard(root, t)
            select_card(crd, list(lbls))
            if url:
                webbrowser.open(url + "#sponsor=" + quote(t, safe=""))

        for widget in (card, album_label, text_label):
            widget.bind("<Button-1>", on_click)

    output_frame.update_idletasks()
    canvas.config(scrollregion=canvas.bbox("all"))

# ============================================================
# Event handlers
# ============================================================

def on_submit(root, album_counter, day_offset):
    lines = text_area.get("1.0", tk.END).splitlines()
    entries, invalid = parse_entries(lines)

    if invalid:
        messagebox.showerror(
            "Invalid lines",
            "Nothing was saved. Use 'username: album' for:\n\n" + "\n".join(invalid[:15])
        )
        return
    if not entries:
        messagebox.showerror("Error", "No entries provided")
        return

    # Count on a copy, so a failed save leaves the real counts unchanged.
    new_counter = album_counter.copy()
    cards = process_input(entries, new_counter)
    try:
        save_cards_to_csv(CSV_PATH, cards)
    except OSError as error:
        messagebox.showerror("Could not save", f"Close the CSV file and try again.\n\n{error}")
        return
    album_counter.update(new_counter - album_counter)

    canvas.yview_moveto(0)
    show_processed_view(root, cards, day_offset, album_counter)

# ============================================================
# Application bootstrap
# ============================================================

album_counter = count_album_occurrences(CSV_PATH)
day_offset = 0

root = tk.Tk()
root.title("RYM Sponsorship Tool")
root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
root.minsize(1000, 400)
root.maxsize(1800, 1000)

input_frame = tk.Frame(root)
input_frame.pack(fill=tk.BOTH, expand=True)

output_container = tk.Frame(root)
btn_frame = tk.Frame(root)

canvas = tk.Canvas(output_container, highlightthickness=0)
scrollbar = tk.Scrollbar(output_container, orient="vertical", command=canvas.yview)
canvas.configure(yscrollcommand=scrollbar.set)

output_frame = tk.Frame(canvas)
canvas.create_window((0, 0), window=output_frame, anchor="nw")

input_label = tk.Label(input_frame, text="Enter New Entries:")
input_label.pack(anchor="nw", padx=10, pady=(10, 0))

text_area = scrolledtext.ScrolledText(input_frame, wrap=tk.WORD)
text_area.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

text_area.bind("<<Paste>>", capture_links)

submit_button = tk.Button(
    input_frame,
    text="Submit",
    command=lambda: on_submit(root, album_counter, day_offset)
)
submit_button.pack(pady=10)

def _on_mousewheel(event):
    if not output_container.winfo_ismapped():
        return
    # Linux (Tk 8.6) sends buttons 4/5; Windows and macOS send a delta.
    up = event.num == 4 or event.delta > 0
    canvas.yview_scroll(-1 if up else 1, "units")

for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
    canvas.bind_all(sequence, _on_mousewheel)

root.mainloop()
