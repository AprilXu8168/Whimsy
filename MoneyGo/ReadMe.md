# MoneyGo

MoneyGo records spending and assigns a category to each transaction in a CommBank statement.

## Download a statement

The optional TypeScript helper opens NetBank in a visible browser. Sign in and complete any MFA yourself, then select last month's statement and click its download button. CSV and PDF downloads are saved in the `statements` folder here. The helper does not read or store your password, and it does not select the statement for you.

From this folder, install the dependencies and browser once:

```sh
npm install
npx playwright install chromium
```

## View monthly charts

Start the dashboard from this folder:

```sh
npm start
```

Click a daily spending bar or its date label to filter the expenses table to that date and jump to the table; the category pie chart continues to show totals for the selected period. In quarterly, yearly, or financial-year views, click a monthly bar or label to switch to that month. Click a slice in the category pie chart to additionally filter the expenses table to that category. Click the selected slice again or choose **Show all expenses** to clear the filters. The TODO, income, and expenses tables each have a **Collapse table**/**Expand table** button.

Each table can be sorted independently by clicking its Date or amount column heading; click again to reverse the order. Tables start sorted by newest date first.

Manually downloaded CSVs in `statements/` are scanned each time `npm start` runs. Numbered copies such as `card.csv` and `card_1.csv` are treated as statements for the same account; the account balance comes from the newest transaction across those files. Open the dashboard URL printed in the terminal (normally [http://0.0.0.0:4173](http://0.0.0.0:4173)). If that port is occupied, the server tries the next port. The dashboard has Monthly, Quarterly, Yearly, and Financial year views, and initially selects the latest month with card spending. Quarterly and Financial year periods follow the Australian July-June financial year; Yearly uses calendar years. Monthly charts group by day, and the longer periods group by month. The dashboard shows spending from card statements (excluding transfers), combined closing balances, a pie chart of spending by category with a visible color key and total for each category in the selected period (hover over a slice to see its percentage), and a separate table of positive credits from all accounts excluding transfers. Refunds and interest appear in the credits table. Data sections show their item counts and totals for the selected period.

If no local statement CSVs are available or they contain no transactions, the dashboard uses the demo statements when present. Invalid non-empty statement files still report an error.

Choose **Settings** on the dashboard to upload a statement CSV. Card is selected by default; choose Savings for a savings statement. MoneyGo validates the CSV and saves it in `statements/` using the next unused filename (`card.csv`, `card_1.csv`, … or `savings.csv`, `savings_1.csv`, …), without replacing existing files. Uploads are limited to 10 MB, and the dashboard reloads after a successful upload.

The Settings page also lets you edit the matching keywords for each existing category, with one keyword per line. Matching is case-insensitive and uses substring matches; if more than one category matches, the first category in the rules file wins. Saving updates the dashboard immediately. The rules are persisted in `category-rules.json`.

Use the category dropdown in either the TODO review list or the expenses table to change a spend's category. The TODO list follows the selected dashboard time frame, hides when no matching items remain, removes an item after its category is changed, and omits any `Value Date:` suffix from displayed descriptions. Changes are saved locally in the ignored `category-overrides.json` file and update the category chart. The dashboard watches the statement directories it loads. After a CSV change is successfully read, its API data reloads and open dashboard pages update automatically within a few seconds. If a CSV is temporarily invalid while being edited, the last successfully loaded data remains available and the page displays the reload error. Stop the server with Ctrl+C.

The dashboard currently listens on all VM network interfaces so another computer can reach it. It has no login, so allow access only from a network you trust. Statement data is not sent to an external service.

To load specific statement CSV files:

```sh
npm run dashboard -- statements/card.csv statements/savings.csv
```

The dashboard expects the headerless CommBank CSV columns: date, amount, description, balance. By default, it loads all `.csv` files under `statements/`. It watches those files and reloads the data when they change; the open page checks for updates every three seconds.

