# My 2027

A one-minute nightly check-in, goals at every cadence, and a dashboard for the year. Built for a phone.

## Try it on this computer

From the Portfolio folder:

    .venv/Scripts/python.exe -m streamlit run My_2027/app.py

With no secrets set up, entries save to `My_2027/data/`, which git ignores. Those entries do not move to the Sheet by themselves.

## Put it on your phone (one time)

1. **Make the Sheet.** Create a blank Google Sheet and copy its link. Leave it private. The app adds its own tabs.
2. **Make a service account.** In [Google Cloud Console](https://console.cloud.google.com), create a project, enable the **Google Sheets API**, then go to IAM & Admin > Service Accounts and create one. No roles are needed. Open it, go to Keys > Add key > JSON, and save the file somewhere outside this repo.
3. **Share the Sheet** with the service account's email (`client_email` in that file) as an **Editor**.
4. **Deploy.** Once this folder is on GitHub, create an app at [share.streamlit.io](https://share.streamlit.io) with `My_2027/app.py` as the main file.
5. **Add secrets.** In the app's Settings > Secrets, paste `.streamlit/secrets.example.toml` and fill it in. Use a long, unique password.
6. **Save it to your phone.** Open the link, sign in, let your phone save the password, then use Add to Home Screen.

The code is public but your entries are not: they live only in the Sheet, and the app will not open online without a password and a Sheet.

## How it counts

- A day runs until 4am, so a 12:30am check-in belongs to the night before.
- Weekday habits only count against you on weekdays, and not on a day marked off.
- Weeks run Monday to Sunday. The short weeks at each end of the year get smaller targets.
- "Behind" compares you with an even pace through yesterday.
- You can edit entries in the Sheet. Keep the header row and the `id` column as they are.

## Tests

    .venv/Scripts/python.exe -m pytest My_2027/tests
