# MoneyGo

MoneyGo records spending and assigns a category to each transaction in a CommBank statement.

The main idea is to keep budget related data fully isolated to the Internet, therefore the csv file will not be upload to online server. 

![alt text](image.png)

## Download a statement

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

- Click a daily spending bar or its date label to filter the expenses table to that date and jump to the table; 
- Hover over a slice to see its percentage
- The category pie chart continues to show totals for the selected period. In quarterly, yearly, or financial-year views, - Click a monthly bar or label to switch to that month. Click a slice in the category pie chart to additionally filter the expenses table to that category. 
- Click the selected slice again or choose **Show all expenses** to clear the filters. 
- The TODO, income, and expenses tables each have a **Collapse table**/**Expand table** button.
- The dashboard shows spending from card statements (excluding transfers), combined closing balances, a pie chart of spending by category with a visible color key and total for each category in the selected period
- Each table can be sorted independently by clicking its Date or amount column heading; click again to reverse the order. Tables start sorted by newest date first.
- If the transaction is between 2 existing accounts, the transaction will be ignored. 


If no local statement CSVs are available or they contain no transactions, the dashboard uses the demo statements when present. Invalid non-empty statement files still report an error.
![alt text](image-1.png)
- Choose **Settings** on the dashboard to upload a statement CSV. 
- Card is selected by default; choose Savings for a savings statement. 
- MoneyGo validates the CSV and saves it in `statements/` using the next unused filename (`card.csv`, `card_1.csv`, … or `savings.csv`, `savings_1.csv`, …), without replacing existing files. Uploads are limited to 10 MB, and the dashboard reloads after a successful upload.

- The Settings page also lets you edit the matching keywords for each existing category, with one keyword per bubble. - Matching is case-insensitive and uses substring matches; 
- if more than one category matches, the first category in the rules file wins. 
- Saving updates the dashboard immediately. 
- The rules are persisted in `category-rules.json`.

- Use the category dropdown in either the TODO review list or the expenses table to change a spend's category. 
- The TODO list follows the selected dashboard time frame, hides when no matching items remain, removes an item after its category is changed
- Changes are saved locally in the ignored `category-overrides.json` file and update the category chart. 
- The dashboard watches the statement directories it loads. 
- After a CSV change is successfully read, its API data reloads and open dashboard pages update automatically within a few seconds. 
- If a CSV is temporarily invalid while being edited, the last successfully loaded data remains available and the page displays the reload error. 
- Stop the server with Ctrl+C.

The dashboard currently listens on all VM network interfaces so another computer can reach it. It has no login, so allow access only from a network you trust. Statement data is not sent to an external service.

To load specific statement CSV files:

```sh
npm run dashboard -- statements/card.csv statements/savings.csv
```

