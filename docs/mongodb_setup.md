# MongoDB setup (Windows)

## Install
1. Download **MongoDB Community Server** (MSI) from https://www.mongodb.com/try/download/community
2. Run the installer, choose **Complete**.
3. Keep **Install MongoDB as a Service** ticked (it then starts automatically with Windows).
4. Tick **Install MongoDB Compass** (free visual tool) so you can look at your data.

## Check that it is running
```powershell
Get-Service MongoDB          # Status should be "Running"
net start MongoDB            # only if stopped (open PowerShell as Administrator)
python -m src.database --ping
```
Expected: `[OK] Connected to MongoDB at mongodb://localhost:27017`

## Look at the stored data
Open **MongoDB Compass** -> connect to `mongodb://localhost:27017` -> database `small_business_sales`
-> collection `sales`. You should see the same number of documents as rows in `sales_clean.csv`.

## How MongoDB creates databases
MongoDB creates a database and collection the first time you insert a document. Nothing needs to be
created by hand, and `small_business_sales` will not appear in Compass until `python -m src.database` has run.

## Safe reruns
Each document's `_id` is the original Row ID, and loading uses "upsert", so running the loader again
updates documents instead of adding duplicates. Use `python -m src.database --reset` to empty and reload.

## Common problems
| Message | Cause | Fix |
|---|---|---|
| Could not reach MongoDB ... Is MongoDB running? | Service stopped or not installed | `net start MongoDB` or install it |
| MONGO_URI ... not a valid MongoDB connection string | Typo in `.env` | Use `mongodb://localhost:27017` |
| MongoDB rejected the connection | Username/password in the URI is wrong | Fix the credentials in `.env` |
| `.env` changes ignored | `.env` is read when Python starts | Re-run the command |
