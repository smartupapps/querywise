# QueryWise user guide

How to set up and use QueryWise once it is running (see the [README](../README.md) to start it). This guide matches the Configuration screen, where **Database**, **Agents** and **User preferences** are tabs.

**Contents**

1. [Roles](#1-roles)
2. [Sign in](#2-sign-in)
3. [Set up a database (admins)](#3-set-up-a-database-admins)
4. [Choose which tables the AI may use (admins)](#4-choose-which-tables-the-ai-may-use-admins)
5. [Configure the AI agent (admins)](#5-configure-the-ai-agent-admins)
6. [Ask a question](#6-ask-a-question)
7. [Copy, edit and run the SQL](#7-copy-edit-and-run-the-sql)
8. [Save a query](#8-save-a-query)
9. [History and feedback](#9-history-and-feedback)
10. [Your preferences](#10-your-preferences)
11. [Safety checks and refusals](#11-safety-checks-and-refusals)
12. [Quick start](#12-quick-start-for-the-sample-shop)

## 1. Roles

| Role | Can do |
| --- | --- |
| **Admin** | Everything: add databases, sync schemas, choose tables, manage agents, plus all editor actions |
| **Editor** | Ask, copy, edit, run and save queries; add their own database login |
| **Viewer** | Ask and copy SQL; cannot run or save |

The development sign-in has three seeded users: Asha Admin, Ravi Analyst (editor) and Veda Viewer.

## 2. Sign in

Open the app (<http://localhost:5173> locally) and pick a user. This development login is not real authentication; do not expose it to the internet without a login in front of it (the hosted test setup in `deploy/` does this).

The left menu has **Ask**, **History**, **Saved queries** and **Configuration**. Your name, role and **Sign out** are at the bottom.

## 3. Set up a database (admins)

Go to **Configuration → Database**. Each card is a database QueryWise can ask about.

### Add a connection

1. Press **Add connection**.
2. Fill in:
   - **Name**: how people will see it, for example "Sales warehouse".
   - **Database type**: PostgreSQL, Snowflake or Oracle.
   - **Host** and **Port** (Snowflake asks for the **Account** instead of host and port; Oracle's database field is the **Service name**).
   - **Database** name. For Snowflake also the **Warehouse** and a **Read-only role**.
   - **Row limit** (default 1,000): the most rows any query on this connection may return.
   - **Timeout** (default 30 seconds): queries running longer are stopped.
3. Press **Add**.

QueryWise running in Docker cannot reach your own computer as `localhost`; use `host.docker.internal` as the host for a database on your machine.

PostgreSQL is the fully tested connector. Snowflake and Oracle are implemented but have not been tested against live databases yet.

### Add your own login

Every person adds their own database login for each connection: press **Add login** (or **Change login**) on the card. Enter your database user name and password (Snowflake can use an RSA private key instead). Queries then run as you, so the database's own permissions always apply.

- Logins are stored encrypted and are never shown again.
- Use a read-only database user wherever you can.

### Test the connection

Press **Test**. You get a pass or fail message, and a warning if the login is able to write data. QueryWise still runs read-only SQL either way, but a read-only login is safer.

### Sync the schema

Press **Sync schema** (admins). QueryWise reads the list of tables and columns from the database, which is how it learns what exists. Run it again whenever the database structure changes. New tables start **excluded** until you include them, and the card shows when it was last synced.

## 4. Choose which tables the AI may use (admins)

On a connection card press **Choose tables**. Use **← Back to connections** to return.

- The AI can only see and use tables that are ticked. The counters at the top show how many tables are allowed, how many are excluded and how many columns are marked sensitive.
- **Include or exclude a table**: tick or untick its checkbox. Use the search box to filter, then **Include shown** or **Exclude shown** to change all matching tables at once.
- **Pick a connection** in the selector at the top right if you have more than one.
- **Describe a table**: select it in the list and fill in **Description for the AI**. One line helps where names are cryptic, for example "One row per customer order".
- **Hide a column** (the **Hide** box): the AI never sees it and queries cannot use it.
- **Mark a column sensitive** (the **Sensitive** box): the AI knows it exists, but any query that selects or filters on it is blocked. This covers `SELECT *` too. Use it for emails, phone numbers and similar.
- **Add a column note**: a short hint on what the column means.

Changes are not saved until you press **Save changes** in the bar that appears at the bottom (or **Discard**).

Tip: keep the allowed list small and well described. The AI writes better SQL with fewer, clearer tables.

## 5. Configure the AI agent (admins)

Go to **Configuration → Agents**. An agent is the AI model that writes the SQL.

- The **Default** agent is used by every connection that has no agent of its own.
- Cards show the provider, model, whether an API key is set, and how many connections use the agent.

### Add an agent

Press **Add agent**, then choose a provider:

| Provider | What to enter |
| --- | --- |
| **Test model (no key)** | Nothing. It answers only the eight sample-shop questions. Good for trying the app. |
| **Ollama (local)** | **Model** (for example `qwen2.5-coder:7b`) and the **Ollama server URL** (for example `http://localhost:11434`). The model must be pulled in Ollama first. |
| **Anthropic Claude** | **Model** (for example `claude-sonnet-5-5`) and your **API key**. Each question is billed to that key. |

Also set **Max output tokens** (default 1,500) and, if wanted, **Use as the default agent**. Keys are encrypted and never shown again; to replace one, edit the agent and type a new key.

Other buttons on an agent card: **Edit**, **Test** (checks that the model answers and shows how long it took) and **Delete**. The default agent cannot be deleted: make another agent the default first.

### Give a connection its own agent

On **Configuration → Database**, use the **Agent** selector on a connection card. Leave it on **Default agent** or pick another. This lets, for example, a sensitive database use a local Ollama model while others use Claude.

The model only ever receives table and column names and your notes, never the data in your tables.

## 6. Ask a question

1. Open **Ask**.
2. Choose the connection if you have more than one.
3. Type your question in plain language and press **Ask** (or Enter; Shift+Enter adds a new line). On the first visit the suggested questions work as one-click examples.

You need your own login on the connection first; if it is missing, a notice tells you to add it.

The answer shows:

- the **SQL**, in the connection's own dialect;
- **What this does**: a plain explanation and the tables used;
- **Safety checks**: each check with a tick or cross (see [section 11](#11-safety-checks-and-refusals));
- **How it was made**: the steps QueryWise took.

Tips for better answers: name the measure, the time period and the grouping ("revenue by region for delivered orders last quarter"), and use the words your table descriptions use.

## 7. Copy, edit and run the SQL

- **Copy** puts the SQL on your clipboard to use elsewhere.
- **Edit** lets you change the SQL by hand. Edited SQL goes through all the safety checks again before it runs. Press **Done editing** when finished.
- **Run** (editors and admins) runs it read-only under your own login, within the row limit and timeout. **Cancel** stops a running query.

Results appear in a table. Click a column heading to sort, press **Show more** for further rows, and **Download CSV** to export them. The result tells you if the row limit cut the results short.

## 8. Save a query

Press **Save** on an answer (editors and admins). Give it a **name** and a **description**; both are required. They are pre-filled from your question and the explanation, so edit them to be something a colleague would understand.

Open **Saved queries** to find them again:

- **Search** by name or description.
- **Open** loads it on the Ask page, where you can copy, edit and run it.
- **Rename** changes its name and description.
- **Delete** removes it.

## 9. History and feedback

**History** lists every question you asked, with whether it was answered and whether you ran it. Search it, or click a question to reopen the answer.

Under each answer, **Was this right?** takes a 👍 or 👎. On 👎 you can say what was wrong and paste a corrected version of the SQL. This is stored for improving results later.

## 10. Your preferences

**Configuration → User preferences** (these apply only to you):

- **Default connection on the Ask page**: which database is preselected.
- **Rows shown at a time in results**: 25 up to 1,000.

Press **Save**.

## 11. Safety checks and refusals

Every statement, whether written by the AI or edited by you, must pass:

1. It parses in the database's dialect.
2. It is a single, read-only statement (no INSERT, UPDATE, DELETE, DDL and so on).
3. It uses no side-effect functions.
4. It touches only allowed tables and visible columns, and no sensitive columns.
5. A row limit is applied.
6. A dry run (`EXPLAIN`) succeeds under your own login.

If something fails you see why instead of SQL. Typical cases:

| You see | Meaning | What to do |
| --- | --- | --- |
| "QueryWise won't run that" | The request would change data or use a blocked table or column | Ask a read-only question about allowed data |
| "That didn't pass the checks" | The generated SQL failed a check | Rephrase, or ask an admin to include the table |
| "The model couldn't answer that" | The agent could not write SQL (the test model knows only its sample questions) | Rephrase, or switch to a real model in Agents |
| Blocked before running / the query failed | A check or the database rejected it, often missing permissions | Read the message; check your login's permissions |

## 12. Quick start for the sample shop

1. Sign in as **Asha Admin**.
2. **Configuration → Database**: the "Sample shop" connection exists already (created on first start). The development users already have the `analyst` login set up (press **Add login** with `analyst` / `analyst` if it says otherwise). Press **Test**.
3. Press **Choose tables**, tick the tables you want, and **Save changes**.
4. **Configuration → Agents**: the test model is the default. Optionally add an Ollama or Anthropic agent and press **Test**.
5. Open **Ask**, press a suggested question, then **Run**.
6. Press **Save**, name it, and find it under **Saved queries**.
