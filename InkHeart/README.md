This is a small tool that scan the kindle device folder and generate a csv file including books title, last openning time, auther and format, this process is done by a python script

then the csv file can be displayed onto a hosted webpage with node, for users to edit and review 
# Book inventory

`book_inventory.py` scans a folder for ebook files and writes a CSV inventory.
It uses only the Python standard library.

Run it from PowerShell in this project folder. It scans `D:\documents` by
default when that folder is accessible; otherwise it prompts for a folder:

```powershell
python .\book_inventory.py
python .\book_inventory.py "D:\documents" --output ".\kindleBookInventory.csv"
```

Or pass an absolute or project-relative folder path:

```powershell
python .\book_inventory.py "C:\Users\april\OneDrive\Desktop\已传"
python .\book_inventory.py ".\books" --output ".\inventory.csv"
```

An explicitly supplied directory overrides the default. Relative paths are
resolved from this project folder. By default, the CSV is saved here with a
timestamped filename. Kindle `.sdr` sidecar folders are
excluded as book files, but supported Kindle reading-state sidecars inside them
are checked for a saved reading position. `Reading Status` is `Reading` when a
saved position is found and `New` otherwise; `New` does not prove a book was
never opened. `Last Opened` uses the saved Kindle position timestamp when
available, otherwise it falls back to the ebook file's modified time. The
`Last Opened Source` column identifies which timestamp was used. Raw Kindle
position locators are not included in the CSV. The `File` column is relative to
the folder that was scanned. Authors are inferred from filenames when
possible; otherwise they are marked as unavailable.

After writing the CSV, the scanner prints the scanned directory, book-format
counts, and any duplicate titles or `_sample` files it finds.
Duplicate title groups ignore title case and repeated whitespace. Sample files
are reported as candidates only; a local scan cannot determine whether Amazon
or a Kindle device still allows them to be opened. The console summary
separates these sections with divider lines and individual items with blank
lines.

File modified time is only a fallback estimate: opening a book usually does not
modify the ebook file, so it may not be the actual last-opened time.

Run the focused tests with:

```powershell
python -m unittest
```