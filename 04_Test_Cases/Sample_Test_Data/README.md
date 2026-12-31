# Sample test data

Copies for reading. The tests use the originals in `01_Source_Code/`. All people and complaints are made up.

| Folder | What it is | Used for |
|---|---|---|
| `Official_Dataset/` | The organisers' three tables: 30 types, 20 departments, 800 past complaints | Everything |
| `Policy_Updates/` | The organisers' updates V2 to V4, and four faulty files in `invalid_V3/` | Extension 1 |
| `Policy_Expected_Cases/` | Cases for each version with the expected department and deadline | Extension 1 |
| `Repair_Photos/` | One plausible pair, and one photo with a cut copy. Sources in `CREDITS.txt` | Extension 4 |
| `Complaints/` | Complaints in Marathi, Hindi and English with the expected result | Sorting and safety |

The attacks of extension 2 stand in [`test_security.py`](../../01_Source_Code/Backend/tests/extensions/test_security.py).
